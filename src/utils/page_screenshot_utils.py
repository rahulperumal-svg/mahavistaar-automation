"""
Page Screenshot Utilities for Test Automation Framework

This module provides utilities for capturing screenshots from page objects
with automatic integration into test reports and enhanced debugging capabilities.
"""

import os
from typing import Optional, List, Dict, Any
from playwright.sync_api import Page, Locator
from loguru import logger
from src.utils.screenshot_utils import ScreenshotUtils


class PageScreenshotUtils:
    """
    Utility class for capturing screenshots from page objects with enhanced features.
    
    This class provides methods for taking screenshots from page objects with
    automatic integration into test reports, metadata tracking, and debugging support.
    """

    def __init__(self, page: Page, test_instance=None):
        """
        Initialize page screenshot utilities.
        
        Args:
            page: Playwright Page instance
            test_instance: Test instance for collecting screenshots
        """
        self.page = page
        self.test_instance = test_instance
        self._screenshot_count = 0

    def take_page_screenshot(self, name: str = None, step_description: str = None, 
                           full_page: bool = False, add_timestamp: bool = True) -> str:
        """
        Take screenshot of the current page.
        
        Args:
            name: Custom name for screenshot
            step_description: Description of the step being captured
            full_page: Whether to capture full page
            add_timestamp: Whether to add timestamp to filename
            
        Returns:
            Path to saved screenshot file
        """
        try:
            self._screenshot_count += 1
            
            # Generate meaningful name if not provided
            if not name:
                name = f"page_screenshot_{self._screenshot_count}"
                if step_description:
                    name += f"_{step_description.replace(' ', '_').lower()}"
            
            # Take screenshot using ScreenshotUtils
            screenshot_path = ScreenshotUtils.take_playwright_screenshot(
                self.page, name, full_page
            )
            
            # Add to test instance if available
            if self.test_instance and hasattr(self.test_instance, '_collected_screenshots'):
                if screenshot_path and screenshot_path not in self.test_instance._collected_screenshots:
                    absolute_path = os.path.abspath(screenshot_path)
                    self.test_instance._collected_screenshots.append(absolute_path)
                    logger.info(f"Page screenshot collected: {os.path.basename(screenshot_path)}")
            
            return screenshot_path
            
        except Exception as e:
            logger.error(f"Failed to take page screenshot: {e}")
            return None

    def take_element_screenshot(self, locator: Locator, name: str = None, 
                              step_description: str = None) -> str:
        """
        Take screenshot of a specific element.
        
        Args:
            locator: Playwright Locator for the element
            name: Custom name for screenshot
            step_description: Description of the step being captured
            
        Returns:
            Path to saved screenshot file
        """
        try:
            self._screenshot_count += 1
            
            # Generate meaningful name if not provided
            if not name:
                name = f"element_screenshot_{self._screenshot_count}"
                if step_description:
                    name += f"_{step_description.replace(' ', '_').lower()}"
            
            # Take element screenshot
            screenshot_path = ScreenshotUtils.take_playwright_screenshot(
                self.page, name, full_page=False
            )
            
            # Add to test instance if available
            if self.test_instance and hasattr(self.test_instance, '_collected_screenshots'):
                if screenshot_path and screenshot_path not in self.test_instance._collected_screenshots:
                    absolute_path = os.path.abspath(screenshot_path)
                    self.test_instance._collected_screenshots.append(absolute_path)
                    logger.info(f"Element screenshot collected: {os.path.basename(screenshot_path)}")
            
            return screenshot_path
            
        except Exception as e:
            logger.error(f"Failed to take element screenshot: {e}")
            return None

    def take_before_action_screenshot(self, action_description: str, 
                                    element_selector: str = None) -> str:
        """
        Take screenshot before performing an action.
        
        Args:
            action_description: Description of the action about to be performed
            element_selector: Optional selector of the element being acted upon
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"before_{action_description.replace(' ', '_').lower()}"
        if element_selector:
            step_description += f"_on_{element_selector.replace('#', '').replace('.', '').replace(' ', '_')}"
        
        return self.take_page_screenshot(step_description=step_description)

    def take_after_action_screenshot(self, action_description: str, 
                                   element_selector: str = None) -> str:
        """
        Take screenshot after performing an action.
        
        Args:
            action_description: Description of the action that was performed
            element_selector: Optional selector of the element that was acted upon
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"after_{action_description.replace(' ', '_').lower()}"
        if element_selector:
            step_description += f"_on_{element_selector.replace('#', '').replace('.', '').replace(' ', '_')}"
        
        return self.take_page_screenshot(step_description=step_description)

    def take_form_screenshot(self, form_name: str, state: str = "filled") -> str:
        """
        Take screenshot of a form in a specific state.
        
        Args:
            form_name: Name of the form
            state: State of the form (filled, empty, submitted, etc.)
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"form_{form_name}_{state}"
        return self.take_page_screenshot(step_description=step_description, full_page=True)

    def take_validation_screenshot(self, validation_type: str, 
                                 element_selector: str = None, passed: bool = True) -> str:
        """
        Take screenshot for validation/assertion verification.
        
        Args:
            validation_type: Type of validation being performed
            element_selector: Optional selector of the element being validated
            passed: Whether the validation passed
            
        Returns:
            Path to saved screenshot file
        """
        status = "passed" if passed else "failed"
        step_description = f"validation_{validation_type}_{status}"
        if element_selector:
            step_description += f"_on_{element_selector.replace('#', '').replace('.', '').replace(' ', '_')}"
        
        return self.take_page_screenshot(step_description=step_description, full_page=True)

    def take_error_screenshot(self, error_description: str, 
                            element_selector: str = None) -> str:
        """
        Take screenshot when an error occurs.
        
        Args:
            error_description: Description of the error
            element_selector: Optional selector of the element where error occurred
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"error_{error_description.replace(' ', '_').lower()}"
        if element_selector:
            step_description += f"_on_{element_selector.replace('#', '').replace('.', '').replace(' ', '_')}"
        
        return self.take_page_screenshot(step_description=step_description, full_page=True)

    def take_navigation_screenshot(self, url: str, state: str = "loaded") -> str:
        """
        Take screenshot after navigation.
        
        Args:
            url: URL that was navigated to
            state: State of the navigation (loaded, failed, etc.)
            
        Returns:
            Path to saved screenshot file
        """
        page_name = url.split('/')[-1] or 'home'
        step_description = f"navigation_{page_name}_{state}"
        
        return self.take_page_screenshot(step_description=step_description, full_page=True)

    def take_modal_screenshot(self, modal_type: str, action: str = "opened") -> str:
        """
        Take screenshot of modal dialogs.
        
        Args:
            modal_type: Type of modal (alert, confirm, prompt, custom)
            action: Action performed (opened, closed, submitted)
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"modal_{modal_type}_{action}"
        
        return self.take_page_screenshot(step_description=step_description)

    def take_loading_screenshot(self, loading_type: str) -> str:
        """
        Take screenshot during loading states.
        
        Args:
            loading_type: Type of loading (page_load, ajax, form_submit, etc.)
            
        Returns:
            Path to saved screenshot file
        """
        step_description = f"loading_{loading_type}"
        
        return self.take_page_screenshot(step_description=step_description)

    def take_comparison_screenshot(self, comparison_name: str, 
                                 baseline_path: str = None) -> Dict[str, Any]:
        """
        Take screenshot for comparison with baseline.
        
        Args:
            comparison_name: Name for the comparison
            baseline_path: Path to baseline image for comparison
            
        Returns:
            Dictionary with comparison results and file paths
        """
        try:
            # Take current screenshot
            current_path = self.take_page_screenshot(
                name=f"comparison_{comparison_name}",
                step_description=f"comparison_{comparison_name}",
                full_page=True
            )
            
            if not current_path:
                return {}
            
            # Compare with baseline if provided
            if baseline_path and os.path.exists(baseline_path):
                comparison_result = ScreenshotUtils.take_comparison_screenshot(
                    self.page, baseline_path, comparison_name
                )
                return comparison_result
            else:
                return {
                    'current_path': current_path,
                    'baseline_path': baseline_path,
                    'comparison_available': False
                }
                
        except Exception as e:
            logger.error(f"Failed to take comparison screenshot: {e}")
            return {}

    def get_screenshot_metadata(self, screenshot_path: str) -> Dict[str, Any]:
        """
        Get metadata for a screenshot.
        
        Args:
            screenshot_path: Path to the screenshot file
            
        Returns:
            Dictionary containing screenshot metadata
        """
        try:
            metadata = ScreenshotUtils.get_screenshot_metadata(screenshot_path)
            
            # Add page-specific metadata
            if self.page:
                metadata.update({
                    'page_url': self.page.url,
                    'page_title': self.page.title(),
                    'viewport_size': self.page.viewport_size,
                    'screenshot_count': self._screenshot_count
                })
            
            return metadata
            
        except Exception as e:
            logger.error(f"Failed to get screenshot metadata: {e}")
            return {}

    def create_screenshot_sequence(self, sequence_name: str, 
                                 screenshots: List[Dict[str, Any]]) -> List[str]:
        """
        Create a sequence of screenshots with consistent naming.
        
        Args:
            sequence_name: Name for the screenshot sequence
            screenshots: List of screenshot configurations
            
        Returns:
            List of screenshot file paths
        """
        screenshot_paths = []
        
        try:
            for i, screenshot_config in enumerate(screenshots):
                name = screenshot_config.get('name', f"{sequence_name}_step_{i+1}")
                step_description = screenshot_config.get('step_description', f"sequence_{sequence_name}_step_{i+1}")
                full_page = screenshot_config.get('full_page', False)
                
                screenshot_path = self.take_page_screenshot(
                    name=name,
                    step_description=step_description,
                    full_page=full_page
                )
                
                if screenshot_path:
                    screenshot_paths.append(screenshot_path)
                    
            logger.info(f"Screenshot sequence '{sequence_name}' created with {len(screenshot_paths)} screenshots")
            
        except Exception as e:
            logger.error(f"Failed to create screenshot sequence: {e}")
            
        return screenshot_paths

    def cleanup_screenshots(self, keep_latest: int = 10):
        """
        Clean up old screenshots, keeping only the latest ones.
        
        Args:
            keep_latest: Number of latest screenshots to keep
        """
        try:
            if self.test_instance and hasattr(self.test_instance, '_collected_screenshots'):
                screenshots = self.test_instance._collected_screenshots
                if len(screenshots) > keep_latest:
                    # Keep only the latest screenshots
                    screenshots_to_remove = screenshots[:-keep_latest]
                    for screenshot_path in screenshots_to_remove:
                        try:
                            if os.path.exists(screenshot_path):
                                os.remove(screenshot_path)
                        except Exception as e:
                            logger.warning(f"Failed to remove screenshot {screenshot_path}: {e}")
                    
                    # Update the collected screenshots list
                    self.test_instance._collected_screenshots = screenshots[-keep_latest:]
                    logger.info(f"Cleaned up {len(screenshots_to_remove)} old screenshots, kept {keep_latest} latest")
                    
        except Exception as e:
            logger.error(f"Failed to cleanup screenshots: {e}")


# Convenience function for creating page screenshot utils
def create_page_screenshot_utils(page: Page, test_instance=None) -> PageScreenshotUtils:
    """
    Create a PageScreenshotUtils instance.
    
    Args:
        page: Playwright Page instance
        test_instance: Test instance for collecting screenshots
        
    Returns:
        PageScreenshotUtils instance
    """
    return PageScreenshotUtils(page, test_instance)
