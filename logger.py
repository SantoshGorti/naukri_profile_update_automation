
"""
Logging and execution history for Naukri automation.

Design:
- Each OS process writes to its own rotating log file.
- Execution history is shared safely using fcntl file locking.
- JSON updates are atomic.
- Screenshots are stored under the configured logs directory.
"""

import fcntl
import json
import logging
import os
import tempfile

from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import (
    LOG_FILE,
    EXECUTION_LOG_FILE,
    LOG_LEVEL,
    LOGS_DIR,
)


# ------------------------------------------------------------
# LOGGING CONFIGURATION
# ------------------------------------------------------------

_configured_pid = None


def _get_process_log_path():
    """
    Return a process-specific log path.

    Separate files prevent supervisor and worker processes from
    concurrently rotating the same file.
    """
    base_path = Path(LOG_FILE)

    return base_path.with_name(
        f"{base_path.stem}.{os.getpid()}{base_path.suffix}"
    )


def setup_logging():
    """Configure process-specific file logging and console logging."""
    global _configured_pid

    current_pid = os.getpid()

    if _configured_pid == current_pid:
        return logging.getLogger()

    LOGS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    root_logger = logging.getLogger()

    # Remove inherited or previously configured handlers.
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

        try:
            handler.close()
        except Exception:
            pass

    level_name = str(LOG_LEVEL).upper()

    level = getattr(
        logging,
        level_name,
        logging.INFO,
    )

    root_logger.setLevel(level)

    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s | %(levelname)s | "
            "%(process)d | %(name)s | %(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    process_log_path = _get_process_log_path()

    file_handler = RotatingFileHandler(
        filename=process_log_path,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
        delay=True,
    )

    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    _configured_pid = current_pid

    root_logger.info(
        "Logging initialized. PID=%s, file=%s",
        current_pid,
        process_log_path,
    )

    return root_logger


def get_logger(name=None):
    """Return a configured logger."""
    setup_logging()
    return logging.getLogger(name)


# ------------------------------------------------------------
# SHARED EXECUTION HISTORY
# ------------------------------------------------------------

class ExecutionLogger:
    """
    Maintains a shared JSON execution history.

    Uses an OS-level file lock to protect concurrent supervisor
    and worker access.
    """

    def __init__(self, log_file=None):
        self.log_file = Path(
            log_file or EXECUTION_LOG_FILE
        ).expanduser()

        self.log_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.lock_file = self.log_file.with_suffix(
            self.log_file.suffix + ".lock"
        )

        self.lock_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.logger = get_logger(
            self.__class__.__name__
        )

        self._ensure_file_exists()

    # --------------------------------------------------------
    # FILE INITIALIZATION
    # --------------------------------------------------------

    def _ensure_file_exists(self):
        """Create an empty execution-history file if absent."""
        try:
            with open(
                self.lock_file,
                "a",
                encoding="utf-8",
            ) as lock_handle:

                fcntl.flock(
                    lock_handle.fileno(),
                    fcntl.LOCK_EX,
                )

                try:
                    if not self.log_file.exists():
                        self._atomic_write([])
                finally:
                    fcntl.flock(
                        lock_handle.fileno(),
                        fcntl.LOCK_UN,
                    )

        except OSError:
            self.logger.exception(
                "Could not initialize execution history."
            )
            raise

    # --------------------------------------------------------
    # LOCKING
    # --------------------------------------------------------

    def _locked_file(self):
        """
        Return an opened lock file.

        The caller must release the lock in a finally block.
        """
        handle = open(
            self.lock_file,
            "a",
            encoding="utf-8",
        )

        fcntl.flock(
            handle.fileno(),
            fcntl.LOCK_EX,
        )

        return handle

    # --------------------------------------------------------
    # JSON READ / WRITE
    # --------------------------------------------------------

    def _read_records(self):
        """Read execution records while the caller holds the lock."""
        if not self.log_file.exists():
            return []

        try:
            with open(
                self.log_file,
                "r",
                encoding="utf-8",
            ) as file_handle:

                data = json.load(file_handle)

            if isinstance(data, list):
                return data

            # Support a wrapped format if an older version used it.
            if (
                isinstance(data, dict)
                and isinstance(data.get("executions"), list)
            ):
                return data["executions"]

            raise ValueError(
                "Unexpected execution-history JSON structure."
            )

        except (
            json.JSONDecodeError,
            ValueError,
        ):
            self.logger.exception(
                "Execution history is invalid. "
                "Refusing to overwrite it."
            )
            raise

    def _atomic_write(self, records):
        """Atomically replace the execution-history JSON file."""
        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(self.log_file.parent),
                prefix=f".{self.log_file.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(
                    records,
                    temporary_file,
                    indent=2,
                    ensure_ascii=False,
                )

                temporary_file.flush()

                os.fsync(
                    temporary_file.fileno()
                )

            os.replace(
                temporary_path,
                self.log_file,
            )

            # Persist the directory entry where supported.
            try:
                directory_fd = os.open(
                    str(self.log_file.parent),
                    os.O_RDONLY,
                )

                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)

            except OSError:
                self.logger.debug(
                    "Directory fsync was unavailable.",
                    exc_info=True,
                )

        except Exception:
            if (
                temporary_path
                and temporary_path.exists()
            ):
                try:
                    temporary_path.unlink()
                except OSError:
                    pass

            raise

    # --------------------------------------------------------
    # RECORD EXECUTION
    # --------------------------------------------------------

    def log_execution(
        self,
        status,
        headline=None,
        verification_result=None,
        error_message=None,
        screenshot_path=None,
    ):
        """
        Append one execution record.

        Returns:
            bool: True if the record was persisted.
        """
        record = {
            "timestamp": datetime.now().astimezone().isoformat(),
            "status": str(status),
            "headline": headline,
            "verification_result": verification_result,
            "error_message": error_message,
            "screenshot_path": (
                str(screenshot_path)
                if screenshot_path
                else None
            ),
            "process_id": os.getpid(),
        }

        lock_handle = None

        try:
            lock_handle = self._locked_file()

            records = self._read_records()
            records.append(record)

            self._atomic_write(records)

            self.logger.info(
                "Execution history updated. Status=%s",
                status,
            )

            return True

        except Exception:
            self.logger.exception(
                "Could not persist execution history."
            )

            return False

        finally:
            if lock_handle:
                try:
                    fcntl.flock(
                        lock_handle.fileno(),
                        fcntl.LOCK_UN,
                    )
                finally:
                    lock_handle.close()

    # --------------------------------------------------------
    # READ EXECUTION HISTORY
    # --------------------------------------------------------

    def get_recent_executions(self, limit=10):
        """Return the most recent execution records."""
        try:
            limit = max(0, int(limit))
        except (TypeError, ValueError):
            limit = 10

        lock_handle = None

        try:
            lock_handle = self._locked_file()

            records = self._read_records()

            if limit == 0:
                return []

            return records[-limit:][::-1]

        except Exception:
            self.logger.exception(
                "Could not read recent execution history."
            )
            return []

        finally:
            if lock_handle:
                try:
                    fcntl.flock(
                        lock_handle.fileno(),
                        fcntl.LOCK_UN,
                    )
                finally:
                    lock_handle.close()

    def get_last_used_headline(self):
        """Return the most recently recorded non-empty headline."""
        recent_records = self.get_recent_executions(
            limit=100
        )

        for record in recent_records:
            headline = record.get("headline")

            if (
                isinstance(headline, str)
                and headline.strip()
            ):
                return headline

        return None


# ------------------------------------------------------------
# SCREENSHOT HELPER
# ------------------------------------------------------------

def take_screenshot(
    driver,
    filename=None,
    prefix="screenshot",
):
    """
    Capture a browser screenshot.

    Args:
        driver: Selenium WebDriver instance.
        filename: Optional explicit destination path.
        prefix: Filename prefix when filename is not supplied.

    Returns:
        str or None: Screenshot path if successful.
    """
    try:
        LOGS_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        if filename:
            destination = Path(
                filename
            ).expanduser()
        else:
            timestamp = datetime.now().strftime(
                "%Y%m%d_%H%M%S"
            )

            destination = (
                LOGS_DIR
                / f"{prefix}_{timestamp}_{os.getpid()}.png"
            )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        success = driver.save_screenshot(
            str(destination)
        )

        if not success:
            get_logger(__name__).error(
                "WebDriver did not save screenshot: %s",
                destination,
            )
            return None

        get_logger(__name__).info(
            "Screenshot saved: %s",
            destination,
        )

        return str(destination)

    except Exception:
        get_logger(__name__).exception(
            "Screenshot capture failed."
        )
        return None


# Configure logging when this module is imported.
setup_logging()
