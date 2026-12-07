# Screenshot Integration Guide

This guide explains how to use the enhanced screenshot functionality in the Python Automation Framework to capture and display screenshots in HTML reports.

## Overview

The framework now provides comprehensive screenshot capabilities that automatically capture screenshots at key test steps and integrate them seamlessly into HTML reports. Screenshots are displayed in an enhanced gallery format with step descriptions and metadata.

## Features

- **Automatic Screenshot Capture**: Screenshots are automatically taken at navigation, actions, assertions, and errors
- **Enhanced HTML Reports**: Screenshots are displayed in a beautiful gallery format with step descriptions
- **Page Object Integration**: Screenshots can be captured directly from page objects
- **Metadata Tracking**: Each screenshot includes metadata like page URL, title, and viewport size
- **Step Descriptions**: Screenshots are labeled with meaningful step descriptions for better debugging
- **Full Page Support**: Option to capture full page screenshots or viewport-only screenshots

## Basic Usage

### 1. Automatic Screenshots in Tests

The framework automatically captures screenshots when you use the enhanced methods:

```python
def test_login_flow(self):
    # Navigate to page (screenshot taken automatically)
    self.login_page.navigate_to_login_page()
    
    # Take screenshot with step description
    self.take_screenshot(step_description="before_login_attempt")
    
    # Perform login (screenshot taken automatically on assertion)
    self.login_page.enter_phone_number("1234567890")
    self.assert_element_visible("#phone-input")  # Screenshot taken automatically
    
    # Take screenshot after action
    self.take_screenshot_on_action("phone_number_entered", "#phone-input")
```

### 2. Enhanced Screenshot Methods

The `PlaywrightBaseTest` class provides several enhanced screenshot methods:

```python
# Basic screenshot with step description
self.take_screenshot(step_description="custom_step", full_page=True)

# Screenshot after navigation
self.take_screenshot_on_navigation("https://example.com", "login_page_loaded")

# Screenshot after action
self.take_screenshot_on_action("button_clicked", "#submit-button")

# Screenshot for assertion
self.take_screenshot_on_assertion("element_visible", passed=True)

# Screenshot on error
self.take_screenshot_on_error("login_failed")
```

### 3. Page Object Screenshots

Page objects can now capture screenshots directly:

```python
class LoginPage(PlaywrightBasePage):
    def __init__(self, page, test_instance=None):
        super().__init__(page)
        self.test_instance = test_instance
        if page:
            self.screenshot_utils = PageScreenshotUtils(page, test_instance)
    
    def enter_credentials(self, username, password):
        # Take screenshot before action
        self.screenshot_utils.take_before_action_screenshot("enter_credentials")
        
        # Perform action
        self.fill_username(username)
        self.fill_password(password)
        
        # Take screenshot after action
        self.screenshot_utils.take_after_action_screenshot("credentials_entered")
```

## HTML Report Integration

### Screenshot Gallery

Screenshots are automatically displayed in the HTML report with:

- **Thumbnail Preview**: Small preview images in the report table
- **Step Descriptions**: Meaningful labels for each screenshot
- **Click to Enlarge**: Click any thumbnail to view full-size screenshot
- **Step Numbers**: Sequential numbering of test steps
- **Enhanced Styling**: Professional gallery layout with borders and backgrounds

### Report Table Columns

The HTML report includes a "Screenshots" column that shows:

- Number of screenshots captured
- Thumbnail previews
- Step descriptions
- Clickable links to full-size images

## Configuration

### Screenshot Settings

Configure screenshot behavior in `config/config.yaml`:

```yaml
screenshot:
  on_all_tests: true          # Take screenshots for all tests
  on_failure: true            # Take screenshots on test failure
  on_success: true            # Take screenshots on test success
  full_page: false            # Default to viewport-only screenshots
  directory: "reports/screenshots"  # Screenshot storage directory

playwright:
  screenshot_on_failure: true  # Take screenshots on Playwright failures
```

### Pytest Configuration

The framework uses `pytest-html` for report generation. Ensure it's installed:

```bash
pip install pytest-html
```

## Advanced Usage

### 1. Screenshot Sequences

Create sequences of screenshots for complex workflows:

```python
def test_complex_workflow(self):
    sequence_config = [
        {"step_description": "initial_state", "full_page": True},
        {"step_description": "after_form_fill", "full_page": False},
        {"step_description": "after_submission", "full_page": True}
    ]
    
    screenshot_paths = self.screenshot_utils.create_screenshot_sequence(
        "complex_workflow", sequence_config
    )
```

### 2. Element Screenshots

Capture screenshots of specific elements:

```python
# Capture specific element
element = self.page.locator("#login-form")
self.screenshot_utils.take_element_screenshot(
    element, step_description="login_form_visible"
)
```

### 3. Comparison Screenshots

Compare current state with baseline images:

```python
comparison_result = self.screenshot_utils.take_comparison_screenshot(
    "login_page", "baselines/login_page_baseline.png"
)

if comparison_result.get('similarity_percentage', 100) < 95:
    logger.warning("Significant visual differences detected")
```

### 4. Form State Screenshots

Capture forms in different states:

```python
# Empty form
self.screenshot_utils.take_form_screenshot("login_form", "empty")

# Filled form
self.login_page.fill_form(username, password)
self.screenshot_utils.take_form_screenshot("login_form", "filled")

# After submission
self.login_page.submit_form()
self.screenshot_utils.take_form_screenshot("login_form", "submitted")
```

## Best Practices

### 1. Meaningful Step Descriptions

Use descriptive step descriptions for better debugging:

```python
# Good
self.take_screenshot(step_description="before_login_attempt")
self.take_screenshot(step_description="after_otp_verification")

# Avoid
self.take_screenshot(step_description="step1")
self.take_screenshot(step_description="test")
```

### 2. Strategic Screenshot Placement

Take screenshots at key decision points:

```python
def test_login_flow(self):
    # Before starting
    self.take_screenshot(step_description="test_start")
    
    # After navigation
    self.login_page.navigate_to_login_page()  # Automatic screenshot
    
    # Before critical actions
    self.take_screenshot(step_description="before_form_submission")
    
    # After actions
    self.login_page.submit_form()
    self.take_screenshot(step_description="after_form_submission")
    
    # On assertions
    self.assert_element_visible("#success-message")  # Automatic screenshot
```

### 3. Error Handling

Always capture screenshots on errors:

```python
try:
    self.login_page.perform_login()
except Exception as e:
    self.take_screenshot_on_error("login_failed")
    raise
```

### 4. Performance Considerations

- Use viewport-only screenshots for faster capture
- Use full-page screenshots only when necessary
- Clean up old screenshots periodically

## Troubleshooting

### Screenshots Not Appearing in Reports

1. Check that `pytest-html` is installed
2. Verify screenshot directory exists and is writable
3. Check that test instance is passed to page objects
4. Ensure screenshots are being collected in `_collected_screenshots`

### Screenshot Quality Issues

1. Use full-page screenshots for complete page capture
2. Wait for page load before taking screenshots
3. Use appropriate viewport sizes for consistent results

### Performance Issues

1. Reduce screenshot frequency for long-running tests
2. Use viewport-only screenshots instead of full-page
3. Clean up old screenshots regularly

## Example Test

Here's a complete example showing screenshot integration:

```python
class TestLoginFlow(PlaywrightBaseTest):
    def setup_method(self, method):
        super().setup_method(method)
        self.login_page = LoginPage(self.page, self)
    
    def test_complete_login_flow(self):
        """Test complete login flow with screenshots."""
        
        # Navigate (screenshot taken automatically)
        self.login_page.navigate_to_login_page()
        
        # Take screenshot before login attempt
        self.take_screenshot(step_description="before_login_attempt")
        
        try:
            # Perform login
            self.login_page.enter_phone_number("1234567890")
            self.take_screenshot(step_description="phone_entered")
            
            self.login_page.agree_to_terms()
            self.take_screenshot(step_description="terms_accepted")
            
            self.login_page.click_send_otp()
            self.take_screenshot(step_description="otp_sent")
            
            # Verify OTP page loaded
            self.assert_element_visible("#otp-input")  # Screenshot taken automatically
            
            self.login_page.enter_otp("1234")
            self.take_screenshot(step_description="otp_entered")
            
            self.login_page.verify_otp()
            self.take_screenshot(step_description="otp_verified")
            
            # Verify success
            self.assert_element_visible("#success-message")  # Screenshot taken automatically
            
        except Exception as e:
            self.take_screenshot_on_error("login_flow_failed")
            raise
```

This will generate an HTML report with a beautiful screenshot gallery showing each step of the login process, making it easy to debug any issues that occur during test execution.
