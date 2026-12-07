
"""
Adaptive Element Finder for Naukri automation.

Finds headline textareas and Save buttons using conservative,
validated locator strategies.

Diagnostic files are stored under the configured LOGS_DIR.
"""

import json
import os
import tempfile

from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import (
    TimeoutException,
    StaleElementReferenceException,
    WebDriverException,
    NoSuchElementException,
)

from config import LOGS_DIR, LOCATORS, EXPLICIT_WAIT
from logger import get_logger


logger = get_logger(__name__)


class AdaptiveElementFinder:
    """Find and inspect page elements without relying on guessed selectors."""

    def __init__(self, driver):
        self.driver = driver

        self.discoveries = {
            "timestamp": datetime.now().astimezone().isoformat(),
            "elements_found": {},
            "elements_failed": {},
            "suggested_selectors": {},
        }

    # --------------------------------------------------------
    # GENERAL HELPERS
    # --------------------------------------------------------

    def get_page_soup(self):
        """Return BeautifulSoup representation of the current page."""
        return BeautifulSoup(
            self.driver.page_source,
            "html.parser",
        )

    @staticmethod
    def _is_usable(element):
        """Check whether an element is visible and enabled."""
        try:
            return (
                element.is_displayed()
                and element.is_enabled()
            )

        except (
            StaleElementReferenceException,
            WebDriverException,
        ):
            return False

    def _record_found(self, element_name, method, value=None):
        """Record a successful element discovery."""
        self.discoveries["elements_found"][element_name] = {
            "method": method,
            "value": value,
            "timestamp": datetime.now().astimezone().isoformat(),
        }

        self.discoveries["elements_failed"].pop(
            element_name,
            None,
        )

    def _record_failed(self, element_name, reason):
        """Record a failed element discovery."""
        self.discoveries["elements_failed"][element_name] = {
            "reason": str(reason),
            "timestamp": datetime.now().astimezone().isoformat(),
        }

    def _find_first_usable(self, locator):
        """Return the first visible and enabled element for a locator."""
        try:
            elements = self.driver.find_elements(*locator)

            for element in elements:
                if self._is_usable(element):
                    return element

        except WebDriverException:
            logger.debug(
                "Locator failed: %s",
                locator,
                exc_info=True,
            )

        return None

    # --------------------------------------------------------
    # TEXTAREA DISCOVERY
    # --------------------------------------------------------

    def find_textarea(
        self,
        preferred_id=None,
        preferred_class=None,
        timeout=15,
    ):
        """
        Find the Naukri Resume Headline textarea.

        Search priority:
        1. Preferred ID.
        2. Configured headline textarea locator.
        3. Preferred CSS class.
        4. Dynamic textarea candidates with headline keyword.

        Returns:
            WebElement or None.
        """
        logger.info(
            "[AdaptiveElementFinder] Searching for headline textarea."
        )

        try:
            timeout = max(0, float(timeout))
        except (TypeError, ValueError):
            timeout = float(EXPLICIT_WAIT)

        def locate(driver):
            # First, try direct ID lookup (most reliable)
            if preferred_id:
                try:
                    element = driver.find_element(
                        By.ID, preferred_id
                    )
                    if element and element.tag_name.lower() == "textarea":
                        self._record_found(
                            "textarea",
                            "preferred_id",
                            preferred_id,
                        )
                        logger.info(
                            "Found textarea with ID: %s", preferred_id
                        )
                        return element
                except (
                    NoSuchElementException,
                    StaleElementReferenceException,
                ):
                    pass

            # Try configured locator
            configured_locator = LOCATORS.get(
                "resume_headline_textarea"
            )
            if configured_locator:
                try:
                    elements = driver.find_elements(*configured_locator)
                    for element in elements:
                        if element.tag_name.lower() == "textarea":
                            self._record_found(
                                "textarea",
                                "configured_locator",
                                configured_locator,
                            )
                            logger.info(
                                "Found textarea with configured locator."
                            )
                            return element
                except (
                    NoSuchElementException,
                    StaleElementReferenceException,
                ):
                    pass

            # Try CSS class if provided
            if preferred_class:
                try:
                    locator = (
                        By.CSS_SELECTOR,
                        f"textarea.{preferred_class}",
                    )
                    elements = driver.find_elements(*locator)
                    for element in elements:
                        self._record_found(
                            "textarea",
                            "preferred_class",
                            preferred_class,
                        )
                        logger.info(
                            "Found textarea with class: %s", preferred_class
                        )
                        return element
                except (
                    NoSuchElementException,
                    StaleElementReferenceException,
                ):
                    pass

            # Dynamic fallback: find any textarea on the page
            try:
                textareas = driver.find_elements(
                    By.TAG_NAME, "textarea"
                )
                for element in textareas:
                    try:
                        # Check if it's enabled (not required to be displayed)
                        if not element.is_enabled():
                            continue

                        attributes = {
                            "id": element.get_attribute("id") or "",
                            "name": element.get_attribute("name") or "",
                            "class": element.get_attribute("class") or "",
                            "placeholder": (
                                element.get_attribute("placeholder") or ""
                            ),
                            "aria_label": (
                                element.get_attribute("aria-label") or ""
                            ),
                        }

                        searchable = " ".join(
                            attributes.values()
                        ).lower()

                        # Match on headline keyword or if it's the only textarea
                        if "headline" in searchable or "FIELD_GPT" in searchable or len(textareas) == 1:
                            self._record_found(
                                "textarea",
                                "dynamic_enabled_candidate",
                                attributes,
                            )
                            logger.info(
                                "Found headline textarea: %s",
                                attributes.get("id", "unknown"),
                            )
                            return element

                    except (
                        StaleElementReferenceException,
                        WebDriverException,
                    ):
                        continue

            except WebDriverException:
                logger.debug(
                    "Dynamic textarea discovery failed.",
                    exc_info=True,
                )

            return False

        try:
            if timeout > 0:
                result = WebDriverWait(
                    self.driver,
                    timeout,
                    poll_frequency=0.5,
                ).until(locate)
            else:
                result = locate()

            if result:
                return result

        except TimeoutException:
            pass

        except WebDriverException as exc:
            self._record_failed("textarea", exc)

            logger.exception(
                "Textarea discovery failed."
            )

            return None

        self._record_failed(
            "textarea",
            "No headline textarea found.",
        )

        logger.error(
            "Could not find a Resume Headline textarea."
        )

        return None

    # --------------------------------------------------------
    # SAVE BUTTON VALIDATION
    # --------------------------------------------------------

    @staticmethod
    def _is_save_button(element):
        """
        Validate a candidate Save button.

        Requires:
        - A button or submit input.
        - Visible and enabled state.
        - An explicit Save label, text, or recognized class.

        A generic submit button is not accepted.
        """
        try:
            tag = element.tag_name.lower()

            if tag == "input":
                input_type = (
                    element.get_attribute("type") or ""
                ).lower()

                if input_type != "submit":
                    return False

            elif tag != "button":
                return False

            if not element.is_displayed():
                return False

            if not element.is_enabled():
                return False

            aria_label = (
                element.get_attribute("aria-label") or ""
            ).strip().lower()

            text = (
                element.text or ""
            ).strip().lower()

            value = (
                element.get_attribute("value") or ""
            ).strip().lower()

            classes = (
                element.get_attribute("class") or ""
            ).lower().split()

            explicit_save_label = (
                aria_label == "save"
                or text == "save"
                or value == "save"
            )

            recognized_save_class = (
                tag == "button"
                and "btn-dark-ot" in classes
            )

            return (
                explicit_save_label
                or recognized_save_class
            )

        except (
            StaleElementReferenceException,
            WebDriverException,
        ):
            return False

    # --------------------------------------------------------
    # SAVE BUTTON DISCOVERY
    # --------------------------------------------------------

    def find_save_button(self, timeout=10):
        """
        Find a visible, enabled Save button.

        Locator strategies are retried on each polling cycle.

        Returns:
            WebElement or None.
        """
        logger.info(
            "[AdaptiveElementFinder] Searching for Save button."
        )

        try:
            timeout = max(0, float(timeout))
        except (TypeError, ValueError):
            timeout = float(EXPLICIT_WAIT)

        locators = [
            (
                "aria_label",
                (
                    By.XPATH,
                    "//button[translate(normalize-space(@aria-label), "
                    "'SAVE', 'save')='save']",
                ),
            ),
            (
                "save_text",
                (
                    By.XPATH,
                    "//button[translate(normalize-space(.), "
                    "'SAVE', 'save')='save']",
                ),
            ),
            (
                "save_submit",
                (
                    By.XPATH,
                    "//input[@type='submit' "
                    "and translate(normalize-space(@value), "
                    "'SAVE', 'save')='save']",
                ),
            ),
            (
                "recognized_save_class",
                (
                    By.CSS_SELECTOR,
                    "button.btn-dark-ot",
                ),
            ),
        ]

        configured_locator = LOCATORS.get("save_button")

        if configured_locator:
            locators.append(
                (
                    "configured_locator_validated",
                    configured_locator,
                )
            )

        # Remove duplicate locator definitions.
        unique_locators = []
        seen_locators = set()

        for method, locator in locators:
            locator_key = tuple(locator)

            if locator_key in seen_locators:
                continue

            seen_locators.add(locator_key)
            unique_locators.append((method, locator))

        def locate(driver):
            for method, locator in unique_locators:
                try:
                    elements = driver.find_elements(
                        *locator
                    )

                    for element in elements:
                        if not self._is_save_button(element):
                            continue

                        self._record_found(
                            "save_button",
                            method,
                            locator,
                        )

                        logger.info(
                            "Found validated Save button using %s.",
                            method,
                        )

                        return element

                except (
                    StaleElementReferenceException,
                    WebDriverException,
                ):
                    logger.debug(
                        "Save locator failed: %s",
                        locator,
                        exc_info=True,
                    )

            return False

        try:
            if timeout > 0:
                result = WebDriverWait(
                    self.driver,
                    timeout,
                    poll_frequency=0.5,
                ).until(locate)
            else:
                result = locate()

            if result:
                return result

        except TimeoutException:
            pass

        except WebDriverException as exc:
            self._record_failed("save_button", exc)

            logger.exception(
                "Save button discovery failed."
            )

            return None

        self._record_failed(
            "save_button",
            "No visible, enabled, validated Save button found.",
        )

        logger.error(
            "Could not find a validated Save button."
        )

        return None

    # --------------------------------------------------------
    # PAGE STRUCTURE ANALYSIS
    # --------------------------------------------------------

    def analyze_page_structure(self, output_file=None):
        """
        Analyze forms, textareas, buttons, and modal elements.

        Args:
            output_file: Optional custom output path.

        Returns:
            dict containing page structure information.
        """
        logger.info(
            "[AdaptiveElementFinder] Analyzing page structure."
        )

        soup = self.get_page_soup()

        analysis = {
            "timestamp": datetime.now().astimezone().isoformat(),
            "forms": [],
            "textareas": [],
            "buttons": [],
            "modals": [],
            "suggested_updates": {},
        }

        for index, form in enumerate(
            soup.find_all("form")
        ):
            analysis["forms"].append({
                "index": index,
                "id": form.get("id"),
                "name": form.get("name"),
                "class": form.get("class"),
            })

        for index, textarea in enumerate(
            soup.find_all("textarea")
        ):
            information = {
                "index": index,
                "id": textarea.get("id"),
                "name": textarea.get("name"),
                "class": textarea.get("class"),
                "placeholder": textarea.get("placeholder"),
                "aria_label": textarea.get("aria-label"),
            }

            analysis["textareas"].append(information)

            if information["id"]:
                analysis["suggested_updates"][
                    f"textarea_{index}"
                ] = {
                    "type": "id",
                    "value": information["id"],
                }

        for index, button in enumerate(
            soup.find_all(["button", "input"])[:20]
        ):
            analysis["buttons"].append({
                "index": index,
                "tag": button.name,
                "id": button.get("id"),
                "class": button.get("class"),
                "type": button.get("type"),
                "aria_label": button.get("aria-label"),
                "text": button.get_text(
                    " ",
                    strip=True,
                )[:100],
                "value": button.get("value"),
            })

        for index, modal in enumerate(
            soup.find_all(
                lambda tag: (
                    tag.name in ("div", "section")
                    and any(
                        "modal" in str(class_name).lower()
                        for class_name in (
                            tag.get("class") or []
                        )
                    )
                )
            )
        ):
            analysis["modals"].append({
                "index": index,
                "id": modal.get("id"),
                "class": modal.get("class"),
            })

        logger.info(
            "Page structure analysis:\n%s",
            json.dumps(analysis, indent=2),
        )

        if output_file:
            self._write_json(
                output_file,
                analysis,
            )

        return analysis

    # --------------------------------------------------------
    # DIAGNOSTIC PERSISTENCE
    # --------------------------------------------------------

    @staticmethod
    def _write_json(output_file, data):
        """
        Write JSON atomically.

        Creates the parent directory if necessary and uses a temporary
        file in the destination directory before replacing the target.
        """
        destination = Path(output_file).expanduser()

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(destination.parent),
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(
                    data,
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
                destination,
            )

            return True

        except (OSError, TypeError, ValueError):
            logger.exception(
                "Could not write diagnostic file: %s",
                destination,
            )

            if (
                temporary_path
                and temporary_path.exists()
            ):
                try:
                    temporary_path.unlink()
                except OSError:
                    logger.warning(
                        "Could not remove temporary diagnostic file: %s",
                        temporary_path,
                    )

            return False

    def save_discoveries(self, output_file=None):
        """
        Persist discovered selectors and failed searches.

        Default:
            logs/element_discoveries.json

        Returns:
            bool: Whether persistence succeeded.
        """
        destination = (
            Path(output_file).expanduser()
            if output_file
            else LOGS_DIR / "element_discoveries.json"
        )

        self.discoveries["last_saved"] = (
            datetime.now().astimezone().isoformat()
        )

        success = self._write_json(
            destination,
            self.discoveries,
        )

        if success:
            logger.info(
                "Element discoveries saved to %s",
                destination,
            )

        return success
