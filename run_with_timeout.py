
"""
Worker process management for Naukri automation.

Responsibilities:
- Start one worker in a dedicated process group.
- Wait for worker completion.
- Terminate the entire worker process group.
- Escalate from SIGTERM to SIGKILL.
- Detect lingering child processes even after the worker exits.
- Never kill unrelated Chrome or ChromeDriver processes.

The hourly supervisor owns scheduling.
"""

import errno
import os
import signal
import subprocess
import sys
import time

from pathlib import Path
from typing import Optional

from config import (
    PROJECT_ROOT,
    WORKER_TERMINATE_GRACE_SECONDS,
    PROCESS_CLEANUP_TIMEOUT_SECONDS,
    EXECUTION_DEADLINE_SECONDS,
)

from logger import get_logger


logger = get_logger(__name__)

WORKER_SCRIPT = PROJECT_ROOT / "main.py"

PROCESS_POLL_INTERVAL = 0.1


class WorkerProcess:
    """Manage one worker and its dedicated process group."""

    def __init__(self):
        self.process: Optional[subprocess.Popen] = None
        self.started_at: Optional[float] = None
        self.process_group_id: Optional[int] = None

    @property
    def pid(self) -> Optional[int]:
        """Return the worker PID."""
        if self.process is None:
            return None

        return self.process.pid

    @property
    def is_running(self) -> bool:
        """Return whether the worker's main process is running."""
        return (
            self.process is not None
            and self.process.poll() is None
        )

    @property
    def process_group_alive(self) -> bool:
        """Return whether the worker process group still exists."""
        if self.process_group_id is None:
            return False

        return self._process_group_exists(
            self.process_group_id
        )

    @staticmethod
    def _process_group_exists(process_group_id):
        """
        Check whether a process group exists.

        PermissionError means the group exists but cannot be signalled.
        ProcessLookupError means the group no longer exists.
        """
        try:
            os.killpg(process_group_id, 0)
            return True

        except ProcessLookupError:
            return False

        except PermissionError:
            return True

        except OSError as exc:
            if exc.errno == errno.ESRCH:
                return False

            if exc.errno == errno.EPERM:
                return True

            raise

    @staticmethod
    def _signal_process_group(process_group_id, sig):
        """Send a signal to the specified process group."""
        try:
            os.killpg(process_group_id, sig)
            return True

        except ProcessLookupError:
            return False

        except PermissionError:
            raise

    def _wait_for_process_group_exit(self, timeout):
        """
        Wait until the complete process group disappears.

        This is deliberately separate from Popen.wait(), which only
        waits for the main worker process.
        """
        deadline = time.monotonic() + max(0, timeout)

        while True:
            if not self.process_group_alive:
                return True

            if time.monotonic() >= deadline:
                return False

            time.sleep(PROCESS_POLL_INTERVAL)

    # --------------------------------------------------------
    # START
    # --------------------------------------------------------

    def start(self) -> subprocess.Popen:
        """Start main.py --once in a dedicated process group."""

        if self.process_group_alive:
            raise RuntimeError(
                "Cannot start another worker: the previous "
                "worker process group still exists."
            )

        if self.is_running:
            raise RuntimeError(
                "Cannot start another worker: this instance "
                "already has a running worker."
            )

        if not WORKER_SCRIPT.is_file():
            raise FileNotFoundError(
                f"Worker script not found: {WORKER_SCRIPT}"
            )

        command = [
            sys.executable,
            str(WORKER_SCRIPT),
            "--once",
        ]

        logger.info("Starting Naukri worker.")
        logger.info("Worker command: %s", command)

        try:
            self.process = subprocess.Popen(
                command,
                cwd=str(PROJECT_ROOT),
                stdin=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )

            self.process_group_id = self.process.pid
            self.started_at = time.monotonic()

            logger.info(
                "Worker started. PID=%s, PGID=%s",
                self.process.pid,
                self.process_group_id,
            )

            return self.process

        except OSError:
            logger.exception(
                "Failed to start Naukri worker."
            )

            self.process = None
            self.process_group_id = None
            self.started_at = None

            raise

    # --------------------------------------------------------
    # WAIT
    # --------------------------------------------------------

    def wait(self, timeout: Optional[float] = None) -> Optional[int]:
        """
        Wait for the main worker process.

        Returns:
            Exit code, or None when the wait times out.

        Note:
            This does not establish that child processes have exited.
            Use terminate() to clean up the process group.
        """
        if self.process is None:
            raise RuntimeError(
                "No worker process has been started."
            )

        try:
            return self.process.wait(timeout=timeout)

        except subprocess.TimeoutExpired:
            logger.warning(
                "Worker did not finish within the requested wait period."
            )
            return None

    # --------------------------------------------------------
    # TERMINATION
    # --------------------------------------------------------

    def terminate(self) -> bool:
        """
        Terminate the complete worker process group.

        Sends SIGTERM first, waits for the group to disappear, and
        escalates to SIGKILL if necessary.

        This method also handles the case where the Python worker
        has exited but Chrome or another child remains alive.

        Returns:
            True only when the process group is confirmed absent.
        """
        if self.process_group_id is None:
            logger.info(
                "No worker process group exists to terminate."
            )
            return True

        pgid = self.process_group_id

        if not self.process_group_alive:
            logger.info(
                "Worker process group %s has already exited.",
                pgid,
            )

            if self.process is not None:
                try:
                    self.process.wait(timeout=0)
                except subprocess.TimeoutExpired:
                    pass

            return True

        logger.warning(
            "Sending SIGTERM to worker process group %s.",
            pgid,
        )

        try:
            self._signal_process_group(
                pgid,
                signal.SIGTERM,
            )

        except OSError:
            logger.exception(
                "Could not send SIGTERM to process group %s.",
                pgid,
            )
            return False

        if self._wait_for_process_group_exit(
            WORKER_TERMINATE_GRACE_SECONDS
        ):
            logger.info(
                "Process group %s exited after SIGTERM.",
                pgid,
            )

            if self.process is not None:
                try:
                    self.process.wait(timeout=0)
                except subprocess.TimeoutExpired:
                    pass

            return True

        logger.warning(
            "Process group %s did not exit after SIGTERM. "
            "Escalating to SIGKILL.",
            pgid,
        )

        try:
            self._signal_process_group(
                pgid,
                signal.SIGKILL,
            )

        except ProcessLookupError:
            pass

        except OSError:
            logger.exception(
                "Could not send SIGKILL to process group %s.",
                pgid,
            )
            return False

        # Reap the main worker process as well.
        if self.process is not None:
            try:
                self.process.wait(
                    timeout=PROCESS_CLEANUP_TIMEOUT_SECONDS
                )
            except subprocess.TimeoutExpired:
                logger.error(
                    "Main worker process %s did not exit after SIGKILL.",
                    self.process.pid,
                )

        group_exited = self._wait_for_process_group_exit(
            PROCESS_CLEANUP_TIMEOUT_SECONDS
        )

        if group_exited:
            logger.info(
                "Worker process group %s successfully terminated.",
                pgid,
            )
            return True

        logger.critical(
            "Process group %s still exists after SIGKILL. "
            "Replacement workers must not be started.",
            pgid,
        )

        return False

    # --------------------------------------------------------
    # RUNTIME
    # --------------------------------------------------------

    def runtime_seconds(self) -> Optional[float]:
        """Return elapsed runtime."""
        if self.started_at is None:
            return None

        return time.monotonic() - self.started_at


# ------------------------------------------------------------
# WORKER EXECUTION WRAPPER
# ------------------------------------------------------------

def run_with_timeout(
    timeout_seconds: Optional[float] = EXECUTION_DEADLINE_SECONDS,
) -> int:
    """
    Run one worker and optionally enforce a runtime deadline.

    Returns:
        0: Worker completed successfully and its process group exited.
        1: Worker failed, timed out, or cleanup could not be confirmed.
        130: Launcher interrupted.
    """
    worker = WorkerProcess()

    try:
        worker.start()

        logger.info(
            "Waiting for worker completion. Timeout=%s",
            (
                timeout_seconds
                if timeout_seconds is not None
                else "disabled"
            ),
        )

        exit_code = worker.wait(
            timeout=timeout_seconds
        )

        if exit_code is None:
            logger.warning(
                "Worker exceeded its configured execution deadline."
            )

            if not worker.terminate():
                logger.critical(
                    "Worker process group cleanup could not be confirmed."
                )

            return 1

        logger.info(
            "Worker main process exited with code %s.",
            exit_code,
        )

        # The main Python process may have exited while Chrome or
        # another child process remains in the dedicated process group.
        if worker.process_group_alive:
            logger.warning(
                "Worker exited but child processes remain. "
                "Cleaning up the process group."
            )

            if not worker.terminate():
                logger.critical(
                    "Lingering worker processes could not be cleaned up."
                )
                return 1

        logger.info(
            "Worker process group cleanup confirmed."
        )

        return exit_code

    except KeyboardInterrupt:
        logger.warning(
            "Launcher interrupted. Terminating worker process group."
        )

        if not worker.terminate():
            logger.critical(
                "Worker termination could not be confirmed."
            )

        return 130

    except Exception:
        logger.exception(
            "Worker execution wrapper failed."
        )

        if worker.process_group_alive:
            if not worker.terminate():
                logger.critical(
                    "Worker process group may still be running."
                )

        return 1


if __name__ == "__main__":
    sys.exit(run_with_timeout())
