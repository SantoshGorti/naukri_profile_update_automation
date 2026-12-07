
"""
Authentication module for Naukri profile automation.

Responsibilities:
- Initialize and manage a fresh Chrome WebDriver.
- Authenticate with Naukri.
- Verify the authenticated session.
- Close browser and ChromeDriver resources safely.

Process termination is owned by the hourly supervisor.
This module only manages the browser session created by this worker.
"""

import time

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    WebDriverException,
)

from exceptions import ExecutionTimeout

from config import (
    NAUKRI_LOGIN_PAGE_URL,
    NAUKRI_HOME_URL,
    NAUKRI_PROFILE_URL,
    NAUKRI_EMAIL,
    NAUKRI_PASSWORD,
    HEADLESS_MODE,
    BROWSER_TIMEOUT,
    IMPLICIT_WAIT,
    EXPLICIT_WAIT,
    LOCATORS,
    MAX_RETRIES,
    RETRY_DELAY_SECONDS,
    validate_credentials,
)

from logger import get_logger


logger = get_logger(__name__)


class NaukriAuthenticator:
    """Handles Naukri authentication and browser session management."""

    def __init__(self):
        self.driver = None
        self.chrome_service = None
        self.is_authenticated = False

        self._last_activity_time = None
        self._session_start_time = None

    def initialize_driver(self):
        """
        Initialize a fresh Chrome WebDriver.

        Selenium Manager resolves the ChromeDriver executable.
        The supervisor owns process-group termination, so this class
        does not scan or kill unrelated system processes.

        Returns:
            WebDriver: Initialized Chrome WebDriver.

        Raises:
            ExecutionTimeout: If initialization is interrupted.
            Exception: If browser initialization fails.
        """
        self.close_driver()

        logger.info("Initializing a fresh Chrome WebDriver.")

        try:
            options = webdriver.ChromeOptions()

            options.add_argument("--incognito")

            if HEADLESS_MODE:
                options.add_argument("--headless=new")

            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument(
                "--disable-blink-features=AutomationControlled"
            )
            options.add_argument("--disable-sync")
            options.add_argument("--no-first-run")
            options.add_argument("--no-default-browser-check")
            options.add_argument("--disable-default-apps")

            options.add_experimental_option(
                "excludeSwitches",
                ["enable-automation"],
            )

            options.add_experimental_option(
                "useAutomationExtension",
                False,
            )

            options.add_argument(
                "--user-agent=Mozilla/5.0 "
                "(Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )

            prefs = {
                "credentials_enable_service": False,
                "profile.password_manager_enabled": False,
                "profile.default_content_settings.popups": 0,
                "profile.managed_default_content_settings.popups": 0,
            }

            options.add_experimental_option("prefs", prefs)

            self.chrome_service = Service()

            logger.info(
                "Starting Chrome WebDriver using Selenium Manager."
            )

            # Selenium starts and manages the supplied Service.
            self.driver = webdriver.Chrome(
                service=self.chrome_service,
                options=options,
            )

            self.driver.set_page_load_timeout(BROWSER_TIMEOUT)
            self.driver.implicitly_wait(IMPLICIT_WAIT)

            self.is_authenticated = False
            self._session_start_time = time.time()
            self._last_activity_time = time.time()

            logger.info("Chrome WebDriver initialized successfully.")

            return self.driver

        except ExecutionTimeout:
            logger.error(
                "WebDriver initialization interrupted by execution timeout."
            )
            self.close_driver()
            raise

        except Exception:
            logger.exception("Chrome WebDriver initialization failed.")
            self.close_driver()
            raise

    def initialize_driver_fresh(self):
        """Explicitly initialize a new browser session."""
        return self.initialize_driver()

    def get_driver(self):
        """Return the current driver, initializing one if necessary."""
        if self.driver is None:
            self.initialize_driver()

        return self.driver

    def login(self, retry_count=0):
        """
        Authenticate with Naukri.

        Returns:
            bool: True if authentication succeeds, otherwise False.
        """
        if self.driver is None:
            self.initialize_driver()

        try:
            validate_credentials()

            if self.is_authenticated:
                logger.info(
                    "Existing authenticated session detected. "
                    "Verifying session."
                )

                if self._verify_naukri_authentication():
                    logger.info("Existing Naukri session is valid.")
                    return True

                logger.warning(
                    "Existing session is invalid. "
                    "Starting authentication again."
                )

                self.is_authenticated = False

            logger.info(
                "Starting Naukri login attempt %s/%s.",
                retry_count + 1,
                MAX_RETRIES,
            )

            # Step 1: Open Naukri homepage.
            logger.info("Opening Naukri homepage.")

            self.driver.get(NAUKRI_HOME_URL)

            time.sleep(2)

            # Step 2: Locate and click homepage login button.
            try:
                login_button = WebDriverWait(
                    self.driver,
                    EXPLICIT_WAIT,
                ).until(
                    EC.element_to_be_clickable(
                        LOCATORS["login_button_homepage"]
                    )
                )

                login_button.click()

                logger.info(
                    "Homepage login button clicked."
                )

            except TimeoutException:
                logger.warning(
                    "Homepage login button not found. "
                    "Opening the login page directly."
                )

                self.driver.get(NAUKRI_LOGIN_PAGE_URL)

            # Step 3: Locate email field.
            email_field = WebDriverWait(
                self.driver,
                EXPLICIT_WAIT,
            ).until(
                EC.presence_of_element_located(
                    LOCATORS["login_email_field"]
                )
            )

            # Step 4: Enter email.
            email_field.clear()
            email_field.send_keys(NAUKRI_EMAIL)

            logger.info("Email entered.")

            # Step 5: Locate and enter password.
            password_field = WebDriverWait(
                self.driver,
                EXPLICIT_WAIT,
            ).until(
                EC.presence_of_element_located(
                    LOCATORS["login_password_field"]
                )
            )

            password_field.clear()
            password_field.send_keys(NAUKRI_PASSWORD)

            logger.info("Password entered.")

            # Step 6: Submit login form.
            login_button = WebDriverWait(
                self.driver,
                EXPLICIT_WAIT,
            ).until(
                EC.element_to_be_clickable(
                    LOCATORS["login_button"]
                )
            )

            login_button.click()

            logger.info("Login form submitted.")

            # Step 7: Wait for the login navigation to complete.
            WebDriverWait(
                self.driver,
                EXPLICIT_WAIT,
            ).until(
                lambda driver: (
                    "login" not in driver.current_url.lower()
                )
            )

            # Step 8: Verify the actual authenticated profile session.
            if not self._verify_naukri_authentication():
                raise RuntimeError(
                    "Login submission completed, but Naukri "
                    "authentication could not be verified."
                )

            self.is_authenticated = True
            self._session_start_time = time.time()
            self._last_activity_time = time.time()

            logger.info("Naukri authentication successful.")

            return True

        except ExecutionTimeout:
            logger.error("Login interrupted by execution timeout.")
            raise

        except TimeoutException:
            logger.exception(
                "Timed out while waiting for Naukri login elements."
            )

            return self._retry_login(retry_count)

        except NoSuchElementException:
            logger.exception(
                "A required login element was not found. "
                "Check the locators in config.py."
            )

            return False

        except WebDriverException:
            logger.exception(
                "WebDriver error during Naukri authentication."
            )

            return self._retry_login(retry_count)

        except Exception:
            logger.exception("Naukri authentication failed.")
            return False

    def _retry_login(self, retry_count):
        """Retry authentication with a fresh browser session."""
        if retry_count + 1 >= MAX_RETRIES:
            logger.error(
                "Maximum login retry attempts reached."
            )
            return False

        logger.warning(
            "Retrying login after %s seconds.",
            RETRY_DELAY_SECONDS,
        )

        time.sleep(RETRY_DELAY_SECONDS)

        self.close_driver()

        self.initialize_driver()

        return self.login(retry_count + 1)

    def _verify_naukri_authentication(self):
        """
        Verify that the current browser session is authenticated.

        Checks:
        1. WebDriver is responsive.
        2. Browser is on an authenticated page (profile or homepage).
        3. Browser is not redirected to the login page.

        Returns:
            bool: True if authenticated.
        """
        try:
            if self.driver is None:
                logger.warning(
                    "Cannot verify authentication: driver is unavailable."
                )
                return False

            # Check current URL for authentication status
            current_url = self.driver.current_url.lower()

            if "login" in current_url:
                logger.warning(
                    "Browser is currently on the login page."
                )
                return False

            # If on authenticated homepage or profile, we're good
            if "mnjuser/homepage" in current_url or "mnjuser/profile" in current_url:
                logger.info(
                    "Authenticated session verified at: %s",
                    self.driver.current_url,
                )
                self._last_activity_time = time.time()
                return True

            # Try navigating to profile with a short timeout
            logger.info("Attempting to verify profile page access...")
            try:
                self.driver.set_page_load_timeout(10)  # Short timeout for profile access
                self.driver.get(NAUKRI_PROFILE_URL)
                self.driver.set_page_load_timeout(BROWSER_TIMEOUT)
                
                self._last_activity_time = time.time()
                logger.info(
                    "Successfully navigated to profile page."
                )
                return True

            except TimeoutException:
                # Profile page didn't load, but if homepage works, that's good enough
                logger.warning(
                    "Profile page access timed out, verifying homepage instead..."
                )
                self.driver.set_page_load_timeout(BROWSER_TIMEOUT)
                self.driver.get(NAUKRI_LOGGED_IN_HOMEPAGE)
                
                if "mnjuser/homepage" in self.driver.current_url.lower():
                    logger.info(
                        "Authenticated session verified via homepage."
                    )
                    self._last_activity_time = time.time()
                    return True
                else:
                    logger.warning(
                        "Could not verify authentication. Current URL: %s",
                        self.driver.current_url,
                    )
                    return False

        except ExecutionTimeout:
            logger.error(
                "Authentication verification interrupted by timeout."
            )
            raise

        except Exception:
            logger.exception(
                "Error while verifying Naukri authentication."
            )
            return False

    def verify_session_active(self):
        """Check whether the current Naukri session remains active."""
        if self.driver is None:
            return False

        try:
            return self._verify_naukri_authentication()

        except ExecutionTimeout:
            raise

        except Exception:
            logger.exception(
                "Session verification failed."
            )

            self.is_authenticated = False
            return False

    def close_driver(self):
        """
        Close the current WebDriver and stop its ChromeDriver service.

        Process-level forced termination is deliberately left to the
        supervisor, which owns the worker process group.
        """
        driver = self.driver
        service = self.chrome_service

        # Clear references first so repeated cleanup is safe.
        self.driver = None
        self.chrome_service = None

        self.is_authenticated = False
        self._last_activity_time = None
        self._session_start_time = None

        if driver is not None:
            try:
                logger.info("Closing Chrome WebDriver.")
                driver.quit()
                logger.info("Chrome WebDriver closed.")

            except Exception:
                logger.exception(
                    "Graceful WebDriver shutdown failed."
                )

        if service is not None:
            try:
                logger.info("Stopping ChromeDriver service.")
                service.stop()
                logger.info("ChromeDriver service stopped.")

            except Exception:
                logger.exception(
                    "ChromeDriver service shutdown failed."
                )

    def __enter__(self):
        self.initialize_driver()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close_driver()
        return False
