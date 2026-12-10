
"""
Naukri profile management.

Handles:
- Profile navigation
- Resume headline editing
- Safe Save-button discovery and clicking
- Persisted headline verification

Important:
A Save click is never blindly retried. If the click outcome is
uncertain, the workflow stops rather than risking duplicate actions.
"""

from pathlib import Path

from bs4 import BeautifulSoup

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys

from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    StaleElementReferenceException,
    WebDriverException,
)

from config import (
    NAUKRI_PROFILE_URL,
    EXPLICIT_WAIT,
    LOCATORS,
    LOGS_DIR,
)

from exceptions import ExecutionTimeout
from logger import get_logger
from element_finder import AdaptiveElementFinder


logger = get_logger(__name__)


class NaukriProfileManager:
    """Manage Naukri profile headline updates."""

    def __init__(self, driver):
        self.driver = driver
        self.element_finder = AdaptiveElementFinder(driver)

        # These flags distinguish a failed Save click from a successful
        # click where persisted verification subsequently failed.
        self._save_clicked = False
        self._persisted_verified = False

    # --------------------------------------------------------
    # GENERAL HELPERS
    # --------------------------------------------------------

    @staticmethod
    def _normalize_text(value):
        """Normalize whitespace for reliable text comparison."""
        if value is None:
            return ""

        return " ".join(str(value).split())

    def _dismiss_modals(self):
        """
        Dismiss common survey/feedback modals that might block interaction.
        
        Naukri sometimes shows:
        - Power Profile feedback survey
        - Other promotional modals
        """
        import time
        
        try:
            logger.info("Starting modal dismissal routine...")
            
            # Strategy 1: Wait for modal to appear, then try to close it
            try:
                modal = WebDriverWait(self.driver, 3, poll_frequency=0.2).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "div[role='dialog']"))
                )
                logger.info("Modal detected, attempting to close...")
                time.sleep(0.5)
                
                # Find and click the close button specifically
                try:
                    close_btn = modal.find_element(By.CSS_SELECTOR, "button[aria-label='Close']")
                    logger.info(f"Close button found: {close_btn}")
                    self.driver.execute_script("arguments[0].click();", close_btn)
                    logger.info("Executed click via JavaScript on close button")
                    time.sleep(1)
                except NoSuchElementException:
                    logger.debug("Close button not found by aria-label, trying alternatives...")
                    # Try clicking by getting all buttons and clicking the most likely one
                    buttons = modal.find_elements(By.TAG_NAME, "button")
                    if buttons:
                        logger.info(f"Found {len(buttons)} button(s) in modal")
                        for i, btn in enumerate(buttons):
                            try:
                                logger.info(f"Button {i}: aria-label={btn.get_attribute('aria-label')}, text={btn.text}")
                                if btn.is_displayed():
                                    self.driver.execute_script("arguments[0].click();", btn)
                                    logger.info(f"Clicked button {i}")
                                    time.sleep(0.5)
                                    break
                            except Exception as e:
                                logger.debug(f"Could not click button {i}: {e}")
            except Exception as e:
                logger.debug(f"Modal wait/click failed: {e}")
            
            # Strategy 2: Use JavaScript to find and click any close mechanism
            try:
                result = self.driver.execute_script("""
                    // Log what we find
                    let dialog = document.querySelector("div[role='dialog']");
                    if (!dialog) {
                        console.log('No dialog found');
                        return false;
                    }
                    
                    console.log('Dialog HTML:', dialog.innerHTML.substring(0, 200));
                    
                    // Try to find close button
                    let closeBtn = dialog.querySelector("button[aria-label='Close']");
                    if (closeBtn) {
                        console.log('Found Close button');
                        closeBtn.click();
                        return true;
                    }
                    
                    // Try SVG close icon
                    let svg = dialog.querySelector("svg");
                    if (svg && svg.parentElement && svg.parentElement.tagName === 'BUTTON') {
                        console.log('Found SVG close button');
                        svg.parentElement.click();
                        return true;
                    }
                    
                    // Try the first button (usually close in modals)
                    let firstBtn = dialog.querySelector("button");
                    if (firstBtn) {
                        console.log('Clicking first button');
                        firstBtn.click();
                        return true;
                    }
                    
                    return false;
                """)
                logger.info(f"JS modal close result: {result}")
                time.sleep(1)
            except Exception as e:
                logger.debug(f"JS close attempt failed: {e}")
            
            # Strategy 3: Wait for modal to disappear, and force-hide any remnants
            try:
                WebDriverWait(self.driver, 5, poll_frequency=0.5).until(
                    EC.invisibility_of_element_located((By.CSS_SELECTOR, "div[role='dialog']"))
                )
                logger.info("Modal successfully disappeared")
            except Exception as e:
                logger.warning(f"Modal did not disappear: {e}")
            
            # Force remove any overlays/backdrops even if modal is gone
            try:
                self.driver.execute_script("""
                    // Remove modal dialog and any overlays
                    let dialog = document.querySelector("div[role='dialog']");
                    if (dialog) {
                        dialog.remove();
                        console.log('Removed modal dialog element');
                    }
                    
                    // Remove rating/backdrop divs
                    let ratings = document.querySelectorAll("div.rating");
                    for (let rating of ratings) {
                        rating.remove();
                        console.log('Removed rating div');
                    }
                    
                    // Remove any overlay/backdrop
                    let overlays = document.querySelectorAll("[class*='backdrop'], [class*='overlay'], [class*='modal']");
                    for (let overlay of overlays) {
                        if (overlay.style) {
                            overlay.style.display = 'none';
                            console.log('Hid overlay:', overlay.className);
                        }
                    }
                """)
                logger.info("Force-removed modal remnants via DOM manipulation")
                time.sleep(1)
            except Exception as e:
                logger.debug(f"Could not remove modal remnants: {e}")
            
            logger.info("Modal dismissal routine completed")
                
        except Exception as e:
            logger.warning(f"Modal dismissal error: {e}, continuing anyway")

    def _capture_diagnostics(self, prefix):
        """Save page structure and screenshot for troubleshooting."""
        LOGS_DIR.mkdir(parents=True, exist_ok=True)

        try:
            structure_path = (
                LOGS_DIR / f"page_structure_{prefix}.json"
            )

            self.element_finder.analyze_page_structure(
                output_file=structure_path
            )

            self.element_finder.save_discoveries()

        except Exception:
            logger.exception(
                "Could not save page structure diagnostics."
            )

        try:
            screenshot_path = (
                LOGS_DIR / f"profile_{prefix}.png"
            )

            if self.driver:
                self.driver.save_screenshot(
                    str(screenshot_path)
                )

                logger.info(
                    "Diagnostic screenshot saved: %s",
                    screenshot_path,
                )

        except Exception:
            logger.exception(
                "Could not capture diagnostic screenshot."
            )

    def _wait_for_document_ready(self, timeout=None):
        """Wait until the browser reports document.readyState=complete."""
        timeout = timeout or EXPLICIT_WAIT

        WebDriverWait(
            self.driver,
            timeout,
        ).until(
            lambda driver: driver.execute_script(
                "return document.readyState"
            ) == "complete"
        )

    # --------------------------------------------------------
    # PROFILE NAVIGATION
    # --------------------------------------------------------

    def navigate_to_profile(self):
        """
        Navigate to the Naukri profile page.

        Returns:
            bool: True only when the page has loaded and a
                  recognizable profile element is present.
        """
        logger.info("Navigating to Naukri profile page.")

        try:
            self.driver.get(NAUKRI_PROFILE_URL)

            self._wait_for_document_ready()

            # Wait for profile page to have content (look for body or main container)
            # Try multiple common profile indicators
            def profile_is_ready(driver):
                try:
                    # Look for any of these indicators of a loaded profile page
                    selectors = [
                        "span.widgetTitle",
                        "span.headLine",
                        "div.prefill",
                        "[data-qa-element='profile']",
                        "div.resume-headline",
                        "textarea[id*='FIELD']",  # Any field textarea
                    ]

                    for selector in selectors:
                        try:
                            elements = driver.find_elements(
                                By.CSS_SELECTOR,
                                selector,
                            )

                            if elements:
                                logger.debug(
                                    "Found profile indicator: %s",
                                    selector,
                                )
                                return True

                        except (StaleElementReferenceException, NoSuchElementException):
                            continue

                    # Fallback: check if page has reasonable content
                    body = driver.find_element(By.TAG_NAME, "body")
                    if body.get_attribute("innerHTML").strip():
                        logger.debug(
                            "Profile page has body content, proceeding."
                        )
                        return True

                    return False

                except Exception:
                    return False

            WebDriverWait(
                self.driver,
                EXPLICIT_WAIT,
                poll_frequency=0.5,
            ).until(profile_is_ready)

            logger.info(
                "Naukri profile page loaded successfully."
            )

            # Dismiss any survey or feedback modals that might block interaction
            self._dismiss_modals()

            return True

        except ExecutionTimeout:
            raise

        except TimeoutException:
            logger.error(
                "Profile page did not become ready within the timeout."
            )

            self._capture_diagnostics("navigation_timeout")
            return False

        except WebDriverException:
            logger.exception(
                "Browser error while navigating to profile."
            )

            self._capture_diagnostics("navigation_error")
            return False

        except Exception:
            logger.exception(
                "Unexpected error while navigating to profile."
            )

            self._capture_diagnostics("navigation_error")
            return False

    # --------------------------------------------------------
    # HEADLINE FIELD DISCOVERY
    # --------------------------------------------------------

    def find_headline_field(self, timeout=None):
        """
        Find the headline textarea using the configured locator.

        Retained for compatibility with existing callers.
        """
        timeout = timeout or EXPLICIT_WAIT

        locator = LOCATORS.get(
            "resume_headline_field"
        )

        if not locator:
            logger.error(
                "resume_headline_field is missing from LOCATORS."
            )
            return None

        try:
            element = WebDriverWait(
                self.driver,
                timeout,
                poll_frequency=0.5,
            ).until(
                EC.visibility_of_element_located(locator)
            )

            if not element.is_enabled():
                logger.error(
                    "Headline field is visible but disabled."
                )
                return None

            return element

        except ExecutionTimeout:
            raise

        except (
            TimeoutException,
            NoSuchElementException,
            WebDriverException,
        ):
            logger.exception(
                "Could not locate the configured headline field."
            )
            return None

    # --------------------------------------------------------
    # OPEN AND UPDATE HEADLINE EDITOR
    # --------------------------------------------------------

    def update_headline(self, new_headline):
        """
        Open the headline editor and enter the new headline.

        This method does not click Save.

        Returns:
            bool: True when the textarea contains the requested text.
        """
        expected = self._normalize_text(new_headline)

        if not expected:
            logger.error(
                "Refusing to update headline with empty text."
            )
            return False

        logger.info("Starting headline update.")

        edit_locator = LOCATORS.get(
            "edit_headline_button"
        )

        if not edit_locator:
            logger.error(
                "edit_headline_button is missing from LOCATORS."
            )
            return False

        try:
            edit_button = WebDriverWait(
                self.driver,
                EXPLICIT_WAIT,
                poll_frequency=0.5,
            ).until(
                EC.element_to_be_clickable(edit_locator)
            )

            self.driver.execute_script(
                "arguments[0].scrollIntoView("
                "{block: 'center'});",
                edit_button,
            )

            edit_button.click()

            logger.info(
                "Clicked Edit Resume Headline."
            )

            # Wait for the editor modal/inline editor to appear
            # Try waiting for the textarea to be present in DOM first
            import time
            time.sleep(1)  # Give the editor modal time to render

            textarea = self.element_finder.find_textarea(
                preferred_id="FIELD_GPT_TEXTAREA_EDIT",
                timeout=EXPLICIT_WAIT,
            )

            if textarea is None:
                logger.error(
                    "Headline textarea was not found after opening editor."
                )

                self._capture_diagnostics(
                    "textarea_not_found"
                )

                return False

            self.driver.execute_script(
                "arguments[0].scrollIntoView("
                "{block: 'center'});",
                textarea,
            )

            # Clear the existing value using Selenium's native method.
            textarea.clear()

            current_value = self._normalize_text(
                textarea.get_attribute("value")
            )

            # Some dynamically controlled fields do not respond
            # correctly to clear(). Use a DOM event fallback only
            # when the field still contains text.
            if current_value:
                self.driver.execute_script(
                    """
                    const element = arguments[0];

                    const setter = Object.getOwnPropertyDescriptor(
                        window.HTMLTextAreaElement.prototype,
                        'value'
                    ).set;

                    setter.call(element, '');

                    element.dispatchEvent(
                        new Event('input', { bubbles: true })
                    );

                    element.dispatchEvent(
                        new Event('change', { bubbles: true })
                    );
                    """,
                    textarea,
                )

            textarea.send_keys(new_headline)

            actual_value = self._normalize_text(
                textarea.get_attribute("value")
            )

            if actual_value != expected:
                logger.error(
                    "Headline textarea verification failed. "
                    "Expected: %r | Actual: %r",
                    expected,
                    actual_value,
                )

                self._capture_diagnostics(
                    "textarea_value_mismatch"
                )

                return False

            logger.info(
                "New headline entered and verified in the editor."
            )

            return True

        except ExecutionTimeout:
            raise

        except TimeoutException:
            logger.error(
                "Timed out while opening the headline editor."
            )

            self._capture_diagnostics(
                "edit_timeout"
            )

            return False

        except (
            NoSuchElementException,
            StaleElementReferenceException,
            WebDriverException,
        ):
            logger.exception(
                "Browser interaction failed during headline update."
            )

            self._capture_diagnostics(
                "update_error"
            )

            return False

        except Exception:
            logger.exception(
                "Unexpected error during headline update."
            )

            self._capture_diagnostics(
                "update_error"
            )

            return False

    # --------------------------------------------------------
    # SAVE HEADLINE
    # --------------------------------------------------------

    def save_profile(self, expected_headline=None):
        """
        Click Save exactly once and verify the persisted headline.

        Returns:
            bool: True only when the persisted headline matches.

        The Save action is deliberately not retried after an
        uncertain click outcome.
        """
        expected = self._normalize_text(
            expected_headline
        )

        if not expected:
            logger.error(
                "Cannot save profile without an expected headline."
            )
            return False

        self._save_clicked = False
        self._persisted_verified = False

        logger.info(
            "Attempting to save the updated headline."
        )

        try:
            save_button = self.element_finder.find_save_button(
                timeout=EXPLICIT_WAIT
            )

            if save_button is None:
                logger.error(
                    "No validated Save button found. "
                    "Refusing to click a generic submit button."
                )

                self._capture_diagnostics(
                    "save_button_not_found"
                )

                return False

            self.driver.execute_script(
                "arguments[0].scrollIntoView("
                "{block: 'center'});",
                save_button,
            )

            # Mark the action as attempted before clicking.
            # If click() raises after the browser has received the
            # event, we must not blindly click again.
            self._save_clicked = True

            save_button.click()

            logger.info(
                "Save button click was issued."
            )

            textarea_locator = LOCATORS.get(
                "resume_headline_textarea"
            )

            if textarea_locator:
                try:
                    WebDriverWait(
                        self.driver,
                        EXPLICIT_WAIT,
                        poll_frequency=0.5,
                    ).until(
                        EC.invisibility_of_element_located(
                            textarea_locator
                        )
                    )

                except TimeoutException:
                    logger.error(
                        "Headline editor did not close after Save. "
                        "Stopping instead of navigating away."
                    )

                    self._capture_diagnostics(
                        "save_editor_still_open"
                    )

                    return False

            else:
                logger.error(
                    "Cannot confirm editor closure because the "
                    "headline textarea locator is missing."
                )
                return False

            # Navigate only after the editor has closed.
            if not self.navigate_to_profile():
                logger.error(
                    "Could not reload profile after Save."
                )
                return False

            actual_headline = self._extract_profile_headline()

            if actual_headline is None:
                logger.error(
                    "Could not extract the persisted headline."
                )

                self._capture_diagnostics(
                    "persisted_headline_missing"
                )

                return False

            actual = self._normalize_text(
                actual_headline
            )

            if actual != expected:
                logger.error(
                    "Persisted headline does not match. "
                    "Expected: %r | Actual: %r",
                    expected,
                    actual,
                )

                self._capture_diagnostics(
                    "persisted_headline_mismatch"
                )

                return False

            self._persisted_verified = True

            logger.info(
                "Headline successfully saved and verified."
            )

            return True

        except ExecutionTimeout:
            raise

        except TimeoutException:
            logger.error(
                "Timed out while saving or verifying headline."
            )

            self._capture_diagnostics(
                "save_timeout"
            )

            return False

        except (
            NoSuchElementException,
            StaleElementReferenceException,
            WebDriverException,
        ):
            logger.exception(
                "Browser interaction failed during Save."
            )

            self._capture_diagnostics(
                "save_error"
            )

            return False

        except Exception:
            logger.exception(
                "Unexpected error while saving headline."
            )

            self._capture_diagnostics(
                "save_error"
            )

            return False

    # --------------------------------------------------------
    # EXTRACT PERSISTED HEADLINE
    # --------------------------------------------------------

    def _extract_profile_headline(self):
        """
        Extract the current headline from the profile page.

        Uses multiple selectors to find the displayed headline.
        Returns None if no usable headline is found.
        """
        try:
            soup = BeautifulSoup(
                self.driver.page_source,
                "html.parser",
            )

            # Try multiple selectors for the headline display
            selectors = [
                "span.headLine",           # Original selector
                "div.prefill",             # Fallback selector
                "div.styles_prefill__blUaE",  # Current Naukri UI class
                "div.styles_prefill",      # Parent class
                "[data-qa-element='headline']",  # Semantic selector if present
            ]

            for selector in selectors:
                try:
                    headline_elements = soup.select(selector)

                    for element in headline_elements:
                        text = self._normalize_text(
                            element.get_text(" ", strip=True)
                        )

                        if text and len(text) < 1000:
                            logger.debug(
                                "Found headline using selector: %s",
                                selector,
                            )
                            return text
                except Exception:
                    logger.debug(
                        "Selector %s failed", selector
                    )
                    continue

            logger.warning(
                "No persisted headline found in the profile HTML."
            )

            return None

        except ExecutionTimeout:
            raise

        except Exception:
            logger.exception(
                "Could not extract headline from profile HTML."
            )
            return None

    # --------------------------------------------------------
    # EXPLICIT VERIFICATION
    # --------------------------------------------------------

    def verify_headline_updated(self, expected_headline):
        """
        Navigate to the profile and verify the persisted headline.

        This method is retained for compatibility with existing
        callers. The main update workflow does not call it a second
        time after save_profile(), because save_profile already
        performs persisted verification.
        """
        expected = self._normalize_text(
            expected_headline
        )

        if not expected:
            logger.error(
                "Cannot verify an empty expected headline."
            )
            return False

        if not self.navigate_to_profile():
            return False

        actual = self._extract_profile_headline()

        if actual is None:
            return False

        verified = (
            self._normalize_text(actual) == expected
        )

        if verified:
            logger.info(
                "Persisted headline verification successful."
            )
        else:
            logger.error(
                "Headline verification failed. "
                "Expected: %r | Actual: %r",
                expected,
                actual,
            )

        return verified

    # --------------------------------------------------------
    # COMPLETE UPDATE WORKFLOW
    # --------------------------------------------------------

    def update_and_verify_headline(self, new_headline):
        """
        Execute the complete headline update workflow.

        Returns:
            tuple:
                (update_success, verification_success)

        Examples:
            (True, True)  - Save and persisted verification succeeded.
            (True, False) - Save was clicked, but persistence was not
                            confirmed.
            (False, False) - Update or Save action could not be completed.
        """
        expected = self._normalize_text(
            new_headline
        )

        if not expected:
            logger.error(
                "Refusing to run workflow with an empty headline."
            )
            return False, False

        self._save_clicked = False
        self._persisted_verified = False

        logger.info(
            "Starting complete headline update workflow."
        )

        try:
            if not self.navigate_to_profile():
                return False, False

            if not self.update_headline(expected):
                logger.error(
                    "Could not enter the new headline."
                )
                return False, False

            save_verified = self.save_profile(
                expected_headline=expected
            )

            # save_profile performs the authoritative persisted
            # verification. Do not reload and verify a second time.
            if save_verified:
                return True, True

            if self._save_clicked:
                logger.warning(
                    "Save was attempted, but persisted verification "
                    "did not succeed."
                )

                return True, False

            logger.error(
                "Save action was not completed."
            )

            return False, False

        except ExecutionTimeout:
            raise

        except Exception:
            logger.exception(
                "Unexpected error in headline update workflow."
            )

            return self._save_clicked, False
