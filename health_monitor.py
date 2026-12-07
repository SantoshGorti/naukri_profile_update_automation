
"""
Health Monitor for Naukri profile automation.

Monitors:
- Network connectivity to Naukri.
- WebDriver responsiveness.
- ChromeDriver process health for the current worker.
- Optional Naukri profile accessibility.

The hourly supervisor is a separate process. Scheduler health is
therefore not inferred from the worker's Python thread count.
"""

import socket
import logging

from datetime import datetime

from config import NAUKRI_PROFILE_URL
from logger import get_logger


logger = get_logger(__name__)


class HealthMonitor:
    """Monitor health of the current automation worker."""

    def __init__(self):
        self.last_check = {}
        self.check_results = {}

    def _record_result(self, name, passed):
        """Store and return an individual check result."""
        self.check_results[name] = bool(passed)
        self.last_check[name] = datetime.now().astimezone().isoformat()
        return bool(passed)

    def check_scheduler_alive(self, timeout=5):
        """
        Scheduler health is owned by the external supervisor.

        A worker cannot establish supervisor health by counting its
        own Python threads. This method remains for compatibility.
        """
        logger.info(
            "[HEALTH] Scheduler is managed by the external supervisor."
        )

        return True

    def check_network_connectivity(
        self,
        host="www.naukri.com",
        port=443,
        timeout=5,
    ):
        """Verify that the worker can establish a TCP connection to Naukri."""
        logger.info("[HEALTH] Checking network connectivity...")

        try:
            with socket.create_connection(
                (host, port),
                timeout=timeout,
            ):
                logger.info(
                    "[HEALTH] Network connection successful: %s:%s",
                    host,
                    port,
                )

            return self._record_result("network", True)

        except (socket.timeout, OSError):
            logger.exception(
                "[HEALTH] Network connection failed: %s:%s",
                host,
                port,
            )

            return self._record_result("network", False)

    def check_webdriver_responsive(self, driver, timeout=10):
        """
        Verify that the current worker's WebDriver responds to commands.

        Note:
            Selenium's command timeout is not changed here. The timeout
            argument is retained for compatibility with existing callers.
        """
        logger.info("[HEALTH] Checking WebDriver responsiveness...")

        if driver is None:
            logger.error("[HEALTH] WebDriver is unavailable.")
            return self._record_result("webdriver", False)

        try:
            result = driver.execute_script("return 1")

            if result == 1:
                logger.info("[HEALTH] WebDriver is responsive.")
                return self._record_result("webdriver", True)

            logger.error(
                "[HEALTH] Unexpected WebDriver response: %s",
                result,
            )

            return self._record_result("webdriver", False)

        except Exception:
            logger.exception(
                "[HEALTH] WebDriver responsiveness check failed."
            )

            return self._record_result("webdriver", False)

    def check_profile_accessible(self, driver, timeout=15):
        """
        Verify that the Naukri profile page can be accessed.

        This method navigates the supplied browser. Authentication
        verification is also performed by NaukriAuthenticator, so this
        check is optional and should not be run unnecessarily.
        """
        logger.info("[HEALTH] Checking Naukri profile accessibility...")

        if driver is None:
            logger.error("[HEALTH] Cannot check profile: WebDriver is None.")
            return self._record_result("profile_access", False)

        original_timeout = None

        try:
            try:
                original_timeout = driver.timeouts.page_load
            except Exception:
                logger.warning(
                    "[HEALTH] Could not read the original page-load timeout."
                )

            driver.set_page_load_timeout(timeout)
            driver.get(NAUKRI_PROFILE_URL)

            current_url = driver.current_url.lower()

            if "login" in current_url:
                logger.error(
                    "[HEALTH] Naukri redirected the browser to login."
                )
                return self._record_result("profile_access", False)

            if "mnjuser/profile" not in current_url:
                logger.error(
                    "[HEALTH] Unexpected profile URL: %s",
                    current_url,
                )
                return self._record_result("profile_access", False)

            logger.info("[HEALTH] Naukri profile page is accessible.")

            return self._record_result("profile_access", True)

        except Exception:
            logger.exception(
                "[HEALTH] Profile accessibility check failed."
            )

            return self._record_result("profile_access", False)

        finally:
            if original_timeout is not None:
                try:
                    driver.set_page_load_timeout(original_timeout)
                except Exception:
                    logger.warning(
                        "[HEALTH] Could not restore page-load timeout."
                    )

    def check_chrome_process_alive(self, driver=None):
        """
        Check the ChromeDriver service belonging to this WebDriver.

        Does not use pgrep or scan unrelated Chrome processes.
        """
        logger.info(
            "[HEALTH] Checking current worker's ChromeDriver service..."
        )

        if driver is None:
            logger.warning(
                "[HEALTH] No WebDriver supplied for ChromeDriver check."
            )
            return self._record_result("chrome_process", False)

        try:
            service = getattr(driver, "service", None)
            process = getattr(service, "process", None)

            if process is None:
                logger.warning(
                    "[HEALTH] ChromeDriver process handle unavailable."
                )
                return self._record_result("chrome_process", False)

            alive = process.poll() is None

            if alive:
                logger.info(
                    "[HEALTH] Current worker's ChromeDriver is alive."
                )
            else:
                logger.error(
                    "[HEALTH] Current worker's ChromeDriver has exited."
                )

            return self._record_result("chrome_process", alive)

        except Exception:
            logger.exception(
                "[HEALTH] ChromeDriver process check failed."
            )

            return self._record_result("chrome_process", False)

    def run_pre_execution_checks(
        self,
        driver=None,
        check_network=True,
        check_scheduler=False,
        check_profile=False,
    ):
        """
        Run the requested health checks.

        Returns:
            dict:
                {
                    "timestamp": str,
                    "checks_performed": list,
                    "checks_passed": list,
                    "checks_failed": list,
                    "checks_skipped": list,
                    "all_passed": bool
                }

        Scheduler health is not a worker prerequisite because the
        supervisor is a separate process.
        """
        logger.info(
            "[HEALTH] Starting pre-execution health checks."
        )

        results = {
            "timestamp": datetime.now().astimezone().isoformat(),
            "checks_performed": [],
            "checks_passed": [],
            "checks_failed": [],
            "checks_skipped": [],
            "all_passed": True,
        }

        def add_result(name, passed):
            results["checks_performed"].append(name)

            if passed:
                results["checks_passed"].append(name)
            else:
                results["checks_failed"].append(name)
                results["all_passed"] = False

        # Check 1: Network connectivity.
        if check_network:
            add_result(
                "network",
                self.check_network_connectivity(),
            )

        # Check 2: Scheduler.
        # The supervisor owns scheduling and has its own process.
        if check_scheduler:
            logger.info(
                "[HEALTH] Scheduler check skipped: "
                "hourly scheduling is managed externally."
            )
            results["checks_skipped"].append("scheduler")

        # Check 3: WebDriver responsiveness.
        if driver is not None:
            add_result(
                "webdriver",
                self.check_webdriver_responsive(driver),
            )

            # Check 4: ChromeDriver belonging to this worker.
            add_result(
                "chrome_process",
                self.check_chrome_process_alive(driver),
            )

        # Check 5: Optional profile accessibility.
        if check_profile:
            if driver is None:
                logger.error(
                    "[HEALTH] Profile check requested without a WebDriver."
                )
                add_result("profile_access", False)
            else:
                add_result(
                    "profile_access",
                    self.check_profile_accessible(driver),
                )

        logger.info(
            "[HEALTH] Passed: %d/%d",
            len(results["checks_passed"]),
            len(results["checks_performed"]),
        )

        if results["checks_skipped"]:
            logger.info(
                "[HEALTH] Skipped: %s",
                ", ".join(results["checks_skipped"]),
            )

        if results["checks_failed"]:
            logger.error(
                "[HEALTH] Failed checks: %s",
                ", ".join(results["checks_failed"]),
            )
        else:
            logger.info("[HEALTH] All performed checks passed.")

        return results

    def get_health_summary(self):
        """Return the latest recorded health-check information."""
        return {
            "timestamp": datetime.now().astimezone().isoformat(),
            "check_results": self.check_results.copy(),
            "last_check": self.last_check.copy(),
            "all_healthy": (
                all(self.check_results.values())
                if self.check_results
                else False
            ),
        }
