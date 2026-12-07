
"""
Process-safe execution locking for Naukri automation.

Uses fcntl.flock so the operating system releases the lock automatically
when a process exits or is terminated.

Important:
- Lock files are persistent and must not be deleted.
- The supervisor and worker must use separate lock files.
- This module prevents concurrent execution; it does not schedule or
  terminate processes. The supervisor handles that responsibility.
"""

import fcntl
import os
from pathlib import Path
from typing import Optional, Union

from config import EXECUTION_LOCK_FILE
from logger import get_logger


logger = get_logger(__name__)

PathLike = Union[str, Path]


class ExecutionLock:
    """Exclusive process-level lock backed by a persistent lock file."""

    def __init__(self, lock_path: Optional[PathLike] = None):
        self.lock_path = Path(lock_path or EXECUTION_LOCK_FILE).expanduser()
        self.lock_file = None
        self.is_locked = False

    def acquire(self, blocking: bool = False) -> bool:
        """
        Acquire the exclusive lock.

        Args:
            blocking: If True, wait until the lock becomes available.
                      If False, return immediately when another process
                      already owns the lock.

        Returns:
            True if acquired, otherwise False.
        """
        if self.is_locked:
            logger.warning(
                "Lock is already held by this instance: %s",
                self.lock_path,
            )
            return True

        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)

            # Never open with "w": it truncates the shared lock file.
            file_descriptor = os.open(
                str(self.lock_path),
                os.O_CREAT | os.O_RDWR,
                0o600,
            )

            self.lock_file = os.fdopen(file_descriptor, "r+")

            lock_flags = fcntl.LOCK_EX
            if not blocking:
                lock_flags |= fcntl.LOCK_NB

            try:
                fcntl.flock(self.lock_file.fileno(), lock_flags)
            except BlockingIOError:
                logger.info(
                    "Another process currently owns lock: %s",
                    self.lock_path,
                )
                self._close_file()
                return False

            self.is_locked = True

            logger.info(
                "Successfully acquired lock: %s",
                self.lock_path,
            )
            return True

        except OSError:
            logger.exception(
                "Unable to acquire lock: %s",
                self.lock_path,
            )
            self._close_file()
            return False

    def release(self) -> None:
        """Release the lock and close its file descriptor."""
        if self.lock_file is None:
            self.is_locked = False
            return

        try:
            if self.is_locked:
                fcntl.flock(
                    self.lock_file.fileno(),
                    fcntl.LOCK_UN,
                )
                logger.info(
                    "Released lock: %s",
                    self.lock_path,
                )

        except OSError:
            logger.exception(
                "Error while releasing lock: %s",
                self.lock_path,
            )

        finally:
            self._close_file()

    def _close_file(self) -> None:
        """Close the lock file handle safely."""
        if self.lock_file is not None:
            try:
                self.lock_file.close()
            except OSError:
                logger.exception(
                    "Error closing lock file: %s",
                    self.lock_path,
                )
            finally:
                self.lock_file = None
                self.is_locked = False

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError(
                f"Could not acquire execution lock: {self.lock_path}"
            )
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
        return False


class ExecutionLockGuard:
    """
    Backward-compatible lock wrapper.

    Existing code can continue using:

        guard = ExecutionLockGuard()
        if guard.acquire():
            try:
                ...
            finally:
                guard.release()
    """

    def __init__(self, lock_path: Optional[PathLike] = None):
        self._lock = ExecutionLock(lock_path=lock_path)

    def acquire(self, blocking: bool = False) -> bool:
        return self._lock.acquire(blocking=blocking)

    def release(self) -> None:
        self._lock.release()

    @property
    def is_locked(self) -> bool:
        return self._lock.is_locked

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError("Could not acquire execution lock.")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
        return False
