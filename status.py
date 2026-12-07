
"""
Status tracker for Naukri profile automation.

Responsibilities:
- Track the latest automation status.
- Maintain execution counters.
- Provide status information for monitoring.
- Protect status updates against concurrent processes.
- Use atomic JSON writes to prevent partial-file corruption.
"""

import fcntl
import json
import logging
import os
import tempfile

from datetime import datetime
from pathlib import Path

from config import LOGS_DIR


logger = logging.getLogger(__name__)


class StatusTracker:
    """Tracks and reports automation execution status."""

    def __init__(self):
        self.status_file = LOGS_DIR / "status.json"
        self.lock_file = LOGS_DIR / "status.lock"

        self.status_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.default_status = {
            "last_execution": None,
            "last_status": "IDLE",
            "last_headline": None,
            "last_error": None,
            "execution_count": 0,
            "success_count": 0,
            "partial_success_count": 0,
            "failure_count": 0,
            "next_scheduled": None,
            "uptime_seconds": 0,
        }

    def _read_status(self):
        """Read the existing status document."""
        if not self.status_file.exists():
            return self.default_status.copy()

        try:
            with self.status_file.open(
                "r",
                encoding="utf-8",
            ) as file:
                data = json.load(file)

            if not isinstance(data, dict):
                raise ValueError(
                    "Status file must contain a JSON object."
                )

            # Preserve compatibility with older status files.
            result = self.default_status.copy()
            result.update(data)

            return result

        except (json.JSONDecodeError, ValueError):
            logger.exception(
                "Status file is corrupted. "
                "Preserving it instead of overwriting it."
            )
            raise

    def _atomic_write(self, data):
        """Write status through a temporary file and atomic replacement."""
        temp_path = None

        try:
            file_descriptor, temp_path = tempfile.mkstemp(
                dir=self.status_file.parent,
                prefix=".status_",
                suffix=".tmp",
            )

            with os.fdopen(
                file_descriptor,
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(
                    data,
                    file,
                    indent=2,
                    ensure_ascii=False,
                )

                file.flush()
                os.fsync(file.fileno())

            os.replace(
                temp_path,
                self.status_file,
            )

            temp_path = None

        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except OSError:
                    logger.exception(
                        "Could not remove temporary status file."
                    )

    def update_status(
        self,
        status,
        headline=None,
        error=None,
    ):
        """
        Update status and execution counters.

        Args:
            status: RUNNING, SUCCESS, PARTIAL_SUCCESS, FAILURE, etc.
            headline: Headline being processed.
            error: Optional error message.
        """
        try:
            # Keep the lock file persistent. Do not unlink it.
            with self.lock_file.open("a+") as lock_handle:
                fcntl.flock(
                    lock_handle.fileno(),
                    fcntl.LOCK_EX,
                )

                try:
                    data = self._read_status()

                    data["last_execution"] = (
                        datetime.now().astimezone().isoformat()
                    )

                    data["last_status"] = status

                    if headline is not None:
                        data["last_headline"] = str(headline)[:100]

                    if error is not None:
                        data["last_error"] = str(error)[:1000]
                    elif status in ("SUCCESS", "PARTIAL_SUCCESS"):
                        data["last_error"] = None

                    # Update counters.
                    if status == "SUCCESS":
                        data["success_count"] += 1

                    elif status == "PARTIAL_SUCCESS":
                        data["partial_success_count"] += 1

                    elif status in (
                        "FAILURE",
                        "TIMEOUT_FAILURE",
                    ):
                        data["failure_count"] += 1

                    # Count completed outcomes, not RUNNING updates.
                    if status in (
                        "SUCCESS",
                        "PARTIAL_SUCCESS",
                        "FAILURE",
                        "TIMEOUT_FAILURE",
                    ):
                        data["execution_count"] += 1

                    self._atomic_write(data)

                finally:
                    fcntl.flock(
                        lock_handle.fileno(),
                        fcntl.LOCK_UN,
                    )

        except Exception:
            logger.exception(
                "Unable to update automation status."
            )

    def get_status(self):
        """Return the latest saved status."""
        try:
            with self.lock_file.open("a+") as lock_handle:
                fcntl.flock(
                    lock_handle.fileno(),
                    fcntl.LOCK_SH,
                )

                try:
                    return self._read_status()

                finally:
                    fcntl.flock(
                        lock_handle.fileno(),
                        fcntl.LOCK_UN,
                    )

        except Exception:
            logger.exception(
                "Unable to read automation status."
            )

            return self.default_status.copy()

    def print_status(self):
        """Print a readable status report."""
        status = self.get_status()

        print("\n" + "=" * 70)
        print("NAUKRI AUTOMATION STATUS")
        print("=" * 70)

        print(
            f"  Last Execution:     "
            f"{status.get('last_execution') or 'Never'}"
        )

        print(
            f"  Last Status:        "
            f"{status.get('last_status', 'Unknown')}"
        )

        print(
            f"  Success Count:      "
            f"{status.get('success_count', 0)}"
        )

        print(
            f"  Partial Success:    "
            f"{status.get('partial_success_count', 0)}"
        )

        print(
            f"  Failure Count:      "
            f"{status.get('failure_count', 0)}"
        )

        print(
            f"  Total Executions:   "
            f"{status.get('execution_count', 0)}"
        )

        if status.get("last_headline"):
            print(
                f"  Last Headline:      "
                f"{status['last_headline'][:60]}"
            )

        if status.get("last_error"):
            print(
                f"  Last Error:         "
                f"{status['last_error'][:80]}"
            )

        print("=" * 70 + "\n")
