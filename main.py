
"""
Naukri Profile Automation - Single Execution Worker.

This process performs exactly one resume headline update.
Hourly scheduling and worker replacement are handled by the supervisor.

Usage:
    python3 main.py --once
"""

import argparse
import signal
import sys

from auth import NaukriAuthenticator
from profile import NaukriProfileManager
from scheduler import ExecutionScheduler
from logger import get_logger, ExecutionLogger, take_screenshot
from status import StatusTracker
from execution_lock import ExecutionLockGuard
from health_monitor import HealthMonitor


logger = get_logger(__name__)


class WorkerTermination(BaseException):
    """
    Raised when the supervisor requests worker termination.

    BaseException is intentional: ordinary application code that catches
    Exception must not accidentally swallow a supervisor termination.
    """


def handle_termination_signal(signum, frame):
    """Convert termination signals into a catchable termination request."""
    signal_name = signal.Signals(signum).name

    logger.warning(
        "Worker received termination signal: %s",
        signal_name,
    )

    raise WorkerTermination(
        f"Worker terminated by signal {signal_name}"
    )


class NaukriAutomation:
    """Executes one complete Naukri resume headline update."""

    def __init__(self):
        self.authenticator = NaukriAuthenticator()
        self.scheduler = ExecutionScheduler()
        self.status_tracker = StatusTracker()
        self.execution_logger = ExecutionLogger()
        self.health_monitor = HealthMonitor()

        self.execution_lock = ExecutionLockGuard()
        self.driver = None
        self._lock_acquired = False
        self._cleanup_completed = False

    def _record_result(
        self,
        status,
        headline=None,
        verification_result=False,
        error_message=None,
        screenshot_path=None,
    ):
        """Persist the execution result in both tracking systems."""

        try:
            self.execution_logger.log_execution(
                status=status,
                headline=headline,
                verification_result=verification_result,
                error_message=error_message,
                screenshot_path=screenshot_path,
            )
        except Exception:
            logger.exception(
                "Failed to write execution history."
            )

        try:
            self.status_tracker.update_status(
                status=status,
                headline=headline,
                error=error_message,
            )
        except Exception:
            logger.exception(
                "Failed to update execution status."
            )

    def _check_health(self, description, **kwargs):
        """
        Run health checks and validate the structured result.

        HealthMonitor returns a dictionary. Checking the dictionary
        directly as a Boolean would incorrectly treat failed checks
        as successful because non-empty dictionaries are truthy.
        """
        logger.info("%s", description)

        result = self.health_monitor.run_pre_execution_checks(
            **kwargs
        )

        if not isinstance(result, dict):
            raise RuntimeError(
                "Health monitor returned an unexpected result type."
            )

        if result.get("all_passed") is not True:
            failed_checks = result.get(
                "checks_failed",
                [],
            )

            raise RuntimeError(
                f"{description} failed. "
                f"Failed checks: {failed_checks}"
            )

        logger.info(
            "%s passed. Checks performed: %s",
            description,
            result.get("checks_performed", []),
        )

        return result

    def _capture_failure_screenshot(self):
        """Capture a screenshot when a browser is available."""
        if self.driver is None:
            return None

        try:
            return take_screenshot(
                self.driver,
                "execution_failure",
            )
        except Exception:
            logger.exception(
                "Failed to capture failure screenshot."
            )
            return None

    def execute_update_cycle(self):
        """
        Execute one headline update.

        Returns:
            True: Update and verification succeeded.
            False: Execution failed, was interrupted, or was skipped.
        """
        selected_headline = None
        verification_result = False

        logger.info("=" * 65)
        logger.info("Starting Naukri headline update worker.")
        logger.info("=" * 65)

        # Prevent concurrent workers from updating the profile.
        if not self.execution_lock.acquire():
            logger.warning(
                "Another worker owns the execution lock. "
                "This worker will exit without starting."
            )
            return False

        self._lock_acquired = True

        try:
            # Mark the worker as active. This also makes an unexpected
            # process termination visible in the status file.
            self.status_tracker.update_status(
                status="RUNNING",
            )

            # Step 1: Check network readiness.
            self._check_health(
                "Running network health checks.",
                driver=None,
                check_network=True,
                check_scheduler=False,
                check_profile=False,
            )

            # Step 2: Initialize a fresh browser session.
            logger.info(
                "Initializing a fresh browser session."
            )

            self.authenticator.initialize_driver_fresh()
            self.driver = self.authenticator.get_driver()

            if self.driver is None:
                raise RuntimeError(
                    "Browser initialization did not return a driver."
                )

            # Step 3: Check browser responsiveness.
            self._check_health(
                "Running browser health checks.",
                driver=self.driver,
                check_network=False,
                check_scheduler=False,
                check_profile=False,
            )

            # Step 4: Authenticate.
            logger.info("Authenticating with Naukri.")

            login_success = self.authenticator.login()

            if not login_success:
                raise RuntimeError(
                    "Naukri authentication failed."
                )

            # Step 5: Select the next headline.
            selected_headline = self.scheduler.get_next_headline()

            if not selected_headline:
                raise RuntimeError(
                    "No valid resume headline is available."
                )

            logger.info(
                "Selected a headline for this execution."
            )

            # Step 6: Update and verify the resume headline.
            profile_manager = NaukriProfileManager(
                self.driver
            )

            update_success, verification_result = (
                profile_manager.update_and_verify_headline(
                    selected_headline
                )
            )

            if update_success and verification_result:
                execution_status = "SUCCESS"
                error_message = None

                logger.info(
                    "Headline update and verification succeeded."
                )

            elif update_success:
                execution_status = "PARTIAL_SUCCESS"
                error_message = (
                    "Headline update was reported successful, "
                    "but verification did not confirm the saved value."
                )

                logger.warning(error_message)

            else:
                raise RuntimeError(
                    "Naukri headline update failed."
                )

            self._record_result(
                status=execution_status,
                headline=selected_headline,
                verification_result=verification_result,
                error_message=error_message,
            )

            return execution_status == "SUCCESS"

        except WorkerTermination as exc:
            error_message = str(exc)

            logger.warning(
                "Worker execution interrupted: %s",
                error_message,
            )

            # Record interruption separately. It is not a normal
            # failure and should not increment the failure counter.
            self._record_result(
                status="INTERRUPTED",
                headline=selected_headline,
                verification_result=verification_result,
                error_message=error_message,
            )

            return False

        except Exception as exc:
            error_message = str(exc)

            logger.exception(
                "Headline update execution failed."
            )

            screenshot_path = self._capture_failure_screenshot()

            self._record_result(
                status="FAILURE",
                headline=selected_headline,
                verification_result=verification_result,
                error_message=error_message,
                screenshot_path=screenshot_path,
            )

            return False

        finally:
            self.cleanup()

            logger.info(
                "Worker execution cycle finished."
            )
            logger.info("=" * 65)

    def run_once(self):
        """Run exactly one update cycle."""
        return self.execute_update_cycle()

    def cleanup(self):
        """Close the browser and release the execution lock exactly once."""
        if self._cleanup_completed:
            return

        self._cleanup_completed = True

        logger.info("Starting worker cleanup.")

        try:
            self.authenticator.close_driver()
        except Exception:
            logger.exception(
                "Browser cleanup failed."
            )

        self.driver = None

        if self._lock_acquired:
            try:
                self.execution_lock.release()
            except Exception:
                logger.exception(
                    "Execution lock cleanup failed."
                )
            finally:
                self._lock_acquired = False

        logger.info("Worker cleanup completed.")


def main():
    parser = argparse.ArgumentParser(
        description="Naukri single-execution automation worker."
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Execute one headline update and exit.",
    )

    args = parser.parse_args()

    if not args.once:
        parser.error(
            "This worker only supports --once. "
            "Start hourly scheduling through launcher.py."
        )

    # The supervisor uses SIGTERM to replace an old worker.
    signal.signal(
        signal.SIGTERM,
        handle_termination_signal,
    )

    signal.signal(
        signal.SIGINT,
        handle_termination_signal,
    )

    automation = None

    try:
        automation = NaukriAutomation()

        success = automation.run_once()

        return 0 if success else 1

    except WorkerTermination:
        logger.warning(
            "Worker stopped by termination request."
        )
        return 2

    except Exception:
        logger.exception(
            "Unexpected worker-level error."
        )
        return 1

    finally:
        if automation is not None:
            automation.cleanup()


if __name__ == "__main__":
    sys.exit(main())
