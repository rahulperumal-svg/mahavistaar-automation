"""
Configuration Manager for Test Automation Framework

This module handles loading and managing configuration settings from YAML files,
environment variables, and provides centralized access to framework settings.
"""

import os
import yaml
from pathlib import Path
from typing import Any, Dict, Optional, Union
from loguru import logger
import sys
from dotenv import load_dotenv

# Load .env before anything else so environment overrides are available
load_dotenv()


class ConfigManager:
    """
    Singleton class to manage configuration settings for the automation framework.

    This class loads configuration from YAML files and environment variables,
    providing a centralized way to access framework settings.
    """

    _instance = None
    _config = None
    _config_path = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigManager, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if self._config is None:
            self._load_config()

    def _load_config(self):
        """Load configuration from YAML file and environment variables."""
        try:
            # Get the project root directory
            project_root = Path(__file__).parent.parent.parent
            config_file = project_root / "config" / "config.yaml"

            if not config_file.exists():
                logger.warning(f"Config file not found at {config_file}. Using default configuration.")
                self._config = self._get_default_config()
                return

            with open(config_file, 'r') as file:
                self._config = yaml.safe_load(file)
                self._config_path = str(config_file)
                logger.info(f"Configuration loaded from {config_file}")

            # Override with environment variables if they exist
            self._override_with_env_vars()

        except Exception as e:
            logger.error(f"Error loading configuration: {str(e)}")
            logger.info("Using default configuration")
            self._config = self._get_default_config()

    def _override_with_env_vars(self):
        """Override configuration values with environment variables if they exist."""
        env_mappings = {
            'BROWSER': ['browser', 'default'],
            'HEADLESS': ['browser', 'headless'],
            'TEST_URL': ['environment', 'test_url'],
            'GRID_ENABLED': ['webdriver', 'grid_enabled'],
            'GRID_HUB_URL': ['webdriver', 'grid_hub_url'],
            'LOG_LEVEL': ['logging', 'level'],
            'MH_SCREENSHOT_DIR': ['reporting', 'screenshot_dir'],
            'PARALLEL_THREADS': ['parallel_execution', 'thread_count']
        }

        for env_var, config_path in env_mappings.items():
            env_value = os.getenv(env_var)
            if env_value is not None:
                # Convert string values to appropriate types
                if env_value.lower() in ['true', 'false']:
                    env_value = env_value.lower() == 'true'
                elif env_value.isdigit():
                    env_value = int(env_value)

                # Set the value in config
                current = self._config
                for key in config_path[:-1]:
                    if key not in current:
                        current[key] = {}
                    current = current[key]
                current[config_path[-1]] = env_value
                logger.info(f"Configuration overridden by environment: {env_var} = {env_value}")

    def _get_default_config(self) -> Dict[str, Any]:
        """Return default configuration if config file is not found."""
        return {
            'browser': {
                'default': 'chrome',
                'headless': False,
                'window_size': '1920x1080',
                'implicit_wait': 10,
                'page_load_timeout': 30,
                'script_timeout': 30
            },
            'environment': {
                'test_url': 'https://example.com',
                'default': 'test'
            },
            'webdriver': {
                'auto_download': True,
                'version': 'latest',
                'grid_enabled': False,
                'grid_hub_url': 'http://localhost:4444/wd/hub'
            },
            'selenium': {
                'explicit_wait': 15,
                'fluent_wait': 20,
                'poll_frequency': 0.5,
                'retry_count': 3,
                'screenshot_on_failure': True
            },
            'logging': {
                'level': 'INFO',
                'format': '{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} - {message}',
                'file_rotation': '10 MB',
                'retention': '7 days'
            },
            'parallel_execution': {
                'enabled': True,
                'thread_count': 4,
                'max_workers': 8
            },
            'reporting': {
                'allure_results_dir': 'reports/allure-results',
                'html_report_dir': 'reports/html',
                'screenshot_dir': 'reports/screenshots',
                'video_recording': False
            }
        }

    @classmethod
    def get(cls, key_path: str, default: Any = None) -> Any:
        """
        Get configuration value using dot notation.

        Args:
            key_path: Dot-separated path to the configuration value (e.g., 'browser.default')
            default: Default value to return if key is not found

        Returns:
            Configuration value or default if not found
        """
        instance = cls()
        keys = key_path.split('.')
        value = instance._config

        try:
            for key in keys:
                value = value[key]
            return value
        except (KeyError, TypeError):
            logger.warning(f"Configuration key '{key_path}' not found, using default: {default}")
            return default

    @classmethod
    def get_browser(cls) -> str:
        """Get default browser configuration."""
        return cls.get('browser.default', 'chrome')

    @classmethod
    def is_headless(cls) -> bool:
        """Check if browser should run in headless mode."""
        return cls.get('browser.headless', False)

    @classmethod
    def get_window_size(cls) -> str:
        """Get browser window size configuration."""
        return cls.get('browser.window_size', '1920x1080')

    @classmethod
    def get_implicit_wait(cls) -> int:
        """Get implicit wait timeout."""
        return cls.get('browser.implicit_wait', 10)

    @classmethod
    def get_page_load_timeout(cls) -> int:
        """Get page load timeout."""
        return cls.get('browser.page_load_timeout', 30)

    @classmethod
    def get_test_url(cls, environment: str = None) -> str:
        """Get test URL for specified environment."""
        if environment:
            return cls.get(f'environment.{environment}_url', cls.get('environment.test_url'))
        return cls.get('environment.test_url', 'https://example.com')

    @classmethod
    def is_grid_enabled(cls) -> bool:
        """Check if Selenium Grid is enabled."""
        return cls.get('webdriver.grid_enabled', False)

    @classmethod
    def get_grid_hub_url(cls) -> str:
        """Get Selenium Grid hub URL."""
        return cls.get('webdriver.grid_hub_url', 'http://localhost:4444/wd/hub')

    @classmethod
    def get_explicit_wait(cls) -> int:
        """Get explicit wait timeout."""
        return cls.get('selenium.explicit_wait', 15)

    @classmethod
    def get_retry_count(cls) -> int:
        """Get retry count for failed operations."""
        return cls.get('selenium.retry_count', 3)

    @classmethod
    def is_screenshot_on_failure_enabled(cls) -> bool:
        """Check if screenshot on failure is enabled."""
        return cls.get('selenium.screenshot_on_failure', True)

    @classmethod
    def is_parallel_execution_enabled(cls) -> bool:
        """Check if parallel execution is enabled."""
        return cls.get('parallel_execution.enabled', True)

    @classmethod
    def get_thread_count(cls) -> int:
        """Get number of threads for parallel execution."""
        return cls.get('parallel_execution.thread_count', 4)

    @classmethod
    def get_allure_results_dir(cls) -> str:
        """Get Allure results directory."""
        return cls.get('reporting.allure_results_dir', 'reports/allure-results')

    @classmethod
    def get_screenshot_dir(cls) -> str:
        """Get screenshot directory."""
        return cls.get('reporting.screenshot_dir', 'reports/screenshots')

    @classmethod
    def get_log_level(cls) -> str:
        """Get logging level."""
        return cls.get('logging.level', 'INFO')

    @classmethod
    def get_log_format(cls) -> str:
        """Get logging format."""
        return cls.get('logging.format',
                      '{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} - {message}')

    @classmethod
    def reload_config(cls):
        """Reload configuration from file."""
        instance = cls()
        instance._config = None
        instance._load_config()
        logger.info("Configuration reloaded")

    @classmethod
    def get_all_config(cls) -> Dict[str, Any]:
        """Get entire configuration dictionary."""
        instance = cls()
        return instance._config.copy()

    @classmethod
    def update_config(cls, key_path: str, value: Any):
        """
        Update configuration value at runtime.

        Args:
            key_path: Dot-separated path to the configuration value
            value: New value to set
        """
        instance = cls()
        keys = key_path.split('.')
        config = instance._config

        # Navigate to the parent of the target key
        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]

        # Set the value
        config[keys[-1]] = value
        logger.info(f"Configuration updated: {key_path} = {value}")
