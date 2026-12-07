"""
Playwright Manager for Test Automation Framework

This module handles Playwright browser initialization, management, and cleanup
for different browsers with support for local and cloud execution.
"""

import os
import asyncio
from typing import Optional, Dict, Any, List, Union
from pathlib import Path
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page
from playwright.sync_api import sync_playwright, Playwright as SyncPlaywright, Browser as SyncBrowser, BrowserContext as SyncBrowserContext, Page as SyncPage
from threading import local
from loguru import logger
from src.core.config_manager import ConfigManager


class PlaywrightManager:
    """
    Thread-safe Playwright manager that handles browser initialization,
    configuration, and cleanup for different browsers and execution modes.

    Supports both sync and async modes for different testing scenarios.
    """

    _thread_local = local()
    _playwright_instance = None
    _browser_instance = None
    _context_instance = None

    @classmethod
    def get_browser(cls, browser_name: str = None, headless: bool = None,
                   viewport: Dict[str, int] = None, context_options: Dict[str, Any] = None,
                   launch_options: Dict[str, Any] = None) -> SyncBrowser:
        """
        Get Playwright browser instance with specified configuration.

        Args:
            browser_name: Browser name (chromium, firefox, webkit)
            headless: Run browser in headless mode
            viewport: Browser viewport size {'width': 1920, 'height': 1080}
            context_options: Browser context options
            launch_options: Browser launch options

        Returns:
            Playwright Browser instance

        Raises:
            Exception: If browser initialization fails
        """
        try:
            # Use provided values or fall back to configuration
            browser_name = browser_name or ConfigManager.get_browser()
            headless = headless if headless is not None else ConfigManager.is_headless()

            # Map browser names
            browser_name = cls._map_browser_name(browser_name)

            logger.info(f"Initializing Playwright Browser - Browser: {browser_name}, "
                       f"Headless: {headless}, Viewport: {viewport}")

            # Initialize Playwright
            if not hasattr(cls._thread_local, 'playwright') or cls._thread_local.playwright is None:
                cls._thread_local.playwright = sync_playwright().start()

            # Get browser type
            browser_type = getattr(cls._thread_local.playwright, browser_name)

            # Prepare launch options
            launch_opts = cls._get_launch_options(browser_name, headless, launch_options)

            # Launch browser
            browser = browser_type.launch(**launch_opts)

            # Store browser in thread-local storage
            cls._thread_local.browser = browser
            logger.info(f"Playwright browser initialized successfully")

            return browser

        except Exception as e:
            logger.error(f"Failed to initialize Playwright browser: {str(e)}")
            raise

    @classmethod
    def get_context(cls, browser: SyncBrowser = None, context_options: Dict[str, Any] = None) -> SyncBrowserContext:
        """
        Get browser context with specified options.

        Args:
            browser: Browser instance (uses current if None)
            context_options: Context configuration options

        Returns:
            Browser context instance
        """
        try:
            browser = browser or cls.get_current_browser()
            if not browser:
                raise RuntimeError("No browser instance available")

            # Prepare context options
            context_opts = cls._get_context_options(context_options)

            # Create context
            context = browser.new_context(**context_opts)

            # Store context in thread-local storage
            cls._thread_local.context = context
            logger.info("Browser context created successfully")

            return context

        except Exception as e:
            logger.error(f"Failed to create browser context: {str(e)}")
            raise

    @classmethod
    def get_page(cls, context: SyncBrowserContext = None) -> SyncPage:
        """
        Get new page from context.

        Args:
            context: Browser context (uses current if None)

        Returns:
            Page instance
        """
        try:
            context = context or cls.get_current_context()
            if not context:
                # Create context if it doesn't exist
                context = cls.get_context()

            # Create new page
            page = context.new_page()

            # Configure page settings
            cls._configure_page(page)

            # Store page in thread-local storage
            cls._thread_local.page = page
            logger.info("New page created successfully")

            return page

        except Exception as e:
            logger.error(f"Failed to create page: {str(e)}")
            raise

    @classmethod
    def _map_browser_name(cls, browser_name: str) -> str:
        """Map browser names to Playwright browser types."""
        browser_mapping = {
            'chrome': 'chromium',
            'chrome-canary': 'chromium',
            'chromium': 'chromium',
            'firefox': 'firefox',
            'safari': 'webkit',
            'webkit': 'webkit',
            'edge': 'chromium'
        }
        return browser_mapping.get(browser_name.lower(), 'chromium')

    @classmethod
    def _get_launch_options(cls, browser_name: str, headless: bool,
                           custom_options: Dict[str, Any] = None) -> Dict[str, Any]:
        """Get browser launch options."""
        options = {
            'headless': headless,
            
            'slow_mo': ConfigManager.get('browser.slow_mo', 0),
            'timeout': ConfigManager.get('browser.launch_timeout', 30000)
        }

        # Browser-specific options
        if browser_name == 'chromium':
            options.update(cls._get_chromium_options(headless))
        elif browser_name == 'firefox':
            options.update(cls._get_firefox_options())
        elif browser_name == 'webkit':
            options.update(cls._get_webkit_options())

        # Apply custom options
        if custom_options:
            options.update(custom_options)

        # Filter None values
        return {k: v for k, v in options.items() if v is not None}

    @classmethod
    def _get_chromium_options(cls, headless: bool) -> Dict[str, Any]:
        """Get Chromium-specific launch options."""
        args = [
            '--no-sandbox',
            '--disable-dev-shm-usage',
            '--disable-gpu',
            '--disable-extensions',
            '--disable-background-timer-throttling',
            '--disable-backgrounding-occluded-windows',
            '--disable-renderer-backgrounding',
            '--disable-features=TranslateUI',
            '--disable-ipc-flooding-protection'
        ]

        if headless:
            args.extend([
                '--disable-background-networking',
                '--disable-background-timer-throttling',
                '--disable-client-side-phishing-detection',
                '--disable-default-apps',
                '--disable-hang-monitor',
                '--disable-popup-blocking',
                '--disable-prompt-on-repost',
                '--disable-sync',
                '--disable-web-resources',
                '--metrics-recording-only',
                '--no-first-run',
                '--safebrowsing-disable-auto-update'
            ])

        # Add custom args from configuration
        custom_args = ConfigManager.get('browser.chromium_args', [])
        if custom_args:
            args.extend(custom_args)

        return {
            'args': args,
            'ignore_default_args': ['--enable-automation'],
            'channel': ConfigManager.get('browser.chromium_channel', None)  # 'chrome', 'chrome-beta', etc.
        }

    @classmethod
    def _get_firefox_options(cls) -> Dict[str, Any]:
        """Get Firefox-specific launch options."""
        return {
            'firefox_user_prefs': {
                'dom.webnotifications.enabled': False,
                'media.volume_scale': '0.0',
                'dom.push.enabled': False,
                'browser.safebrowsing.enabled': False,
                'browser.safebrowsing.malware.enabled': False
            }
        }

    @classmethod
    def _get_webkit_options(cls) -> Dict[str, Any]:
        """Get WebKit-specific launch options."""
        return {}

    @classmethod
    def _get_context_options(cls, custom_options: Dict[str, Any] = None) -> Dict[str, Any]:
        """Get browser context options."""
        viewport_config = ConfigManager.get('browser.viewport', {'width': 1366, 'height': 768})

        options = {
            'viewport': viewport_config,
            'ignore_https_errors': ConfigManager.get('browser.ignore_https_errors', True),
            'java_script_enabled': ConfigManager.get('browser.javascript_enabled', True),
            'accept_downloads': ConfigManager.get('browser.accept_downloads', True),
            'user_agent': ConfigManager.get('browser.user_agent', None),
            'extra_http_headers': ConfigManager.get('browser.extra_headers', {}),
            'geolocation': ConfigManager.get('browser.geolocation', None),
            'permissions': ConfigManager.get('browser.permissions', ['clipboard-read', 'clipboard-write']),
            'color_scheme': ConfigManager.get('browser.color_scheme', None),  # 'dark', 'light', 'no-preference'
            'timezone_id': ConfigManager.get('browser.timezone', None),
            'locale': ConfigManager.get('browser.locale', None),
            'record_video_dir': ConfigManager.get('reporting.video_dir', None) if ConfigManager.get('reporting.video_recording', False) else None
        }

        # Apply custom options
        if custom_options:
            options.update(custom_options)

        # Filter None values
        return {k: v for k, v in options.items() if v is not None}

    @classmethod
    def _configure_page(cls, page: SyncPage):
        """Configure page with default settings."""
        # Set timeouts
        page.set_default_timeout(ConfigManager.get('playwright.page_timeout', 30000))
        page.set_default_navigation_timeout(ConfigManager.get('playwright.navigation_timeout', 30000))

        # Viewport is already set in context options, but ensure it's applied
        # This ensures the viewport is set even if context options didn't apply it
        viewport = ConfigManager.get('browser.viewport', {'width': 1366, 'height': 768})
        if viewport:
            try:
                # Playwright set_viewport_size accepts width and height as separate arguments
                page.set_viewport_size(viewport['width'], viewport['height'])
                logger.debug(f"Viewport set to {viewport['width']}x{viewport['height']}")
            except Exception as e:
                logger.warning(f"Could not set viewport size: {str(e)}")

        # Add console logging (filtered to reduce noise)
        if ConfigManager.get('logging.console_logs', True):
            def log_console_message(msg):
                # Filter out font-related warnings to reduce log noise
                if "Failed to decode downloaded font" in msg.text or "OTS parsing error" in msg.text:
                    return
                logger.info(f"Console [{msg.type}]: {msg.text}")
            page.on("console", log_console_message)

        # Add error logging
        page.on("pageerror", lambda exc: logger.error(f"Page error: {exc}"))

        # Add request/response logging if enabled
        if ConfigManager.get('logging.network_logs', False):
            page.on("request", lambda request: logger.debug(f"Request: {request.method} {request.url}"))
            page.on("response", lambda response: logger.debug(f"Response: {response.status} {response.url}"))

    @classmethod
    def get_current_browser(cls) -> Optional[SyncBrowser]:
        """Get current browser instance from thread-local storage."""
        return getattr(cls._thread_local, 'browser', None)

    @classmethod
    def get_current_context(cls) -> Optional[SyncBrowserContext]:
        """Get current context instance from thread-local storage."""
        return getattr(cls._thread_local, 'context', None)

    @classmethod
    def get_current_page(cls) -> Optional[SyncPage]:
        """Get current page instance from thread-local storage."""
        return getattr(cls._thread_local, 'page', None)

    @classmethod
    def close_page(cls, page: SyncPage = None):
        """Close specific page or current page."""
        page = page or cls.get_current_page()
        if page:
            try:
                page.close()
                logger.info("Page closed successfully")
            except Exception as e:
                logger.error(f"Error closing page: {str(e)}")
            finally:
                if hasattr(cls._thread_local, 'page') and cls._thread_local.page == page:
                    cls._thread_local.page = None

    @classmethod
    def close_context(cls, context: SyncBrowserContext = None):
        """Close specific context or current context."""
        context = context or cls.get_current_context()
        if context:
            try:
                context.close()
                logger.info("Browser context closed successfully")
            except Exception as e:
                logger.error(f"Error closing context: {str(e)}")
            finally:
                if hasattr(cls._thread_local, 'context') and cls._thread_local.context == context:
                    cls._thread_local.context = None

    @classmethod
    def close_browser(cls, browser: SyncBrowser = None):
        """Close specific browser or current browser."""
        browser = browser or cls.get_current_browser()
        if browser:
            try:
                browser.close()
                logger.info("Browser closed successfully")
            except Exception as e:
                logger.error(f"Error closing browser: {str(e)}")
            finally:
                if hasattr(cls._thread_local, 'browser') and cls._thread_local.browser == browser:
                    cls._thread_local.browser = None

    @classmethod
    def quit_playwright(cls):
        """Quit Playwright instance and clean up resources."""
        try:
            # Close current page
            cls.close_page()

            # Close current context
            cls.close_context()

            # Close current browser
            cls.close_browser()

            # Stop Playwright
            if hasattr(cls._thread_local, 'playwright') and cls._thread_local.playwright:
                cls._thread_local.playwright.stop()
                cls._thread_local.playwright = None
                logger.info("Playwright instance stopped successfully")

        except Exception as e:
            logger.error(f"Error during Playwright cleanup: {str(e)}")

    @classmethod
    def restart_browser(cls, browser_name: str = None, headless: bool = None,
                       context_options: Dict[str, Any] = None,
                       launch_options: Dict[str, Any] = None) -> SyncBrowser:
        """Restart browser with new or same configuration."""
        logger.info("Restarting browser...")
        cls.quit_playwright()
        browser = cls.get_browser(browser_name, headless, launch_options=launch_options)
        cls.get_context(browser, context_options)
        cls.get_page()
        return browser

    @classmethod
    def is_browser_active(cls) -> bool:
        """Check if browser is active and responsive."""
        browser = cls.get_current_browser()
        if not browser:
            return False

        try:
            # Check if browser is still connected
            return browser.is_connected()
        except Exception:
            return False

    @classmethod
    def get_browser_info(cls) -> Dict[str, Any]:
        """Get information about current browser instance."""
        browser = cls.get_current_browser()
        context = cls.get_current_context()
        page = cls.get_current_page()

        if not browser:
            return {}

        try:
            info = {
                'browser_type': str(type(browser)).split('.')[-1].replace("'>", ""),
                'is_connected': browser.is_connected(),
                'version': browser.version,
                'contexts_count': len(browser.contexts)
            }

            if context:
                info['context_pages'] = len(context.pages)

            if page:
                info.update({
                    'current_url': page.url,
                    'title': page.title(),
                    'viewport': page.viewport_size
                })

            return info

        except Exception as e:
            logger.error(f"Error getting browser info: {str(e)}")
            return {}

    @classmethod
    def install_browsers(cls, browsers: List[str] = None, with_deps: bool = True):
        """
        Install Playwright browsers.

        Args:
            browsers: List of browsers to install (chromium, firefox, webkit)
            with_deps: Install system dependencies
        """
        try:
            from playwright._impl._driver import compute_driver_executable
            import subprocess

            driver_executable = compute_driver_executable()

            if browsers:
                for browser in browsers:
                    cmd = [str(driver_executable), "install"]
                    if with_deps:
                        cmd.append("--with-deps")
                    cmd.append(browser)

                    logger.info(f"Installing {browser} browser...")
                    subprocess.run(cmd, check=True)
            else:
                cmd = [str(driver_executable), "install"]
                if with_deps:
                    cmd.append("--with-deps")

                logger.info("Installing all Playwright browsers...")
                subprocess.run(cmd, check=True)

            logger.info("Browser installation completed successfully")

        except Exception as e:
            logger.error(f"Error installing browsers: {str(e)}")
            raise


class AsyncPlaywrightManager:
    """
    Async version of PlaywrightManager for async test scenarios.
    """

    @classmethod
    async def get_browser(cls, browser_name: str = None, headless: bool = None,
                         launch_options: Dict[str, Any] = None) -> Browser:
        """Get async Playwright browser instance."""
        try:
            browser_name = browser_name or ConfigManager.get_browser()
            browser_name = PlaywrightManager._map_browser_name(browser_name)
            headless = headless if headless is not None else ConfigManager.is_headless()

            logger.info(f"Initializing Async Playwright Browser - Browser: {browser_name}, Headless: {headless}")

            # Initialize async Playwright
            playwright = await async_playwright().start()

            # Get browser type
            browser_type = getattr(playwright, browser_name)

            # Prepare launch options
            launch_opts = PlaywrightManager._get_launch_options(browser_name, headless, launch_options)

            # Launch browser
            browser = await browser_type.launch(**launch_opts)

            logger.info("Async Playwright browser initialized successfully")
            return browser

        except Exception as e:
            logger.error(f"Failed to initialize async Playwright browser: {str(e)}")
            raise

    @classmethod
    async def get_context(cls, browser: Browser, context_options: Dict[str, Any] = None) -> BrowserContext:
        """Get async browser context."""
        context_opts = PlaywrightManager._get_context_options(context_options)
        context = await browser.new_context(**context_opts)
        logger.info("Async browser context created successfully")
        return context

    @classmethod
    async def get_page(cls, context: BrowserContext) -> Page:
        """Get async page."""
        page = await context.new_page()

        # Configure page settings (async version)
        await page.set_default_timeout(ConfigManager.get('playwright.page_timeout', 30000))
        await page.set_default_navigation_timeout(ConfigManager.get('playwright.navigation_timeout', 30000))

        logger.info("Async page created successfully")
        return page