
"""
Hourly supervisor for Naukri profile automation.

Responsibilities:
- Run continuously as the main automation supervisor.
- Start one worker for each hourly slot at HH:00.
- Stop the previous worker's entire process group before replacement.
- Prevent overlapping workers.
- Prevent multiple supervisor instances.
- Persist the last successfully started hourly slot.
- Avoid duplicate launches after supervisor restarts.

The supervisor does not perform browser automation itself.
"""

import json
import os
import signal
import sys
import tempfile
import time

from datetime import datetime
from pathlib import Path

from config import (
    SUPERVISOR_LOCK_FILE,
    SCHEDULER_STATE_FILE,
    SCHEDULER_POLL_SECONDS,
    EXECUTION_LOCK_FILE,
)

from execution_lock import ExecutionLock
from logger import get_logger
from run_with_timeout import WorkerProcess
from scheduler import ExecutionScheduler


logger = get_logger(__name__)


class HourlySupervisor:
    """Controls worker processes at hourly boundaries."""

    def __init__(self):
        self.scheduler = ExecutionScheduler()

        self.supervisor_lock = ExecutionLock(
            SUPERVISOR_LOCK_FILE
        )

        self.worker = None
        self.running = True
        self.last_started_slot = None

    # --------------------------------------------------------
    # PERSISTENT SCHEDULER STATE
    # --------------------------------------------------------

    def _load_state(self):
        """Load the last successfully started hourly slot."""
        state_file = Path(
            SCHEDULER_STATE_FILE
        )

        try:
            if not state_file.exists():
                return None

            with state_file.open(
                "r",
                encoding="utf-8",
            ) as file_handle:

                state = json.load(file_handle)

            if not isinstance(state, dict):
                raise ValueError(
                    "Scheduler state must be a JSON object."
                )

            slot = state.get(
                "last_started_slot"
            )

            if isinstance(slot, str) and slot.strip():
                logger.info(
                    "Loaded last started hourly slot: %s",
                    slot,
                )

                return slot

            return None

        except (
            OSError,
            json.JSONDecodeError,
            ValueError,
        ):
            logger.exception(
                "Could not load scheduler state. "
                "Execution-lock checks will protect against overlap."
            )

            return None

    def _save_state(self, slot_key):
        """Atomically persist a successfully started hourly slot."""
        state_file = Path(
            SCHEDULER_STATE_FILE
        )

        state_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        state = {
            "last_started_slot": slot_key,
            "updated_at": datetime.now().astimezone().isoformat(),
        }

        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(state_file.parent),
                prefix=f".{state_file.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(
                    state,
                    temporary_file,
                    indent=2,
                )

                temporary_file.flush()
                os.fsync(
                    temporary_file.fileno()
                )

            os.replace(
                temporary_path,
                state_file,
            )

            # Best-effort directory entry durability.
            try:
                directory_fd = os.open(
                    str(state_file.parent),
                    os.O_RDONLY,
                )

                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)

            except OSError:
                logger.warning(
                    "Could not fsync scheduler-state directory.",
                    exc_info=True,
                )

            logger.info(
                "Persisted successfully started slot: %s",
                slot_key,
            )

            return True

        except OSError:
            logger.exception(
                "Failed to persist scheduler state."
            )

            if (
                temporary_path
                and temporary_path.exists()
            ):
                try:
                    temporary_path.unlink()
                except OSError:
                    logger.warning(
                        "Could not remove temporary scheduler state file."
                    )

            return False

    # --------------------------------------------------------
    # WORKER MANAGEMENT
    # --------------------------------------------------------

    def _stop_worker(self):
        """
        Stop the complete worker process group.

        Do not discard the WorkerProcess reference until termination
        has been confirmed.
        """
        if self.worker is None:
            return True

        logger.info(
            "Checking previous worker process group."
        )

        try:
            if not self.worker.process_group_alive:
                logger.info(
                    "Previous worker process group has already exited."
                )

                self.worker = None
                return True

            logger.warning(
                "Stopping previous worker before the next hourly slot."
            )

            stopped = self.worker.terminate()

            if not stopped:
                logger.critical(
                    "Previous worker process group is still present. "
                    "A replacement worker will NOT be started."
                )

                return False

            # Verify again rather than trusting only the return value.
            if self.worker.process_group_alive:
                logger.critical(
                    "Worker termination returned success, but its "
                    "process group still exists. Refusing replacement."
                )

                return False

            logger.info(
                "Previous worker process group is confirmed stopped."
            )

            self.worker = None
            return True

        except Exception:
            logger.exception(
                "Error while stopping previous worker."
            )

            return False

    def _execution_lock_is_available(self):
        """
        Check whether another process currently owns the execution lock.

        The lock is released immediately after the check. The worker
        acquires it again before performing automation, providing a
        second layer of protection against overlap.
        """
        execution_lock = ExecutionLock(
            EXECUTION_LOCK_FILE
        )

        acquired = False

        try:
            acquired = execution_lock.acquire()

            if not acquired:
                return False

            return True

        except Exception:
            logger.exception(
                "Could not inspect execution lock."
            )

            return False

        finally:
            if acquired:
                try:
                    execution_lock.release()
                except Exception:
                    logger.exception(
                        "Could not release execution-lock probe."
                    )

    def _start_worker(self, slot_key):
        """Start one worker and persist its hourly slot."""
        logger.info(
            "Starting worker for hourly slot: %s",
            slot_key,
        )

        candidate = WorkerProcess()

        try:
            candidate.start()

        except Exception:
            logger.exception(
                "Failed to start worker for slot %s.",
                slot_key,
            )

            return False

        # Keep the process reference immediately after successful launch.
        self.worker = candidate

        # Persist only after the process has successfully started.
        if not self._save_state(slot_key):
            logger.critical(
                "Worker started but scheduler state could not be saved. "
                "Terminating worker to avoid an untracked execution."
            )

            if not self._stop_worker():
                logger.critical(
                    "Worker could not be terminated after state-save failure."
                )

            return False

        self.last_started_slot = slot_key

        logger.info(
            "Worker launched successfully. Slot=%s, PID=%s",
            slot_key,
            candidate.pid,
        )

        return True

    # --------------------------------------------------------
    # HOURLY SLOT RECONCILIATION
    # --------------------------------------------------------

    def _process_current_slot(self):
        """Reconcile the current hourly slot with worker state."""
        current_slot = self.scheduler.get_current_slot()

        current_slot_key = self.scheduler.get_slot_key(
            current_slot
        )

        if current_slot_key == self.last_started_slot:
            return

        logger.info(
            "New hourly slot detected: %s",
            current_slot_key,
        )

        # Stop the previous worker's entire process group first.
        if not self._stop_worker():
            logger.critical(
                "Skipping slot %s because the previous worker "
                "could not be confirmed stopped.",
                current_slot_key,
            )
            return

        # Protect against workers left behind by an unexpected
        # supervisor termination or restart.
        if not self._execution_lock_is_available():
            logger.critical(
                "Execution lock is held by another process. "
                "Skipping slot %s to prevent overlapping automation.",
                current_slot_key,
            )

            # Do not retry this same slot every polling cycle.
            # The existing worker may be an orphan from an earlier
            # supervisor instance.
            self.last_started_slot = current_slot_key
            return

        self._start_worker(
            current_slot_key
        )

    # --------------------------------------------------------
    # SIGNAL HANDLING
    # --------------------------------------------------------

    def _handle_signal(self, signum, frame):
        """Request a controlled supervisor shutdown."""
        try:
            signal_name = signal.Signals(signum).name
        except ValueError:
            signal_name = str(signum)

        logger.warning(
            "Supervisor received %s. Shutdown requested.",
            signal_name,
        )

        self.running = False

    # --------------------------------------------------------
    # MAIN SUPERVISOR LOOP
    # --------------------------------------------------------

    def run(self):
        """Run the hourly supervisor until shutdown is requested."""
        if not self.supervisor_lock.acquire():
            logger.critical(
                "Another supervisor instance is already running. "
                "Exiting."
            )

            return 1

        logger.info("=" * 65)
        logger.info("Naukri hourly supervisor started.")
        logger.info("Hourly execution target: HH:00")
        logger.info("=" * 65)

        exit_code = 0

        try:
            self.last_started_slot = self._load_state()

            signal.signal(
                signal.SIGTERM,
                self._handle_signal,
            )

            signal.signal(
                signal.SIGINT,
                self._handle_signal,
            )

            while self.running:
                try:
                    self._process_current_slot()

                except Exception:
                    logger.exception(
                        "Unexpected error in supervisor loop."
                    )

                time.sleep(
                    max(1, SCHEDULER_POLL_SECONDS)
                )

        except Exception:
            logger.exception(
                "Fatal supervisor error."
            )

            exit_code = 1

        finally:
            logger.info(
                "Supervisor shutdown initiated."
            )

            stopped = self._stop_worker()

            if not stopped:
                logger.critical(
                    "Worker process group could not be confirmed stopped. "
                    "Manual process inspection is required."
                )

                exit_code = 1

            # The supervisor lock is released when this process exits.
            # Do not claim a clean shutdown if worker termination failed.
            self.supervisor_lock.release()

            logger.info(
                "Supervisor shutdown completed with exit code %s.",
                exit_code,
            )

        return exit_code


def main():
    supervisor = HourlySupervisor()
    return supervisor.run()


if __name__ == "__main__":
    sys.exit(main())
