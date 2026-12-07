"""
Playwright Base Test Class for Test Automation Framework

This module provides the base test class that handles Playwright lifecycle,
test setup/teardown, and common test utilities for pytest-based tests.
"""

import pytest
import os
import asyncio
from typing import Optional, Dict, Any
from playwright.sync_api import Page, BrowserContext, Browser
from playwright.async_api import Page as AsyncPage, BrowserContext as AsyncBrowserContext
from loguru import logger
from src.core.playwright_manager import PlaywrightManager, AsyncPlaywrightManager
from src.core.config_manager import ConfigManager
from src.utils.screenshot_utils import ScreenshotUtils


class PlaywrightBaseTest:
    """
    Base test class that provides common Playwright test setup and teardown functionality.

    All test classes should inherit from this class to get Playwright management,
    configuration handling, and common test utilities.
    """

    browser: Optional[Browser] = None
    context: Optional[BrowserContext] = None
    page: Optional[Page] = None
    
    # Class-level browser and context to keep them open between tests
    _class_browser: Optional[Browser] = None
    _class_context: Optional[BrowserContext] = None

    @classmethod
    def setup_class(cls):
        """
        Class-level setup - runs once before all tests in the class.
        Initialize browser and context here to keep them open between tests.
        """
        logger.info(f"=== Starting Playwright Test Class: {cls.__name__} ===")
        logger.info(f"Environment: {ConfigManager.get('environment.default', 'test')}")
        logger.info(f"Browser: {ConfigManager.get_browser()}")
        logger.info(f"Headless: {ConfigManager.is_headless()}")
        logger.info(f"Parallel Execution: {ConfigManager.is_parallel_execution_enabled()}")

        # Install browsers if needed (only once)
        try:
            PlaywrightManager.install_browsers()
            logger.info("Playwright browsers installation completed")
        except Exception as e:
            logger.warning(f"Browser installation warning: {str(e)}")
        
        # Initialize browser and context at class level to keep them open between tests
        try:
            browser_name = ConfigManager.get_browser()
            cls._class_browser = PlaywrightManager.get_browser(
                browser_name=browser_name,
                headless=ConfigManager.is_headless(),
                launch_options={}
            )
            
            # Load session storage state if available
            storage_state = cls._load_class_session_storage_state()
            # Get default context options
            context_options = {
                'ignore_https_errors': ConfigManager.get('browser.ignore_https_errors', True),
                'accept_downloads': ConfigManager.get('browser.accept_downloads', True),
            }
            if storage_state:
                context_options['storage_state'] = storage_state
                logger.info("Loaded authentication session state in class setup")
            
            cls._class_context = PlaywrightManager.get_context(
                browser=cls._class_browser,
                context_options=context_options
            )
            logger.info("Browser and context initialized at class level - will stay open between tests")
        except Exception as e:
            logger.warning(f"Could not initialize browser/context at class level: {str(e)}")
    
    @classmethod
    def _load_class_session_storage_state(cls) -> Optional[Dict[str, Any]]:
        """Load session storage state for class-level context."""
        try:
            from src.utils.session_manager import SessionManager
            return SessionManager.load_session()
        except Exception:
            return None

    @classmethod
    def teardown_class(cls):
        """
        Class-level teardown - runs once after all tests in the class.
        Clean up browser and context here.
        """
        logger.info(f"=== Finished Playwright Test Class: {cls.__name__} ===")
        
        # Close class-level context and browser
        if cls._class_context:
            try:
                PlaywrightManager.close_context(cls._class_context)
                cls._class_context = None
                logger.info("Class-level context closed")
            except Exception as e:
                logger.error(f"Error closing class-level context: {str(e)}")
        
        if cls._class_browser:
            try:
                PlaywrightManager.close_browser(cls._class_browser)
                cls._class_browser = None
                logger.info("Class-level browser closed")
            except Exception as e:
                logger.error(f"Error closing class-level browser: {str(e)}")

    def setup_method(self, method):
        """
        Method-level setup - runs before each test method.

        Args:
            method: The test method that will be executed
        """
        test_name = method.__name__
        class_name = self.__class__.__name__

        logger.info(f"Starting test: {class_name}.{test_name}")

        # Initialize screenshot collection for this test
        self._collected_screenshots = []
        self._test_name = test_name
        self._class_name = class_name

        # Use class-level browser and context if available, otherwise create new ones
        if self.__class__._class_browser and self.__class__._class_context:
            # Use existing browser and context from class setup
            self.browser = self.__class__._class_browser
            self.context = self.__class__._class_context
            logger.info(f"Using existing browser and context for test: {test_name}")
        else:
            # Fallback: Initialize new browser and context if class-level not available
            browser_name = self._get_browser_from_markers(method)
            environment = self._get_environment_from_markers(method)
            context_options = self._get_context_options_from_markers(method)
            
            try:
                self.browser = self._initialize_browser(browser_name, test_name)
                self.context = self._initialize_context(context_options, test_name)
                logger.info(f"Initialized new browser and context for test: {test_name}")
            except Exception as e:
                logger.error(f"Failed to initialize Playwright for test {test_name}: {str(e)}")
                raise
        
        # Always create a new page for each test
        try:
            self.page = self._initialize_page(test_name)
            logger.info(f"New page created for test: {test_name}")
        except Exception as e:
            logger.error(f"Failed to create page for test {test_name}: {str(e)}")
            raise

    def teardown_method(self, method):
        """
        Method-level teardown - runs after each test method.

        Args:
            method: The test method that was executed
        """
        test_name = method.__name__

        # Screenshots are now handled by pytest_runtest_makereport hook
        # No need to take screenshots here to avoid duplication

        # Clean up Playwright resources
        try:
            self._cleanup_playwright_resources(test_name)
            logger.info(f"Playwright cleaned up successfully for test: {test_name}")
        except Exception as e:
            logger.error(f"Error during Playwright cleanup: {str(e)}")

        logger.info(f"Finished test: {test_name}")

    def _initialize_browser(self, browser_name: str, test_name: str) -> Browser:
        """
        Initialize Playwright browser with specified configuration.

        Args:
            browser_name: Browser name
            test_name: Name of the test

        Returns:
            Browser instance
        """
        # Get additional launch options if needed
        launch_options = self._get_launch_options(test_name)

        # Initialize browser
        browser = PlaywrightManager.get_browser(
            browser_name=browser_name,
            headless=ConfigManager.is_headless(),
            launch_options=launch_options
        )

        return browser

    def _initialize_context(self, context_options: Dict[str, Any], test_name: str) -> BrowserContext:
        """
        Initialize browser context with specified options.

        Args:
            context_options: Context configuration options
            test_name: Name of the test

        Returns:
            Browser context instance
        """
        # Merge with default context options
        default_options = self._get_default_context_options(test_name)
        if context_options:
            default_options.update(context_options)

        # Load session storage state if available
        storage_state = self._load_session_storage_state()
        if storage_state:
            default_options['storage_state'] = storage_state
            logger.info("Loaded authentication session state")

        context = PlaywrightManager.get_context(
            browser=self.browser,
            context_options=default_options
        )

        return context

    def _load_session_storage_state(self) -> Optional[Dict[str, Any]]:
        """
        Load session storage state if available.
        
        Returns:
            Storage state dictionary or None
        """
        try:
            from src.utils.session_manager import SessionManager
            return SessionManager.load_session()
        except Exception as e:
            logger.debug(f"Could not load session state: {str(e)}")
            return None

    def save_session(self):
        """Save current authentication session state."""
        try:
            from src.utils.session_manager import SessionManager
            # Use class-level context if available, otherwise use instance context
            context_to_save = self.__class__._class_context if self.__class__._class_context else self.context
            if context_to_save:
                SessionManager.save_session(context_to_save)
                logger.info("Session saved successfully")
        except Exception as e:
            logger.warning(f"Could not save session: {str(e)}")

    def _initialize_page(self, test_name: str) -> Page:
        """
        Initialize page with specified configuration.

        Args:
            test_name: Name of the test

        Returns:
            Page instance
        """
        page = PlaywrightManager.get_page(context=self.context)

        # Set up page event listeners
        self._setup_page_listeners(page, test_name)

        return page

    def _get_browser_from_markers(self, method) -> str:
        """
        Get browser configuration from pytest markers.

        Args:
            method: Test method

        Returns:
            Browser name
        """
        # Check for browser marker on method
        if hasattr(method, 'pytestmark'):
            for marker in method.pytestmark:
                if marker.name == 'browser' and marker.args:
                    return marker.args[0]

        # Check class-level markers
        if hasattr(self.__class__, 'pytestmark'):
            for marker in self.__class__.pytestmark:
                if marker.name == 'browser' and marker.args:
                    return marker.args[0]

        # Use pytest command line option or default
        browser = getattr(pytest, 'browser', None)
        return browser or ConfigManager.get_browser()

    def _get_environment_from_markers(self, method) -> str:
        """
        Get environment configuration from pytest markers.

        Args:
            method: Test method

        Returns:
            Environment name
        """
        # Check for environment marker
        if hasattr(method, 'pytestmark'):
            for marker in method.pytestmark:
                if marker.name == 'environment' and marker.args:
                    return marker.args[0]

        # Use pytest command line option or default
        environment = getattr(pytest, 'environment', None)
        return environment or ConfigManager.get('environment.default', 'test')

    def _get_context_options_from_markers(self, method) -> Dict[str, Any]:
        """
        Get context options from pytest markers.

        Args:
            method: Test method

        Returns:
            Context options dictionary
        """
        context_options = {}

        if hasattr(method, 'pytestmark'):
            for marker in method.pytestmark:
                if marker.name == 'viewport' and marker.kwargs:
                    context_options['viewport'] = {
                        'width': marker.kwargs.get('width', 1920),
                        'height': marker.kwargs.get('height', 1080)
                    }
                elif marker.name == 'mobile' and marker.args:
                    # Mobile device emulation
                    device_name = marker.args[0]
                    context_options.update(self._get_mobile_device_options(device_name))
                elif marker.name == 'geolocation' and marker.kwargs:
                    context_options['geolocation'] = marker.kwargs
                elif marker.name == 'permissions' and marker.args:
                    context_options['permissions'] = marker.args
                elif marker.name == 'locale' and marker.args:
                    context_options['locale'] = marker.args[0]

        return context_options

    def _get_launch_options(self, test_name: str) -> Dict[str, Any]:
        """
        Get test-specific browser launch options.

        Args:
            test_name: Name of the test

        Returns:
            Launch options dictionary
        """
        launch_options = {}

        # Add test name to browser args for identification
        if 'args' not in launch_options:
            launch_options['args'] = []
        launch_options['args'].append(f'--test-name={test_name}')

        return launch_options

    def _get_default_context_options(self, test_name: str) -> Dict[str, Any]:
        """
        Get default context options for tests.

        Args:
            test_name: Name of the test

        Returns:
            Context options dictionary
        """
        options = {
            'ignore_https_errors': ConfigManager.get('browser.ignore_https_errors', True),
            'accept_downloads': ConfigManager.get('browser.accept_downloads', True),
        }

        # Add video recording if enabled
        if ConfigManager.get('reporting.video_recording', False):
            video_dir = ConfigManager.get('reporting.video_dir', 'reports/videos')
            os.makedirs(video_dir, exist_ok=True)
            options['record_video_dir'] = video_dir
            options['record_video_size'] = ConfigManager.get('reporting.video_size', {'width': 1920, 'height': 1080})

        # Add tracing if enabled
        if ConfigManager.get('reporting.tracing', False):
            options['_tracing'] = True  # Internal flag to enable tracing

        return options

    def _get_mobile_device_options(self, device_name: str) -> Dict[str, Any]:
        """
        Get mobile device emulation options.

        Args:
            device_name: Name of mobile device

        Returns:
            Device emulation options
        """
        # Common mobile devices
        mobile_devices = {
            'iPhone 12': {
                'viewport': {'width': 390, 'height': 844},
                'user_agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1',
                'device_scale_factor': 3,
                'is_mobile': True,
                'has_touch': True
            },
            'Pixel 5': {
                'viewport': {'width': 393, 'height': 851},
                'user_agent': 'Mozilla/5.0 (Linux; Android 11; Pixel 5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/90.0.4430.91 Mobile Safari/537.36',
                'device_scale_factor': 3,
                'is_mobile': True,
                'has_touch': True
            },
            'iPad': {
                'viewport': {'width': 820, 'height': 1180},
                'user_agent': 'Mozilla/5.0 (iPad; CPU OS 14_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1',
                'device_scale_factor': 2,
                'is_mobile': True,
                'has_touch': True
            }
        }

        return mobile_devices.get(device_name, {})

    def _setup_page_listeners(self, page: Page, test_name: str):
        """
        Set up page event listeners for logging and debugging.

        Args:
            page: Page instance
            test_name: Name of the test
        """
        # Console message logging (filtered to reduce noise)
        if ConfigManager.get('logging.console_logs', True):
            def log_console_message(msg):
                # Filter out font-related warnings to reduce log noise
                if "Failed to decode downloaded font" in msg.text or "OTS parsing error" in msg.text:
                    return
                logger.info(f"Console [{msg.type}]: {msg.text}")
            page.on("console", log_console_message)

        # Page error logging
        page.on("pageerror", lambda exc: logger.error(f"Page error in {test_name}: {exc}"))

        # Request/response logging if enabled
        if ConfigManager.get('logging.network_logs', False):
            page.on("request", lambda request: logger.debug(f"→ {request.method} {request.url}"))
            page.on("response", lambda response: logger.debug(f"← {response.status} {response.url}"))

        # Dialog handling
        page.on("dialog", lambda dialog: self._handle_dialog(dialog))

        # File download handling
        page.on("download", lambda download: logger.info(f"Download started: {download.suggested_filename}"))

    def _handle_dialog(self, dialog):
        """
        Handle JavaScript dialogs automatically.

        Args:
            dialog: Dialog instance
        """
        logger.info(f"Dialog appeared: {dialog.message}")

        # Auto-accept dialogs by default (can be overridden in subclasses)
        dialog.accept()

    def _handle_test_failure(self, test_name: str):
        """
        Handle test failure - take screenshot and gather additional info.

        Args:
            test_name: Name of the failed test
        """
        if ConfigManager.get('playwright.screenshot_on_failure', True) and self.page:
            try:
                screenshot_path = ScreenshotUtils.take_playwright_screenshot(
                    self.page, f"{test_name}_FAILED"
                )
                logger.info(f"Screenshot saved for failed test: {screenshot_path}")

                # Store screenshot path for pytest hook
                self._screenshot_path = screenshot_path

                # Log additional debugging information
                self._log_failure_info(test_name)

            except Exception as e:
                logger.error(f"Failed to capture screenshot for failed test: {str(e)}")

    def _handle_test_completion(self, test_name: str):
        """
        Handle test completion - take screenshot for passed tests.

        Args:
            test_name: Name of the completed test
        """
        if ConfigManager.get('screenshot.on_all_tests', True) and self.page:
            try:
                screenshot_path = ScreenshotUtils.take_playwright_screenshot(
                    self.page, f"{test_name}_PASSED"
                )
                logger.info(f"Screenshot saved for passed test: {screenshot_path}")

                # Store screenshot path for pytest hook
                self._screenshot_path = screenshot_path

            except Exception as e:
                logger.error(f"Failed to capture screenshot for passed test: {str(e)}")

    def _log_failure_info(self, test_name: str):
        """
        Log additional information for debugging failed tests.

        Args:
            test_name: Name of the failed test
        """
        try:
            if self.page:
                logger.error(f"Test '{test_name}' failed on page: {self.page.url}")
                logger.error(f"Page title: {self.page.title()}")

                # Log viewport info
                viewport = self.page.viewport_size
                logger.error(f"Viewport: {viewport}")

                # Log performance metrics if available
                try:
                    metrics = self.page.evaluate('''() => {
                        const navigation = performance.getEntriesByType('navigation')[0];
                        return navigation ? {
                            loadTime: navigation.loadEventEnd - navigation.loadEventStart,
                            domContentLoaded: navigation.domContentLoadedEventEnd - navigation.domContentLoadedEventStart,
                            responseTime: navigation.responseEnd - navigation.requestStart
                        } : null;
                    }''')

                    if metrics:
                        logger.error(f"Performance metrics: {metrics}")
                except Exception:
                    pass  # Ignore if performance API not available

        except Exception as e:
            logger.error(f"Error logging failure info: {str(e)}")

    def _cleanup_playwright_resources(self, test_name: str):
        """
        Clean up Playwright resources after test.
        Only closes the page, keeps browser and context open for next test.

        Args:
            test_name: Name of the test
        """
        # Only close page, keep browser and context open
        if self.page:
            try:
                # Save trace if enabled
                if self.context and hasattr(self.context, '_tracing_enabled') and self.context._tracing_enabled:
                    trace_path = f"reports/traces/{test_name}_trace.zip"
                    os.makedirs(os.path.dirname(trace_path), exist_ok=True)
                    self.context.tracing.stop(path=trace_path)

                PlaywrightManager.close_page(self.page)
                self.page = None
                logger.info(f"Page closed for test: {test_name} (browser and context remain open)")
            except Exception as e:
                logger.error(f"Error closing page: {str(e)}")

        # Don't close context or browser - they stay open for next test
        # They will be closed in teardown_class

    # =============================================================================
    # Test Utility Methods
    # =============================================================================

    def navigate_to_url(self, url: str, wait_until: str = 'load', timeout: int = None, 
                       take_screenshot: bool = True):
        """
        Navigate to specified URL.

        Args:
            url: URL to navigate to
            wait_until: Load state to wait for
            timeout: Custom timeout
            take_screenshot: Whether to take screenshot after navigation
        """
        if not self.page:
            raise RuntimeError("Page not initialized")

        logger.info(f"Navigating to: {url}")
        timeout = timeout or ConfigManager.get('playwright.navigation_timeout', 30000)

        try:
            self.page.goto(url, wait_until=wait_until, timeout=timeout)
            
            # Take screenshot after successful navigation if enabled
            if take_screenshot:
                self.take_screenshot_on_navigation(url)
                
        except Exception as e:
            logger.error(f"Failed to navigate to {url}: {str(e)}")
            # Take screenshot on navigation error
            self.take_screenshot_on_error(f"navigation_to_{url.split('/')[-1] or 'home'}")
            raise

    def navigate_to_environment_url(self, environment: str = None, wait_until: str = 'load'):
        """
        Navigate to URL for specified environment.

        Args:
            environment: Environment name (uses default if None)
            wait_until: Load state to wait for
        """
        url = ConfigManager.get_test_url(environment)
        self.navigate_to_url(url, wait_until=wait_until)

    def get_current_url(self) -> str:
        """Get current page URL."""
        if not self.page:
            raise RuntimeError("Page not initialized")
        return self.page.url

    def get_page_title(self) -> str:
        """Get current page title."""
        if not self.page:
            raise RuntimeError("Page not initialized")
        return self.page.title()

    def reload_page(self, wait_until: str = 'load', timeout: int = None):
        """Reload current page."""
        if not self.page:
            raise RuntimeError("Page not initialized")

        timeout = timeout or ConfigManager.get('playwright.navigation_timeout', 30000)
        logger.info("Reloading page")

        try:
            self.page.reload(wait_until=wait_until, timeout=timeout)
        except Exception as e:
            logger.error(f"Failed to reload page: {str(e)}")
            raise

    def take_screenshot(self, name: str = None, full_page: bool = False) -> str:
        """
        Take screenshot of current page.

        Args:
            name: Custom name for screenshot
            full_page: Whether to capture full page

        Returns:
            Path to saved screenshot
        """
        if not self.page:
            raise RuntimeError("Page not initialized")

        if not name:
            test_name = getattr(self, '_pytest_current_test', 'unknown_test')
            name = f"{test_name}_{int(__import__('time').time())}"

        return ScreenshotUtils.take_playwright_screenshot(self.page, name, full_page)

    def wait_for_load_state(self, state: str = 'load', timeout: int = None):
        """
        Wait for page load state.

        Args:
            state: Load state ('load', 'domcontentloaded', 'networkidle')
            timeout: Maximum time to wait in milliseconds
        """
        if not self.page:
            raise RuntimeError("Page not initialized")

        timeout = timeout or ConfigManager.get('playwright.navigation_timeout', 30000)
        self.page.wait_for_load_state(state, timeout=timeout)

    def execute_javascript(self, script: str, *args):
        """
        Execute JavaScript code.

        Args:
            script: JavaScript code to execute
            *args: Arguments to pass to the script

        Returns:
            Result of script execution
        """
        if not self.page:
            raise RuntimeError("Page not initialized")
        return self.page.evaluate(script, args if args else None)

    def get_browser_logs(self) -> list:
        """
        Get browser console logs.

        Returns:
            List of console log entries
        """
        if not self.page:
            return []

        try:
            # Get console logs from the page
            logs = self.page.evaluate('''() => {
                return window.consoleLogs || [];
            }''')
            return logs
        except Exception as e:
            logger.warning(f"Could not retrieve console logs: {str(e)}")
            return []

    def switch_to_new_page(self, timeout: int = None) -> Page:
        """
        Wait for and switch to a new page (popup/tab).

        Args:
            timeout: Custom timeout

        Returns:
            New page instance
        """
        if not self.context:
            raise RuntimeError("Context not initialized")

        timeout = timeout or ConfigManager.get('playwright.navigation_timeout', 30000)

        try:
            # Wait for new page
            with self.context.expect_page(timeout=timeout) as page_info:
                pass  # Action that triggers new page should be performed outside

            new_page = page_info.value
            self.page = new_page  # Switch to new page
            logger.info("Switched to new page")

            return new_page
        except Exception as e:
            logger.error(f"Failed to switch to new page: {str(e)}")
            raise

    def close_current_page(self):
        """Close current page."""
        if self.page:
            self.page.close()
            self.page = None
            logger.debug("Closed current page")

    def get_all_pages(self) -> list:
        """Get all pages in current context."""
        if not self.context:
            return []
        return self.context.pages

    # =============================================================================
    # Assertion Helper Methods
    # =============================================================================

    def assert_url_contains(self, expected_text: str, message: str = None):
        """
        Assert that current URL contains expected text.

        Args:
            expected_text: Text that should be in the URL
            message: Custom assertion message
        """
        current_url = self.get_current_url()
        assert expected_text in current_url, (
            message or f"Expected URL to contain '{expected_text}', but was '{current_url}'"
        )

    def assert_title_equals(self, expected_title: str, message: str = None):
        """
        Assert that page title equals expected value.

        Args:
            expected_title: Expected page title
            message: Custom assertion message
        """
        actual_title = self.get_page_title()
        assert actual_title == expected_title, (
            message or f"Expected title '{expected_title}', but was '{actual_title}'"
        )

    def assert_title_contains(self, expected_text: str, message: str = None):
        """
        Assert that page title contains expected text.

        Args:
            expected_text: Text that should be in the title
            message: Custom assertion message
        """
        actual_title = self.get_page_title()
        assert expected_text in actual_title, (
            message or f"Expected title to contain '{expected_text}', but was '{actual_title}'"
        )

    def assert_element_visible(self, selector: str, timeout: int = None, message: str = None,
                              take_screenshot: bool = True):
        """
        Assert that element is visible.

        Args:
            selector: Element selector
            timeout: Custom timeout
            message: Custom assertion message
            take_screenshot: Whether to take screenshot for assertion
        """
        timeout = timeout or ConfigManager.get('playwright.default_timeout', 30000)

        try:
            locator = self.page.locator(selector)
            locator.wait_for(state='visible', timeout=timeout)
            
            # Take screenshot on successful assertion if enabled
            if take_screenshot:
                self.take_screenshot_on_assertion(f"element_visible_{selector}", passed=True)
                
        except Exception as e:
            # Take screenshot on failed assertion if enabled
            if take_screenshot:
                self.take_screenshot_on_assertion(f"element_visible_{selector}", passed=False)
            assert False, (
                message or f"Element '{selector}' is not visible within {timeout}ms"
            )

    def assert_element_hidden(self, selector: str, timeout: int = None, message: str = None):
        """
        Assert that element is hidden.

        Args:
            selector: Element selector
            timeout: Custom timeout
            message: Custom assertion message
        """
        timeout = timeout or ConfigManager.get('playwright.default_timeout', 30000)

        try:
            locator = self.page.locator(selector)
            locator.wait_for(state='hidden', timeout=timeout)
        except Exception:
            assert False, (
                message or f"Element '{selector}' is not hidden within {timeout}ms"
            )

    def assert_text_equals(self, selector: str, expected_text: str, message: str = None):
        """
        Assert that element text equals expected value.

        Args:
            selector: Element selector
            expected_text: Expected text
            message: Custom assertion message
        """
        locator = self.page.locator(selector)
        actual_text = locator.text_content() or ""

        assert actual_text.strip() == expected_text, (
            message or f"Expected text '{expected_text}', but was '{actual_text.strip()}'"
        )

    def assert_text_contains(self, selector: str, expected_text: str, message: str = None):
        """
        Assert that element text contains expected text.

        Args:
            selector: Element selector
            expected_text: Text that should be contained
            message: Custom assertion message
        """
        locator = self.page.locator(selector)
        actual_text = locator.text_content() or ""

        assert expected_text in actual_text, (
            message or f"Expected text to contain '{expected_text}', but was '{actual_text}'"
        )

    # =============================================================================
    # Pytest Integration
    # =============================================================================

    def take_screenshot(self, name: str = None, add_timestamp: bool = True, 
                       step_description: str = None, full_page: bool = False) -> str:
        """
        Take screenshot and add it to the collected screenshots list.
        
        Args:
            name: Custom name for screenshot
            add_timestamp: Whether to add timestamp to filename
            step_description: Description of the test step for better debugging
            full_page: Whether to capture full page screenshot
            
        Returns:
            Path to saved screenshot file
        """
        if not self.page:
            logger.warning("No Playwright page available for screenshot")
            return None
            
        try:
            # Generate meaningful screenshot name if not provided
            if not name:
                test_name = getattr(self, '_test_name', 'unknown_test')
                step_num = len(self._collected_screenshots) + 1
                name = f"{test_name}_step_{step_num}"
                if step_description:
                    name += f"_{step_description.replace(' ', '_').lower()}"
            
            # Take screenshot using ScreenshotUtils
            screenshot_path = ScreenshotUtils.take_playwright_screenshot(
                self.page, name, full_page
            )
            
            # Add to collected screenshots if not already present
            if screenshot_path and screenshot_path not in self._collected_screenshots:
                # Use absolute path for HTML report compatibility to avoid path issues
                absolute_path = os.path.abspath(screenshot_path)
                self._collected_screenshots.append(absolute_path)
                
                # Log screenshot with step description
                log_msg = f"Screenshot collected: {os.path.basename(screenshot_path)}"
                if step_description:
                    log_msg += f" - {step_description}"
                logger.info(log_msg)
            
            return screenshot_path
            
        except Exception as e:
            logger.error(f"Failed to take screenshot: {e}")
            return None

    def take_screenshot_on_navigation(self, url: str, step_description: str = None) -> str:
        """
        Take screenshot after navigating to a URL.
        
        Args:
            url: URL that was navigated to
            step_description: Description of the navigation step
            
        Returns:
            Path to saved screenshot file
        """
        if not step_description:
            step_description = f"navigated_to_{url.split('/')[-1] or 'home'}"
        
        return self.take_screenshot(
            step_description=step_description,
            full_page=True
        )

    def take_screenshot_on_action(self, action_description: str, element_selector: str = None) -> str:
        """
        Take screenshot after performing an action.
        
        Args:
            action_description: Description of the action performed
            element_selector: Optional selector of the element that was acted upon
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"after_{action_description.replace(' ', '_').lower()}"
        if element_selector:
            step_description += f"_on_{element_selector.replace('#', '').replace('.', '').replace(' ', '_')}"
        
        return self.take_screenshot(
            step_description=step_description
        )

    def take_screenshot_on_assertion(self, assertion_description: str, passed: bool = True) -> str:
        """
        Take screenshot for assertion verification.
        
        Args:
            assertion_description: Description of what was being asserted
            passed: Whether the assertion passed
            
        Returns:
            Path to saved screenshot file
        """
        status = "passed" if passed else "failed"
        step_description = f"assertion_{assertion_description.replace(' ', '_').lower()}_{status}"
        
        return self.take_screenshot(
            step_description=step_description,
            full_page=True
        )

    def take_screenshot_on_error(self, error_description: str) -> str:
        """
        Take screenshot when an error occurs.
        
        Args:
            error_description: Description of the error
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"error_{error_description.replace(' ', '_').lower()}"
        
        return self.take_screenshot(
            step_description=step_description,
            full_page=True
        )

    @pytest.fixture(autouse=True)
    def _pytest_integration(self, request):
        """Pytest integration fixture."""
        self._pytest_current_test = request.node.name

        # Store outcome for teardown
        outcome = yield
        self._pytest_outcome = outcome