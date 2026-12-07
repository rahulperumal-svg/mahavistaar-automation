"""
Screenshot Utilities for Test Automation Framework

This module provides utilities for capturing, saving, and managing screenshots
during test execution with support for different formats and naming conventions.
"""

import os
import time
from datetime import datetime
from pathlib import Path
from typing import Optional
from selenium.webdriver.remote.webdriver import WebDriver
from PIL import Image, ImageDraw, ImageFont
from loguru import logger
from src.core.config_manager import ConfigManager


class ScreenshotUtils:
    """
    Utility class for handling screenshot operations during test execution.

    This class provides methods for capturing screenshots, saving them with
    proper naming conventions, and adding annotations or metadata.
    """

    @staticmethod
    def take_screenshot(driver: WebDriver, name: str = None, add_timestamp: bool = True) -> str:
        """
        Take screenshot of current browser state.

        Args:
            driver: WebDriver instance
            name: Custom name for screenshot (timestamp will be added)
            add_timestamp: Whether to add timestamp to filename

        Returns:
            Path to saved screenshot file

        Raises:
            Exception: If screenshot capture fails
        """
        try:
            # Create screenshot directory if it doesn't exist
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            screenshot_dir.mkdir(parents=True, exist_ok=True)

            # Generate filename
            filename = ScreenshotUtils._generate_filename(name, add_timestamp)
            filepath = screenshot_dir / filename

            # Take screenshot
            if driver.save_screenshot(str(filepath)):
                logger.info(f"Screenshot saved: {filepath}")
                return str(filepath)
            else:
                logger.error("Failed to save screenshot")
                raise Exception("Screenshot save operation failed")

        except Exception as e:
            logger.error(f"Error taking screenshot: {str(e)}")
            raise

    @staticmethod
    def take_element_screenshot(driver: WebDriver, element, name: str = None,
                               add_timestamp: bool = True) -> str:
        """
        Take screenshot of specific element.

        Args:
            driver: WebDriver instance
            element: WebElement to capture
            name: Custom name for screenshot
            add_timestamp: Whether to add timestamp to filename

        Returns:
            Path to saved screenshot file
        """
        try:
            # Create screenshot directory if it doesn't exist
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            screenshot_dir.mkdir(parents=True, exist_ok=True)

            # Generate filename
            filename = ScreenshotUtils._generate_filename(name or "element", add_timestamp)
            filepath = screenshot_dir / filename

            # Take element screenshot (Selenium 4+ feature)
            if hasattr(element, 'screenshot'):
                element.screenshot(str(filepath))
                logger.info(f"Element screenshot saved: {filepath}")
                return str(filepath)
            else:
                # Fallback: take full screenshot and crop to element
                return ScreenshotUtils._take_cropped_screenshot(driver, element, filepath)

        except Exception as e:
            logger.error(f"Error taking element screenshot: {str(e)}")
            # Fallback to full screenshot
            return ScreenshotUtils.take_screenshot(driver, name, add_timestamp)

    @staticmethod
    def take_full_page_screenshot(driver: WebDriver, name: str = None,
                                 add_timestamp: bool = True) -> str:
        """
        Take screenshot of entire page including parts not visible in viewport.

        Args:
            driver: WebDriver instance
            name: Custom name for screenshot
            add_timestamp: Whether to add timestamp to filename

        Returns:
            Path to saved screenshot file
        """
        try:
            # Create screenshot directory
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            screenshot_dir.mkdir(parents=True, exist_ok=True)

            # Generate filename
            filename = ScreenshotUtils._generate_filename(name or "fullpage", add_timestamp)
            filepath = screenshot_dir / filename

            # Get page dimensions
            page_width = driver.execute_script("return document.body.scrollWidth")
            page_height = driver.execute_script("return document.body.scrollHeight")
            viewport_height = driver.execute_script("return window.innerHeight")

            # Set window size to capture full page
            original_size = driver.get_window_size()
            driver.set_window_size(page_width, page_height)

            # Take screenshot
            driver.save_screenshot(str(filepath))

            # Restore original window size
            driver.set_window_size(original_size['width'], original_size['height'])

            logger.info(f"Full page screenshot saved: {filepath}")
            return str(filepath)

        except Exception as e:
            logger.error(f"Error taking full page screenshot: {str(e)}")
            # Fallback to regular screenshot
            return ScreenshotUtils.take_screenshot(driver, name, add_timestamp)

    @staticmethod
    def take_annotated_screenshot(driver: WebDriver, annotations: list = None,
                                 name: str = None, add_timestamp: bool = True) -> str:
        """
        Take screenshot with annotations (text, shapes, highlights).

        Args:
            driver: WebDriver instance
            annotations: List of annotation dictionaries
            name: Custom name for screenshot
            add_timestamp: Whether to add timestamp to filename

        Returns:
            Path to saved screenshot file
        """
        try:
            # Take regular screenshot first
            temp_path = ScreenshotUtils.take_screenshot(driver, f"temp_{name or 'annotated'}",
                                                       add_timestamp=False)

            # Create annotated version
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            filename = ScreenshotUtils._generate_filename(name or "annotated", add_timestamp)
            final_path = screenshot_dir / filename

            # Add annotations using PIL
            image = Image.open(temp_path)
            draw = ImageDraw.Draw(image)

            # Apply annotations if provided
            if annotations:
                ScreenshotUtils._apply_annotations(draw, annotations)

            # Save annotated image
            image.save(str(final_path))

            # Clean up temporary file
            os.remove(temp_path)

            logger.info(f"Annotated screenshot saved: {final_path}")
            return str(final_path)

        except Exception as e:
            logger.error(f"Error taking annotated screenshot: {str(e)}")
            return ScreenshotUtils.take_screenshot(driver, name, add_timestamp)

    @staticmethod
    def take_comparison_screenshot(driver: WebDriver, baseline_path: str,
                                  name: str = None, add_timestamp: bool = True) -> dict:
        """
        Take screenshot and compare with baseline image.

        Args:
            driver: WebDriver instance
            baseline_path: Path to baseline image
            name: Custom name for screenshot
            add_timestamp: Whether to add timestamp to filename

        Returns:
            Dictionary with comparison results and file paths
        """
        try:
            # Take current screenshot
            current_path = ScreenshotUtils.take_screenshot(driver, name, add_timestamp)

            # Compare with baseline if it exists
            if os.path.exists(baseline_path):
                diff_path = ScreenshotUtils._create_diff_image(baseline_path, current_path, name)
                similarity = ScreenshotUtils._calculate_similarity(baseline_path, current_path)

                return {
                    'baseline_path': baseline_path,
                    'current_path': current_path,
                    'diff_path': diff_path,
                    'similarity_percentage': similarity,
                    'is_identical': similarity > 99.0
                }
            else:
                logger.warning(f"Baseline image not found: {baseline_path}")
                return {
                    'baseline_path': None,
                    'current_path': current_path,
                    'diff_path': None,
                    'similarity_percentage': None,
                    'is_identical': None
                }

        except Exception as e:
            logger.error(f"Error in comparison screenshot: {str(e)}")
            return {}

    @staticmethod
    def _get_screenshot_directory() -> Path:
        """Get screenshot directory path from configuration."""
        screenshot_dir = ConfigManager.get_screenshot_dir()
        return Path(screenshot_dir)

    @staticmethod
    def _generate_filename(name: str, add_timestamp: bool) -> str:
        """
        Generate screenshot filename with optional timestamp.

        Args:
            name: Base name for file
            add_timestamp: Whether to add timestamp

        Returns:
            Generated filename with .png extension
        """
        if not name:
            name = "screenshot"

        # Clean name - remove invalid characters
        name = "".join(c for c in name if c.isalnum() or c in (' ', '-', '_')).rstrip()
        name = name.replace(' ', '_')

        if add_timestamp:
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            filename = f"{name}_{timestamp}.png"
        else:
            filename = f"{name}.png"

        return filename

    @staticmethod
    def _take_cropped_screenshot(driver: WebDriver, element, filepath: Path) -> str:
        """Take full screenshot and crop to element bounds."""
        try:
            # Take full screenshot
            temp_path = filepath.parent / f"temp_{filepath.name}"
            driver.save_screenshot(str(temp_path))

            # Get element location and size
            location = element.location
            size = element.size

            # Open image and crop
            image = Image.open(temp_path)
            left = location['x']
            top = location['y']
            right = left + size['width']
            bottom = top + size['height']

            cropped_image = image.crop((left, top, right, bottom))
            cropped_image.save(str(filepath))

            # Clean up temporary file
            os.remove(temp_path)

            logger.info(f"Cropped element screenshot saved: {filepath}")
            return str(filepath)

        except Exception as e:
            logger.error(f"Error taking cropped screenshot: {str(e)}")
            raise

    @staticmethod
    def _apply_annotations(draw: ImageDraw.Draw, annotations: list):
        """Apply annotations to image using PIL Draw."""
        try:
            for annotation in annotations:
                annotation_type = annotation.get('type', 'text')

                if annotation_type == 'text':
                    ScreenshotUtils._add_text_annotation(draw, annotation)
                elif annotation_type == 'rectangle':
                    ScreenshotUtils._add_rectangle_annotation(draw, annotation)
                elif annotation_type == 'circle':
                    ScreenshotUtils._add_circle_annotation(draw, annotation)
                elif annotation_type == 'arrow':
                    ScreenshotUtils._add_arrow_annotation(draw, annotation)

        except Exception as e:
            logger.error(f"Error applying annotations: {str(e)}")

    @staticmethod
    def _add_text_annotation(draw: ImageDraw.Draw, annotation: dict):
        """Add text annotation to image."""
        x = annotation.get('x', 10)
        y = annotation.get('y', 10)
        text = annotation.get('text', 'Annotation')
        color = annotation.get('color', 'red')
        font_size = annotation.get('font_size', 20)

        try:
            # Try to use a better font if available
            font = ImageFont.truetype("arial.ttf", font_size)
        except:
            font = ImageFont.load_default()

        draw.text((x, y), text, fill=color, font=font)

    @staticmethod
    def _add_rectangle_annotation(draw: ImageDraw.Draw, annotation: dict):
        """Add rectangle annotation to image."""
        x1 = annotation.get('x1', 0)
        y1 = annotation.get('y1', 0)
        x2 = annotation.get('x2', 100)
        y2 = annotation.get('y2', 100)
        color = annotation.get('color', 'red')
        width = annotation.get('width', 2)

        draw.rectangle([x1, y1, x2, y2], outline=color, width=width)

    @staticmethod
    def _add_circle_annotation(draw: ImageDraw.Draw, annotation: dict):
        """Add circle annotation to image."""
        x = annotation.get('x', 50)
        y = annotation.get('y', 50)
        radius = annotation.get('radius', 25)
        color = annotation.get('color', 'red')
        width = annotation.get('width', 2)

        draw.ellipse([x-radius, y-radius, x+radius, y+radius], outline=color, width=width)

    @staticmethod
    def _add_arrow_annotation(draw: ImageDraw.Draw, annotation: dict):
        """Add arrow annotation to image."""
        x1 = annotation.get('x1', 0)
        y1 = annotation.get('y1', 0)
        x2 = annotation.get('x2', 100)
        y2 = annotation.get('y2', 100)
        color = annotation.get('color', 'red')
        width = annotation.get('width', 2)

        # Draw line
        draw.line([x1, y1, x2, y2], fill=color, width=width)

        # Draw arrowhead (simplified)
        arrow_length = 10
        import math
        angle = math.atan2(y2 - y1, x2 - x1)

        # Calculate arrowhead points
        arrow_x1 = x2 - arrow_length * math.cos(angle - math.pi/6)
        arrow_y1 = y2 - arrow_length * math.sin(angle - math.pi/6)
        arrow_x2 = x2 - arrow_length * math.cos(angle + math.pi/6)
        arrow_y2 = y2 - arrow_length * math.sin(angle + math.pi/6)

        draw.line([x2, y2, arrow_x1, arrow_y1], fill=color, width=width)
        draw.line([x2, y2, arrow_x2, arrow_y2], fill=color, width=width)

    @staticmethod
    def _create_diff_image(baseline_path: str, current_path: str, name: str = None) -> str:
        """Create difference image between baseline and current screenshot."""
        try:
            from PIL import ImageChops

            baseline_img = Image.open(baseline_path)
            current_img = Image.open(current_path)

            # Ensure images are same size
            if baseline_img.size != current_img.size:
                current_img = current_img.resize(baseline_img.size)

            # Create difference image
            diff_img = ImageChops.difference(baseline_img, current_img)

            # Save difference image
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            diff_filename = ScreenshotUtils._generate_filename(f"diff_{name or 'comparison'}", True)
            diff_path = screenshot_dir / diff_filename

            diff_img.save(str(diff_path))
            logger.info(f"Difference image saved: {diff_path}")

            return str(diff_path)

        except Exception as e:
            logger.error(f"Error creating difference image: {str(e)}")
            return ""

    @staticmethod
    def _calculate_similarity(baseline_path: str, current_path: str) -> float:
        """Calculate similarity percentage between two images."""
        try:
            from PIL import ImageChops, ImageStat

            baseline_img = Image.open(baseline_path)
            current_img = Image.open(current_path)

            # Ensure images are same size
            if baseline_img.size != current_img.size:
                current_img = current_img.resize(baseline_img.size)

            # Calculate difference
            diff_img = ImageChops.difference(baseline_img, current_img)
            stat = ImageStat.Stat(diff_img)

            # Calculate similarity (lower difference means higher similarity)
            # This is a simplified calculation
            total_diff = sum(stat.mean)
            max_diff = 255 * 3  # RGB max difference per pixel
            similarity = 100 - (total_diff / max_diff * 100)

            return max(0, min(100, similarity))

        except Exception as e:
            logger.error(f"Error calculating similarity: {str(e)}")
            return 0.0

    @staticmethod
    def cleanup_old_screenshots(days_old: int = 7):
        """
        Clean up screenshots older than specified days.

        Args:
            days_old: Number of days to keep screenshots
        """
        try:
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            if not screenshot_dir.exists():
                return

            cutoff_time = time.time() - (days_old * 24 * 60 * 60)
            deleted_count = 0

            for file_path in screenshot_dir.glob("*.png"):
                if file_path.stat().st_mtime < cutoff_time:
                    file_path.unlink()
                    deleted_count += 1

            logger.info(f"Cleaned up {deleted_count} old screenshots (older than {days_old} days)")

        except Exception as e:
            logger.error(f"Error cleaning up screenshots: {str(e)}")

    @staticmethod
    def take_playwright_screenshot(page, name: str = None, full_page: bool = False) -> str:
        """
        Take screenshot using Playwright page.
        
        Args:
            page: Playwright Page instance
            name: Custom name for screenshot
            full_page: Whether to capture full page
            
        Returns:
            Path to saved screenshot
        """
        try:
            # Create screenshot directory if it doesn't exist
            screenshot_dir = ScreenshotUtils._get_screenshot_directory()
            screenshot_dir.mkdir(parents=True, exist_ok=True)
            
            # Generate filename
            filename = ScreenshotUtils._generate_filename(name, True)
            filepath = screenshot_dir / filename
            
            # Take screenshot
            page.screenshot(path=str(filepath), full_page=full_page)
            logger.info(f"Playwright screenshot saved: {filepath}")
            return str(filepath)
            
        except Exception as e:
            logger.error(f"Error taking Playwright screenshot: {str(e)}")
            raise

    @staticmethod
    def get_screenshot_metadata(screenshot_path: str) -> dict:
        """
        Get metadata information about a screenshot.

        Args:
            screenshot_path: Path to screenshot file

        Returns:
            Dictionary containing metadata
        """
        try:
            file_path = Path(screenshot_path)
            if not file_path.exists():
                return {}

            stat = file_path.stat()
            image = Image.open(file_path)

            return {
                'filename': file_path.name,
                'file_size': stat.st_size,
                'created_time': datetime.fromtimestamp(stat.st_ctime),
                'modified_time': datetime.fromtimestamp(stat.st_mtime),
                'image_size': image.size,
                'image_mode': image.mode,
                'image_format': image.format
            }

        except Exception as e:
            logger.error(f"Error getting screenshot metadata: {str(e)}")
            return {}