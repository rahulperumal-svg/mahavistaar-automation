"""
Playwright Base Page Class for Page Object Model

This module provides the base page class with comprehensive Playwright functionality
for all page objects, including element interactions, waits, and utilities.
"""

import time
import re
from typing import List, Optional, Union, Any, Dict, Pattern
from playwright.sync_api import Page, Locator, ElementHandle, Error, TimeoutError as PlaywrightTimeoutError
from loguru import logger
from src.core.playwright_manager import PlaywrightManager
from src.core.config_manager import ConfigManager
from src.utils.screenshot_utils import ScreenshotUtils


_CHAT_TOKEN_QUERY = re.compile(r"""([?&]token=)[^&#\s"'<>]+""", re.IGNORECASE)


class PlaywrightBasePage:
    """
    Base page class that provides comprehensive Playwright functionality for page objects.

    This class implements the Page Object Model pattern with Playwright-specific
    methods for element interactions, waits, and page operations.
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

    def navigate_to(self, url: str, wait_until: str = 'load', timeout: int = None):
        """
        Navigate to specified URL.

        Args:
            url: URL to navigate to
            wait_until: When to consider navigation successful ('load', 'domcontentloaded', 'networkidle')
            timeout: Custom timeout in milliseconds
        """
        timeout = timeout or self.default_timeout
        display_url = _CHAT_TOKEN_QUERY.sub(r"\1[redacted]", url)
        logger.info(f"Navigating to: {display_url}")

        try:
            self.page.goto(url, wait_until=wait_until, timeout=timeout)
            logger.info(f"Successfully navigated to: {display_url}")
        except Exception as e:
            message = _CHAT_TOKEN_QUERY.sub(r"\1[redacted]", str(e))
            logger.error(f"Failed to navigate to {display_url}: {message}")
            self.take_screenshot(f"navigation_failed_{int(time.time())}")
            if isinstance(e, Error) and message != str(e):
                raise type(e)(message) from None
            raise

    def reload_page(self, wait_until: str = 'load', timeout: int = None):
        """Reload current page."""
        timeout = timeout or self.default_timeout
        logger.info("Reloading page")

        try:
            self.page.reload(wait_until=wait_until, timeout=timeout)
            logger.info("Page reloaded successfully")
        except Exception as e:
            logger.error(f"Failed to reload page: {str(e)}")
            raise

    def go_back(self, wait_until: str = 'load', timeout: int = None):
        """Navigate back to previous page."""
        timeout = timeout or self.default_timeout
        logger.info("Navigating back")

        try:
            self.page.go_back(wait_until=wait_until, timeout=timeout)
            logger.info("Successfully navigated back")
        except Exception as e:
            logger.error(f"Failed to go back: {str(e)}")
            raise

    def go_forward(self, wait_until: str = 'load', timeout: int = None):
        """Navigate forward to next page."""
        timeout = timeout or self.default_timeout
        logger.info("Navigating forward")

        try:
            self.page.go_forward(wait_until=wait_until, timeout=timeout)
            logger.info("Successfully navigated forward")
        except Exception as e:
            logger.error(f"Failed to go forward: {str(e)}")
            raise

    def get_current_url(self) -> str:
        """Get current page URL."""
        return self.page.url

    def get_page_title(self) -> str:
        """Get current page title."""
        return self.page.title()

    # =============================================================================
    # Element Location Methods
    # =============================================================================

    def get_locator(self, selector: str) -> Locator:
        """
        Get Playwright locator for element.

        Args:
            selector: CSS selector, XPath, or text selector

        Returns:
            Playwright Locator
        """
        return self.page.locator(selector)

    def get_element(self, selector: str, timeout: int = None) -> ElementHandle:
        """
        Get single element handle.

        Args:
            selector: Element selector
            timeout: Custom timeout

        Returns:
            ElementHandle if found

        Raises:
            TimeoutError: If element not found within timeout
        """
        timeout = timeout or self.default_timeout
        try:
            return self.page.wait_for_selector(selector, timeout=timeout)
        except PlaywrightTimeoutError:
            logger.error(f"Element not found: {selector}")
            self.take_screenshot(f"element_not_found_{int(time.time())}")
            raise

    def get_elements(self, selector: str, timeout: int = None) -> List[ElementHandle]:
        """
        Get all matching elements.

        Args:
            selector: Element selector
            timeout: Custom timeout

        Returns:
            List of ElementHandles
        """
        timeout = timeout or self.default_timeout
        try:
            # Wait for at least one element
            self.page.wait_for_selector(selector, timeout=timeout)
            return self.page.query_selector_all(selector)
        except PlaywrightTimeoutError:
            logger.warning(f"No elements found: {selector}")
            return []

    def is_element_visible(self, selector: str, timeout: int = None) -> bool:
        """
        Check if element is visible.

        Args:
            selector: Element selector
            timeout: Custom timeout

        Returns:
            True if element is visible
        """
        timeout = timeout or self.short_timeout
        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='visible', timeout=timeout)
            return True
        except PlaywrightTimeoutError:
            return False

    def is_element_hidden(self, selector: str, timeout: int = None) -> bool:
        """
        Check if element is hidden.

        Args:
            selector: Element selector
            timeout: Custom timeout

        Returns:
            True if element is hidden
        """
        timeout = timeout or self.short_timeout
        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='hidden', timeout=timeout)
            return True
        except PlaywrightTimeoutError:
            return False

    def is_element_enabled(self, selector: str) -> bool:
        """Check if element is enabled."""
        locator = self.get_locator(selector)
        return locator.is_enabled()

    def is_element_checked(self, selector: str) -> bool:
        """Check if checkbox/radio element is checked."""
        locator = self.get_locator(selector)
        return locator.is_checked()

    # =============================================================================
    # Element Interaction Methods
    # =============================================================================

    def click(self, selector: str, timeout: int = None, force: bool = False,
             button: str = 'left', click_count: int = 1, delay: float = None):
        """
        Click element with comprehensive options.

        Args:
            selector: Element selector
            timeout: Custom timeout
            force: Whether to force click
            button: Mouse button ('left', 'right', 'middle')
            click_count: Number of clicks (1=single, 2=double)
            delay: Delay between clicks in ms
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)

            # Wait for element to be clickable
            locator.wait_for(state='attached', timeout=timeout)

            # Click options
            click_options = {
                'force': force,
                'button': button,
                'click_count': click_count
            }

            if delay:
                click_options['delay'] = delay

            locator.click(**click_options)
            logger.debug(f"Clicked element: {selector}")

        except Exception as e:
            logger.error(f"Failed to click element {selector}: {str(e)}")
            self.take_screenshot(f"click_failed_{int(time.time())}")
            raise

    def double_click(self, selector: str, timeout: int = None):
        """Double click element."""
        self.click(selector, timeout=timeout, click_count=2)

    def right_click(self, selector: str, timeout: int = None):
        """Right click element."""
        self.click(selector, timeout=timeout, button='right')

    def hover(self, selector: str, timeout: int = None, force: bool = False):
        """
        Hover over element.

        Args:
            selector: Element selector
            timeout: Custom timeout
            force: Whether to force hover
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            locator.hover(force=force)
            logger.debug(f"Hovered over element: {selector}")
        except Exception as e:
            logger.error(f"Failed to hover over element {selector}: {str(e)}")
            raise

    def fill(self, selector: str, text: str, timeout: int = None, force: bool = False):
        """
        Fill input field with text (clears first).

        Args:
            selector: Element selector
            text: Text to fill
            timeout: Custom timeout
            force: Whether to force fill
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            locator.fill(text, force=force)
            logger.debug(f"Filled element {selector} with text: {text}")
        except Exception as e:
            logger.error(f"Failed to fill element {selector}: {str(e)}")
            self.take_screenshot(f"fill_failed_{int(time.time())}")
            raise

    def type_text(self, selector: str, text: str, delay: float = None, timeout: int = None):
        """
        Type text character by character.

        Args:
            selector: Element selector
            text: Text to type
            delay: Delay between characters in ms
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)

            type_options = {}
            if delay:
                type_options['delay'] = delay

            locator.type(text, **type_options)
            logger.debug(f"Typed text in element {selector}: {text}")
        except Exception as e:
            logger.error(f"Failed to type in element {selector}: {str(e)}")
            raise

    def press_key(self, selector: str, key: str, timeout: int = None):
        """
        Press key on element.

        Args:
            selector: Element selector
            key: Key to press (e.g., 'Enter', 'Tab', 'Escape')
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            locator.press(key)
            logger.debug(f"Pressed key '{key}' on element: {selector}")
        except Exception as e:
            logger.error(f"Failed to press key on element {selector}: {str(e)}")
            raise

    def clear_field(self, selector: str, timeout: int = None):
        """Clear input field."""
        self.fill(selector, "", timeout=timeout)

    def get_text(self, selector: str, timeout: int = None) -> str:
        """
        Get text content from element.

        Args:
            selector: Element selector
            timeout: Custom timeout

        Returns:
            Element text content
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            text = locator.text_content() or ""
            logger.debug(f"Got text from element {selector}: {text}")
            return text.strip()
        except Exception as e:
            logger.error(f"Failed to get text from element {selector}: {str(e)}")
            raise

    def get_inner_text(self, selector: str, timeout: int = None) -> str:
        """Get inner text from element (rendered text)."""
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            text = locator.inner_text()
            logger.debug(f"Got inner text from element {selector}: {text}")
            return text.strip()
        except Exception as e:
            logger.error(f"Failed to get inner text from element {selector}: {str(e)}")
            raise

    def get_attribute(self, selector: str, attribute: str, timeout: int = None) -> str:
        """
        Get attribute value from element.

        Args:
            selector: Element selector
            attribute: Attribute name
            timeout: Custom timeout

        Returns:
            Attribute value
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            value = locator.get_attribute(attribute) or ""
            logger.debug(f"Got attribute '{attribute}' from element {selector}: {value}")
            return value
        except Exception as e:
            logger.error(f"Failed to get attribute from element {selector}: {str(e)}")
            raise

    def get_property(self, selector: str, property_name: str, timeout: int = None) -> Any:
        """Get JavaScript property from element."""
        timeout = timeout or self.default_timeout

        try:
            element = self.get_element(selector, timeout=timeout)
            value = element.get_property(property_name)
            logger.debug(f"Got property '{property_name}' from element {selector}: {value}")
            return value
        except Exception as e:
            logger.error(f"Failed to get property from element {selector}: {str(e)}")
            raise

    # =============================================================================
    # Selection and Dropdown Methods
    # =============================================================================

    def select_option(self, selector: str, value: Union[str, List[str]] = None,
                     label: Union[str, List[str]] = None, index: Union[int, List[int]] = None,
                     timeout: int = None):
        """
        Select option from dropdown.

        Args:
            selector: Select element selector
            value: Option value(s) to select
            label: Option label(s) to select
            index: Option index(es) to select
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)

            if value is not None:
                locator.select_option(value=value)
                logger.debug(f"Selected option by value in {selector}: {value}")
            elif label is not None:
                locator.select_option(label=label)
                logger.debug(f"Selected option by label in {selector}: {label}")
            elif index is not None:
                locator.select_option(index=index)
                logger.debug(f"Selected option by index in {selector}: {index}")
            else:
                raise ValueError("Must specify value, label, or index for option selection")

        except Exception as e:
            logger.error(f"Failed to select option in {selector}: {str(e)}")
            raise

    def get_selected_options(self, selector: str, timeout: int = None) -> List[str]:
        """Get currently selected option values."""
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)

            # Get all selected options
            selected_options = self.page.evaluate(f'''
                () => {{
                    const select = document.querySelector("{selector}");
                    return Array.from(select.selectedOptions).map(option => option.value);
                }}
            ''')

            return selected_options
        except Exception as e:
            logger.error(f"Failed to get selected options from {selector}: {str(e)}")
            return []

    # =============================================================================
    # File Operations
    # =============================================================================

    def upload_file(self, selector: str, file_paths: Union[str, List[str]], timeout: int = None):
        """
        Upload file(s) to file input.

        Args:
            selector: File input selector
            file_paths: Path(s) to file(s) to upload
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)

            if isinstance(file_paths, str):
                file_paths = [file_paths]

            locator.set_input_files(file_paths)
            logger.debug(f"Uploaded files to {selector}: {file_paths}")

        except Exception as e:
            logger.error(f"Failed to upload files to {selector}: {str(e)}")
            raise

    def download_file(self, trigger_selector: str, timeout: int = None) -> str:
        """
        Handle file download triggered by clicking element.

        Args:
            trigger_selector: Selector for element that triggers download
            timeout: Custom timeout

        Returns:
            Path to downloaded file
        """
        timeout = timeout or self.long_timeout

        try:
            # Start waiting for download before triggering it
            with self.page.expect_download(timeout=timeout) as download_info:
                self.click(trigger_selector)

            download = download_info.value

            # Save to downloads directory
            download_path = f"downloads/{download.suggested_filename}"
            download.save_as(download_path)

            logger.info(f"File downloaded to: {download_path}")
            return download_path

        except Exception as e:
            logger.error(f"Failed to download file: {str(e)}")
            raise

    # =============================================================================
    # Wait Methods
    # =============================================================================

    def wait_for_element(self, selector: str, state: str = 'visible', timeout: int = None):
        """
        Wait for element to reach specified state.

        Args:
            selector: Element selector
            state: Element state ('attached', 'detached', 'visible', 'hidden')
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state=state, timeout=timeout)
            logger.debug(f"Element {selector} reached state: {state}")
        except PlaywrightTimeoutError:
            logger.error(f"Element {selector} did not reach state '{state}' within {timeout}ms")
            self.take_screenshot(f"wait_failed_{int(time.time())}")
            raise

    def wait_for_text(self, selector: str, text: Union[str, Pattern], timeout: int = None):
        """
        Wait for element to contain specific text.

        Args:
            selector: Element selector
            text: Text to wait for (string or regex pattern)
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)

            if isinstance(text, str):
                # Wait for exact text
                self.page.wait_for_function(
                    f'document.querySelector("{selector}").textContent.includes("{text}")',
                    timeout=timeout
                )
            else:
                # Wait for regex pattern
                self.page.wait_for_function(
                    f'/{text.pattern}/.test(document.querySelector("{selector}").textContent)',
                    timeout=timeout
                )

            logger.debug(f"Element {selector} contains expected text: {text}")
        except Exception as e:
            logger.error(f"Element {selector} did not contain text '{text}': {str(e)}")
            raise

    def wait_for_url(self, url_pattern: Union[str, Pattern], timeout: int = None):
        """
        Wait for URL to match pattern.

        Args:
            url_pattern: URL pattern to wait for
            timeout: Custom timeout
        """
        timeout = timeout or self.default_timeout

        try:
            if isinstance(url_pattern, str):
                self.page.wait_for_url(url_pattern, timeout=timeout)
            else:
                self.page.wait_for_url(url_pattern, timeout=timeout)
            logger.debug(f"URL matched pattern: {url_pattern}")
        except Exception as e:
            logger.error(f"URL did not match pattern '{url_pattern}': {str(e)}")
            raise

    def wait_for_load_state(self, state: str = 'load', timeout: int = None):
        """
        Wait for page load state.

        Args:
            state: Load state ('load', 'domcontentloaded', 'networkidle')
            timeout: Custom timeout
        """
        timeout = timeout or self.long_timeout

        try:
            self.page.wait_for_load_state(state, timeout=timeout)
            logger.debug(f"Page reached load state: {state}")
        except Exception as e:
            logger.error(f"Page did not reach load state '{state}': {str(e)}")
            raise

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
        try:
            result = self.page.evaluate(script, args)
            logger.debug(f"Executed JavaScript: {script[:100]}...")
            return result
        except Exception as e:
            logger.error(f"Failed to execute JavaScript: {str(e)}")
            raise

    def scroll_to_element(self, selector: str, timeout: int = None):
        """Scroll element into view."""
        timeout = timeout or self.default_timeout

        try:
            locator = self.get_locator(selector)
            locator.wait_for(state='attached', timeout=timeout)
            locator.scroll_into_view_if_needed()
            logger.debug(f"Scrolled to element: {selector}")
        except Exception as e:
            logger.error(f"Failed to scroll to element {selector}: {str(e)}")
            raise

    def scroll_page(self, direction: str = 'down', pixels: int = None, page_count: int = 1):
        """
        Scroll page in specified direction.

        Args:
            direction: Scroll direction ('up', 'down', 'left', 'right', 'top', 'bottom')
            pixels: Number of pixels to scroll
            page_count: Number of pages to scroll
        """
        try:
            if direction == 'top':
                self.page.evaluate('window.scrollTo(0, 0)')
            elif direction == 'bottom':
                self.page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
            elif pixels:
                if direction == 'down':
                    self.page.evaluate(f'window.scrollBy(0, {pixels})')
                elif direction == 'up':
                    self.page.evaluate(f'window.scrollBy(0, -{pixels})')
                elif direction == 'right':
                    self.page.evaluate(f'window.scrollBy({pixels}, 0)')
                elif direction == 'left':
                    self.page.evaluate(f'window.scrollBy(-{pixels}, 0)')
            else:
                # Scroll by page
                viewport_height = self.page.viewport_size['height']
                scroll_amount = viewport_height * page_count

                if direction == 'down':
                    self.page.evaluate(f'window.scrollBy(0, {scroll_amount})')
                elif direction == 'up':
                    self.page.evaluate(f'window.scrollBy(0, -{scroll_amount})')

            logger.debug(f"Scrolled page {direction}")
        except Exception as e:
            logger.error(f"Failed to scroll page: {str(e)}")
            raise

    # =============================================================================
    # Frame and Context Methods
    # =============================================================================

    def switch_to_frame(self, selector: str, timeout: int = None):
        """Switch to frame by selector."""
        timeout = timeout or self.default_timeout

        try:
            frame_element = self.get_element(selector, timeout=timeout)
            frame = frame_element.content_frame()

            if frame:
                # Update page reference to frame
                self.page = frame
                logger.debug(f"Switched to frame: {selector}")
            else:
                raise RuntimeError(f"Element {selector} is not a frame")

        except Exception as e:
            logger.error(f"Failed to switch to frame {selector}: {str(e)}")
            raise

    def switch_to_main_frame(self):
        """Switch back to main frame."""
        try:
            # Get main frame from current page's context
            main_frame = PlaywrightManager.get_current_page()
            if main_frame:
                self.page = main_frame
                logger.debug("Switched to main frame")
            else:
                raise RuntimeError("No main frame available")
        except Exception as e:
            logger.error(f"Failed to switch to main frame: {str(e)}")
            raise

    def handle_dialog(self, accept: bool = True, prompt_text: str = None):
        """
        Handle JavaScript dialogs (alert, confirm, prompt).

        Args:
            accept: Whether to accept or dismiss the dialog
            prompt_text: Text to enter for prompt dialogs
        """
        def dialog_handler(dialog):
            logger.info(f"Dialog appeared: {dialog.message}")

            if prompt_text and dialog.type == 'prompt':
                dialog.accept(prompt_text)
            elif accept:
                dialog.accept()
            else:
                dialog.dismiss()

        self.page.on('dialog', dialog_handler)

    # =============================================================================
    # Utility Methods
    # =============================================================================

    def take_screenshot(self, name: str = None, full_page: bool = False) -> str:
        """
        Take screenshot of current page.

        Args:
            name: Custom name for screenshot
            full_page: Whether to capture full page

        Returns:
            Path to saved screenshot
        """
        if not name:
            name = f"screenshot_{int(time.time())}"

        return ScreenshotUtils.take_playwright_screenshot(self.page, name, full_page)

    def get_page_source(self) -> str:
        """Get page HTML source."""
        return self.page.content()

    def get_viewport_size(self) -> Dict[str, int]:
        """Get current viewport size."""
        return self.page.viewport_size

    def set_viewport_size(self, width: int, height: int):
        """Set viewport size."""
        self.page.set_viewport_size(width, height)
        logger.debug(f"Set viewport size to {width}x{height}")

    def evaluate_on_selector(self, selector: str, expression: str, timeout: int = None) -> Any:
        """
        Evaluate JavaScript expression on element.

        Args:
            selector: Element selector
            expression: JavaScript expression to evaluate
            timeout: Custom timeout

        Returns:
            Result of evaluation
        """
        timeout = timeout or self.default_timeout

        try:
            element = self.get_element(selector, timeout=timeout)
            result = element.evaluate(expression)
            logger.debug(f"Evaluated expression on {selector}: {expression}")
            return result
        except Exception as e:
            logger.error(f"Failed to evaluate expression on {selector}: {str(e)}")
            raise

    def get_element_count(self, selector: str) -> int:
        """Get count of matching elements."""
        try:
            elements = self.page.query_selector_all(selector)
            count = len(elements)
            logger.debug(f"Found {count} elements matching: {selector}")
            return count
        except Exception as e:
            logger.error(f"Failed to count elements {selector}: {str(e)}")
            return 0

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
