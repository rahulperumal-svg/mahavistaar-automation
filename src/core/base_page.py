"""
Base Page Class for Page Object Model with Playwright

This module provides the base page class that contains common functionality
for all page objects, including element interactions, waits, and utilities using Playwright.
"""

import time
import asyncio
from typing import List, Optional, Union, Any, Dict
from playwright.sync_api import Page, Locator, ElementHandle, Error, TimeoutError
from loguru import logger
from src.core.playwright_manager import PlaywrightManager
from src.core.config_manager import ConfigManager
from src.utils.screenshot_utils import ScreenshotUtils


class BasePage:
    """
    Base page class that provides common functionality for all page objects using Playwright.

    This class implements the Page Object Model pattern and provides
    reusable methods for element interactions, waits, and page operations.
    """

    def __init__(self, page: Page = None):
        """
        Initialize base page with Playwright Page instance.

        Args:
            page: Playwright Page instance (if None, gets current page)
        """
        self.page = page or PlaywrightManager.get_current_page()
        if not self.page:
            raise RuntimeError("No Playwright Page instance available")

        # Set default timeouts
        self.default_timeout = ConfigManager.get('playwright.default_timeout', 30000)
        self.short_timeout = ConfigManager.get('playwright.short_timeout', 5000)
        self.long_timeout = ConfigManager.get('playwright.long_timeout', 60000)

        # Configure page timeouts
        self.page.set_default_timeout(self.default_timeout)
        self.page.set_default_navigation_timeout(ConfigManager.get('playwright.navigation_timeout', 30000))

    # =============================================================================
    # Navigation Methods
    # =============================================================================

    def navigate_to(self, url: str):
        """
        Navigate to specified URL.

        Args:
            url: URL to navigate to
        """
        logger.info(f"Navigating to: {url}")
        self.driver.get(url)
        self.wait_for_page_load()

    def refresh_page(self):
        """Refresh current page."""
        logger.info("Refreshing page")
        self.driver.refresh()
        self.wait_for_page_load()

    def go_back(self):
        """Navigate back to previous page."""
        logger.info("Navigating back")
        self.driver.back()
        self.wait_for_page_load()

    def go_forward(self):
        """Navigate forward to next page."""
        logger.info("Navigating forward")
        self.driver.forward()
        self.wait_for_page_load()

    def get_current_url(self) -> str:
        """Get current page URL."""
        return self.driver.current_url

    def get_page_title(self) -> str:
        """Get current page title."""
        return self.driver.title

    # =============================================================================
    # Element Finding Methods
    # =============================================================================

    def find_element(self, locator: Tuple[str, str], timeout: int = None) -> WebElement:
        """
        Find single element with explicit wait.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Custom timeout (uses default if None)

        Returns:
            WebElement if found

        Raises:
            TimeoutException: If element not found within timeout
        """
        wait_time = timeout or ConfigManager.get_explicit_wait()
        wait = WebDriverWait(self.driver, wait_time)

        try:
            element = wait.until(EC.presence_of_element_located(locator))
            logger.debug(f"Element found: {locator}")
            return element
        except TimeoutException:
            logger.error(f"Element not found within {wait_time}s: {locator}")
            if ConfigManager.is_screenshot_on_failure_enabled():
                ScreenshotUtils.take_screenshot(self.driver, f"element_not_found_{int(time.time())}")
            raise

    def find_elements(self, locator: Tuple[str, str], timeout: int = None) -> List[WebElement]:
        """
        Find multiple elements with explicit wait.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Custom timeout (uses default if None)

        Returns:
            List of WebElements (empty list if none found)
        """
        wait_time = timeout or ConfigManager.get_explicit_wait()
        wait = WebDriverWait(self.driver, wait_time)

        try:
            elements = wait.until(EC.presence_of_all_elements_located(locator))
            logger.debug(f"Found {len(elements)} elements: {locator}")
            return elements
        except TimeoutException:
            logger.warning(f"No elements found within {wait_time}s: {locator}")
            return []

    def is_element_present(self, locator: Tuple[str, str], timeout: int = 5) -> bool:
        """
        Check if element is present on the page.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Timeout to wait for element

        Returns:
            True if element is present, False otherwise
        """
        try:
            WebDriverWait(self.driver, timeout).until(EC.presence_of_element_located(locator))
            return True
        except TimeoutException:
            return False

    def is_element_visible(self, locator: Tuple[str, str], timeout: int = 5) -> bool:
        """
        Check if element is visible on the page.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Timeout to wait for element

        Returns:
            True if element is visible, False otherwise
        """
        try:
            WebDriverWait(self.driver, timeout).until(EC.visibility_of_element_located(locator))
            return True
        except TimeoutException:
            return False

    def is_element_clickable(self, locator: Tuple[str, str], timeout: int = 5) -> bool:
        """
        Check if element is clickable.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Timeout to wait for element

        Returns:
            True if element is clickable, False otherwise
        """
        try:
            WebDriverWait(self.driver, timeout).until(EC.element_to_be_clickable(locator))
            return True
        except TimeoutException:
            return False

    # =============================================================================
    # Element Interaction Methods
    # =============================================================================

    def click_element(self, locator: Tuple[str, str], timeout: int = None):
        """
        Click element with retry logic.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Custom timeout (uses default if None)
        """
        retry_count = ConfigManager.get_retry_count()
        wait_time = timeout or ConfigManager.get_explicit_wait()

        for attempt in range(retry_count):
            try:
                element = WebDriverWait(self.driver, wait_time).until(
                    EC.element_to_be_clickable(locator)
                )
                element.click()
                logger.debug(f"Clicked element: {locator}")
                return
            except (ElementClickInterceptedException, StaleElementReferenceException) as e:
                if attempt < retry_count - 1:
                    logger.warning(f"Click attempt {attempt + 1} failed: {str(e)}. Retrying...")
                    time.sleep(0.5)
                else:
                    logger.error(f"Failed to click element after {retry_count} attempts: {locator}")
                    raise

    def click_with_javascript(self, locator: Tuple[str, str]):
        """
        Click element using JavaScript (alternative when normal click fails).

        Args:
            locator: Tuple of (By method, locator value)
        """
        element = self.find_element(locator)
        self.driver.execute_script("arguments[0].click();", element)
        logger.debug(f"Clicked element with JavaScript: {locator}")

    def double_click(self, locator: Tuple[str, str]):
        """
        Double click element.

        Args:
            locator: Tuple of (By method, locator value)
        """
        element = self.find_element(locator)
        self.actions.double_click(element).perform()
        logger.debug(f"Double clicked element: {locator}")

    def right_click(self, locator: Tuple[str, str]):
        """
        Right click element.

        Args:
            locator: Tuple of (By method, locator value)
        """
        element = self.find_element(locator)
        self.actions.context_click(element).perform()
        logger.debug(f"Right clicked element: {locator}")

    def hover_over_element(self, locator: Tuple[str, str]):
        """
        Hover over element.

        Args:
            locator: Tuple of (By method, locator value)
        """
        element = self.find_element(locator)
        self.actions.move_to_element(element).perform()
        logger.debug(f"Hovered over element: {locator}")

    def send_keys(self, locator: Tuple[str, str], text: str, clear_first: bool = True):
        """
        Send keys to element.

        Args:
            locator: Tuple of (By method, locator value)
            text: Text to send
            clear_first: Whether to clear field before typing
        """
        element = self.wait.until(EC.element_to_be_clickable(locator))

        if clear_first:
            element.clear()

        element.send_keys(text)
        logger.debug(f"Sent keys to element {locator}: {text}")

    def send_keys_slowly(self, locator: Tuple[str, str], text: str, delay: float = 0.1, clear_first: bool = True):
        """
        Send keys to element with delay between characters.

        Args:
            locator: Tuple of (By method, locator value)
            text: Text to send
            delay: Delay between characters in seconds
            clear_first: Whether to clear field before typing
        """
        element = self.wait.until(EC.element_to_be_clickable(locator))

        if clear_first:
            element.clear()

        for char in text:
            element.send_keys(char)
            time.sleep(delay)

        logger.debug(f"Sent keys slowly to element {locator}: {text}")

    def clear_field(self, locator: Tuple[str, str]):
        """
        Clear input field.

        Args:
            locator: Tuple of (By method, locator value)
        """
        element = self.find_element(locator)
        element.clear()
        logger.debug(f"Cleared field: {locator}")

    def get_text(self, locator: Tuple[str, str]) -> str:
        """
        Get text from element.

        Args:
            locator: Tuple of (By method, locator value)

        Returns:
            Element text content
        """
        element = self.find_element(locator)
        text = element.text
        logger.debug(f"Got text from element {locator}: {text}")
        return text

    def get_attribute(self, locator: Tuple[str, str], attribute: str) -> str:
        """
        Get attribute value from element.

        Args:
            locator: Tuple of (By method, locator value)
            attribute: Attribute name

        Returns:
            Attribute value
        """
        element = self.find_element(locator)
        value = element.get_attribute(attribute)
        logger.debug(f"Got attribute '{attribute}' from element {locator}: {value}")
        return value

    # =============================================================================
    # Dropdown/Select Methods
    # =============================================================================

    def select_by_text(self, locator: Tuple[str, str], text: str):
        """
        Select dropdown option by visible text.

        Args:
            locator: Tuple of (By method, locator value)
            text: Visible text of option to select
        """
        element = self.find_element(locator)
        select = Select(element)
        select.select_by_visible_text(text)
        logger.debug(f"Selected by text '{text}' in dropdown: {locator}")

    def select_by_value(self, locator: Tuple[str, str], value: str):
        """
        Select dropdown option by value attribute.

        Args:
            locator: Tuple of (By method, locator value)
            value: Value attribute of option to select
        """
        element = self.find_element(locator)
        select = Select(element)
        select.select_by_value(value)
        logger.debug(f"Selected by value '{value}' in dropdown: {locator}")

    def select_by_index(self, locator: Tuple[str, str], index: int):
        """
        Select dropdown option by index.

        Args:
            locator: Tuple of (By method, locator value)
            index: Index of option to select (0-based)
        """
        element = self.find_element(locator)
        select = Select(element)
        select.select_by_index(index)
        logger.debug(f"Selected by index {index} in dropdown: {locator}")

    def get_selected_option_text(self, locator: Tuple[str, str]) -> str:
        """
        Get text of currently selected option in dropdown.

        Args:
            locator: Tuple of (By method, locator value)

        Returns:
            Text of selected option
        """
        element = self.find_element(locator)
        select = Select(element)
        selected_option = select.first_selected_option
        return selected_option.text

    # =============================================================================
    # Wait Methods
    # =============================================================================

    def wait_for_element_visible(self, locator: Tuple[str, str], timeout: int = None) -> WebElement:
        """
        Wait for element to be visible.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Custom timeout (uses default if None)

        Returns:
            Visible WebElement
        """
        wait_time = timeout or ConfigManager.get_explicit_wait()
        return WebDriverWait(self.driver, wait_time).until(
            EC.visibility_of_element_located(locator)
        )

    def wait_for_element_clickable(self, locator: Tuple[str, str], timeout: int = None) -> WebElement:
        """
        Wait for element to be clickable.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Custom timeout (uses default if None)

        Returns:
            Clickable WebElement
        """
        wait_time = timeout or ConfigManager.get_explicit_wait()
        return WebDriverWait(self.driver, wait_time).until(
            EC.element_to_be_clickable(locator)
        )

    def wait_for_element_invisible(self, locator: Tuple[str, str], timeout: int = None):
        """
        Wait for element to become invisible.

        Args:
            locator: Tuple of (By method, locator value)
            timeout: Custom timeout (uses default if None)
        """
        wait_time = timeout or ConfigManager.get_explicit_wait()
        WebDriverWait(self.driver, wait_time).until(
            EC.invisibility_of_element_located(locator)
        )

    def wait_for_text_to_be_present(self, locator: Tuple[str, str], text: str, timeout: int = None):
        """
        Wait for specific text to be present in element.

        Args:
            locator: Tuple of (By method, locator value)
            text: Text to wait for
            timeout: Custom timeout (uses default if None)
        """
        wait_time = timeout or ConfigManager.get_explicit_wait()
        WebDriverWait(self.driver, wait_time).until(
            EC.text_to_be_present_in_element(locator, text)
        )

    def wait_for_page_load(self, timeout: int = 30):
        """
        Wait for page to load completely.

        Args:
            timeout: Maximum time to wait
        """
        WebDriverWait(self.driver, timeout).until(
            lambda driver: driver.execute_script("return document.readyState") == "complete"
        )

    def wait_for_ajax_complete(self, timeout: int = 30):
        """
        Wait for AJAX requests to complete (jQuery based).

        Args:
            timeout: Maximum time to wait
        """
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: driver.execute_script("return jQuery.active == 0")
            )
        except Exception:
            logger.warning("jQuery not found or AJAX check failed")

    # =============================================================================
    # JavaScript Execution Methods
    # =============================================================================

    def execute_script(self, script: str, *args) -> Any:
        """
        Execute JavaScript code.

        Args:
            script: JavaScript code to execute
            *args: Arguments to pass to the script

        Returns:
            Result of script execution
        """
        return self.driver.execute_script(script, *args)

    def scroll_to_element(self, locator: Tuple[str, str]):
        """
        Scroll to element.

        Args:
            locator: Tuple of (By method, locator value)
        """
        element = self.find_element(locator)
        self.driver.execute_script("arguments[0].scrollIntoView(true);", element)
        logger.debug(f"Scrolled to element: {locator}")

    def scroll_to_top(self):
        """Scroll to top of page."""
        self.driver.execute_script("window.scrollTo(0, 0);")
        logger.debug("Scrolled to top of page")

    def scroll_to_bottom(self):
        """Scroll to bottom of page."""
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        logger.debug("Scrolled to bottom of page")

    # =============================================================================
    # Window/Frame Methods
    # =============================================================================

    def switch_to_frame(self, frame_locator: Union[int, str, Tuple[str, str]]):
        """
        Switch to frame.

        Args:
            frame_locator: Frame index, name, or WebElement locator
        """
        if isinstance(frame_locator, tuple):
            frame_element = self.find_element(frame_locator)
            self.driver.switch_to.frame(frame_element)
        else:
            self.driver.switch_to.frame(frame_locator)
        logger.debug(f"Switched to frame: {frame_locator}")

    def switch_to_default_content(self):
        """Switch back to default content (main page)."""
        self.driver.switch_to.default_content()
        logger.debug("Switched to default content")

    def switch_to_parent_frame(self):
        """Switch to parent frame."""
        self.driver.switch_to.parent_frame()
        logger.debug("Switched to parent frame")

    def get_window_handles(self) -> List[str]:
        """Get all window handles."""
        return self.driver.window_handles

    def switch_to_window(self, window_handle: str):
        """
        Switch to specific window.

        Args:
            window_handle: Window handle to switch to
        """
        self.driver.switch_to.window(window_handle)
        logger.debug(f"Switched to window: {window_handle}")

    def switch_to_new_window(self):
        """Switch to the newest window."""
        all_windows = self.get_window_handles()
        self.driver.switch_to.window(all_windows[-1])
        logger.debug("Switched to new window")

    def close_current_window(self):
        """Close current window."""
        self.driver.close()
        logger.debug("Closed current window")

    # =============================================================================
    # Alert Methods
    # =============================================================================

    def accept_alert(self):
        """Accept JavaScript alert."""
        alert = WebDriverWait(self.driver, 10).until(EC.alert_is_present())
        alert.accept()
        logger.debug("Accepted alert")

    def dismiss_alert(self):
        """Dismiss JavaScript alert."""
        alert = WebDriverWait(self.driver, 10).until(EC.alert_is_present())
        alert.dismiss()
        logger.debug("Dismissed alert")

    def get_alert_text(self) -> str:
        """
        Get text from JavaScript alert.

        Returns:
            Alert text
        """
        alert = WebDriverWait(self.driver, 10).until(EC.alert_is_present())
        text = alert.text
        logger.debug(f"Got alert text: {text}")
        return text

    # =============================================================================
    # Utility Methods
    # =============================================================================

    def take_screenshot(self, name: str = None) -> str:
        """
        Take screenshot of current page.

        Args:
            name: Custom name for screenshot

        Returns:
            Path to saved screenshot
        """
        if not name:
            name = f"screenshot_{int(time.time())}"
        return ScreenshotUtils.take_screenshot(self.driver, name)

    def get_page_source(self) -> str:
        """Get page source HTML."""
        return self.driver.page_source

    def refresh_until_element_appears(self, locator: Tuple[str, str], max_attempts: int = 5, wait_between: int = 2):
        """
        Refresh page until element appears.

        Args:
            locator: Tuple of (By method, locator value)
            max_attempts: Maximum number of refresh attempts
            wait_between: Wait time between attempts
        """
        for attempt in range(max_attempts):
            if self.is_element_present(locator, timeout=2):
                logger.debug(f"Element found after {attempt + 1} attempts: {locator}")
                return

            if attempt < max_attempts - 1:
                logger.info(f"Element not found, refreshing page (attempt {attempt + 1}/{max_attempts})")
                self.refresh_page()
                time.sleep(wait_between)

        raise TimeoutException(f"Element not found after {max_attempts} refresh attempts: {locator}")

    def wait_and_retry(self, action, max_attempts: int = 3, wait_between: float = 1.0):
        """
        Execute action with retry logic.

        Args:
            action: Function to execute
            max_attempts: Maximum number of attempts
            wait_between: Wait time between attempts

        Returns:
            Result of successful action execution
        """
        last_exception = None

        for attempt in range(max_attempts):
            try:
                return action()
            except Exception as e:
                last_exception = e
                if attempt < max_attempts - 1:
                    logger.warning(f"Action failed (attempt {attempt + 1}/{max_attempts}): {str(e)}")
                    time.sleep(wait_between)
                else:
                    logger.error(f"Action failed after {max_attempts} attempts")

        raise last_exception