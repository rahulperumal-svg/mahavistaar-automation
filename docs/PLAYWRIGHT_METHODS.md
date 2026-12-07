# Playwright methods and framework usage

This document describes how **Playwright** is wired into this project: lifecycle management, configuration, the **Page Object** helpers on `PlaywrightBasePage`, and test utilities on `PlaywrightBaseTest`. For the full Playwright Python API, use the [official Playwright Python documentation](https://playwright.dev/python/docs/intro).

---

## 1. Architecture overview

| Layer | Module | Role |
|--------|--------|------|
| Browser lifecycle | `src/core/playwright_manager.py` | Starts `sync_playwright`, launches browser, creates context and page, thread-local current instances, cleanup |
| Async variant | `AsyncPlaywrightManager` in same file | `async_playwright` for async scenarios |
| Test base | `src/core/playwright_base_test.py` | Class/method setup: browser + context (often shared), **new page per test**, listeners, screenshots, navigation helpers |
| Page Object base | `src/core/playwright_base_page.py` | High-level actions (click, fill, waits) built on `Page` / `Locator` / `ElementHandle` |

Tests typically inherit `PlaywrightBaseTest`, pass `self.page` into page objects that extend `PlaywrightBasePage`, and call framework methods or raw `self.page.*` when needed.

---

## 2. Configuration (`config/config.yaml`)

Relevant keys:

- **`browser.*`**: `default` (chromium / firefox / webkit), `headless`, `viewport`, `ignore_https_errors`, `accept_downloads`, `user_agent`, `chromium.channel`, etc.
- **`playwright.*`**: `default_timeout`, `short_timeout`, `long_timeout`, `navigation_timeout`, `page_timeout`, `screenshot_on_failure`, etc.
- **`logging.console_logs`**, **`logging.network_logs`**: drive console and network event logging on pages created via `PlaywrightManager`.
- **`reporting.video_recording`**, **`reporting.video_dir`**: optional context video recording.

`PlaywrightBasePage` reads `playwright.default_timeout`, `short_timeout`, `long_timeout`, and navigation timeout into `self.page` defaults in `__init__`.

---

## 3. `PlaywrightManager` (sync)

Thread-local storage holds the current Playwright driver, browser, context, and page.

| Method | Description |
|--------|-------------|
| `get_browser(browser_name, headless, viewport, context_options, launch_options)` | `sync_playwright().start()`, then `chromium` / `firefox` / `webkit.launch(**opts)`. Maps `chrome` → `chromium`, `safari` → `webkit`, `edge` → `chromium`. |
| `get_context(browser, context_options)` | `browser.new_context(**opts)` — viewport, HTTPS ignore, downloads, optional video dir, etc. |
| `get_page(context)` | `context.new_page()`, then `_configure_page` (timeouts, viewport, console/pageerror listeners, optional request/response logs). |
| `get_current_browser()` / `get_current_context()` / `get_current_page()` | Thread-local accessors. |
| `close_page` / `close_context` / `close_browser` | Close specific or current instances; clears thread-local when matching. |
| `quit_playwright()` | Full teardown: page → context → browser → `playwright.stop()`. |
| `restart_browser(...)` | `quit_playwright` then browser + context + page again. |
| `is_browser_active()` | Uses `browser.is_connected()`. |
| `get_browser_info()` | Version, contexts count, optional current URL/title/viewport. |
| `install_browsers(browsers, with_deps)` | Invokes Playwright CLI `install` (used from `PlaywrightBaseTest.setup_class`). |

**Underlying Playwright types**: `playwright.sync_api.Browser`, `BrowserContext`, `Page`.

---

## 4. `AsyncPlaywrightManager`

| Method | Description |
|--------|-------------|
| `get_browser` | `await async_playwright().start()` + `launch`. |
| `get_context` | `await browser.new_context`. |
| `get_page` | `await context.new_page()` + async default timeouts. |

Reuse `PlaywrightManager._map_browser_name`, `_get_launch_options`, `_get_context_options` for consistent config.

---

## 5. `PlaywrightBaseTest` lifecycle and utilities

### 5.1 Lifecycle

- **`setup_class`**: Optional `install_browsers`, then one **browser** and **context** for the class (`_class_browser`, `_class_context`). Loads `SessionManager.load_session()` into context when available.
- **`setup_method`**: Reuses class browser/context when present; creates a **fresh `Page`** per test via `PlaywrightManager.get_page` and `_setup_page_listeners`.
- **`teardown_method`**: Closes **only the page** (browser/context stay open for the next test).
- **`teardown_class`**: Closes class context and browser.

### 5.2 Pytest markers (examples)

Handled in `_get_context_options_from_markers` and related helpers:

- `@pytest.mark.browser("firefox")` — browser override.
- `@pytest.mark.viewport(width=..., height=...)` — context viewport.
- `@pytest.mark.mobile("iPhone 12")` — built-in device presets (also Pixel 5, iPad).
- `@pytest.mark.geolocation`, `@pytest.mark.permissions`, `@pytest.mark.locale`.

### 5.3 Page events (test base)

`_setup_page_listeners` registers:

- `console` — filtered font noise.
- `pageerror`
- Optional `request` / `response` when `logging.network_logs` is true.
- `dialog` — default `_handle_dialog` → `dialog.accept()`.
- `download` — info log.

### 5.4 Methods on the test class (selection)

These operate on `self.page` / `self.context` directly (Playwright API where noted):

| Method | Playwright / notes |
|--------|-------------------|
| `navigate_to_url(url, wait_until, timeout, take_screenshot)` | `page.goto` |
| `navigate_to_environment_url(environment)` | Uses `ConfigManager.get_test_url` |
| `get_current_url` | `page.url` |
| `get_page_title` | `page.title()` |
| `reload_page` | `page.reload` |
| `take_screenshot` | `ScreenshotUtils.take_playwright_screenshot` |
| `wait_for_load_state` | `page.wait_for_load_state` |
| `execute_javascript` | `page.evaluate` |
| `get_browser_logs` | `page.evaluate` reading `window.consoleLogs` (app must populate) |
| `switch_to_new_page` | **`context.expect_page`** — use inside `with` around the action that opens a tab; note: the provided implementation uses an empty `with` body; trigger the navigation **inside** the `expect_page` block in your test for reliable popups. |
| `close_current_page` | `page.close()` |
| `get_all_pages` | `context.pages` |
| `save_session` | `SessionManager.save_session(context)` |

Assertion helpers: `assert_url_contains`, `assert_title_equals`, `assert_title_contains`, and additional helpers later in the same file.

---

## 6. `PlaywrightBasePage` method reference

Constructor: requires a `Page` (or uses `PlaywrightManager.get_current_page()`). Sets `page.set_default_timeout` and `set_default_navigation_timeout` from config.

### 6.1 Navigation

| Method | Wraps / behavior |
|--------|-------------------|
| `navigate_to(url, wait_until, timeout)` | `page.goto` — `wait_until`: `load`, `domcontentloaded`, `networkidle` |
| `reload_page` | `page.reload` |
| `go_back` / `go_forward` | `page.go_back` / `go_forward` |
| `get_current_url` | `page.url` |
| `get_page_title` | `page.title()` |

### 6.2 Locating elements

| Method | Wraps |
|--------|--------|
| `get_locator(selector)` | `page.locator(selector)` → **`Locator`** |
| `get_element(selector, timeout)` | `page.wait_for_selector` → **`ElementHandle`** |
| `get_elements(selector, timeout)` | `wait_for_selector` then `query_selector_all` |
| `is_element_visible` / `is_element_hidden` | `locator.wait_for(state=...)` |
| `is_element_enabled` / `is_element_checked` | `locator.is_enabled()` / `is_checked()` |

Selectors can be CSS, XPath (e.g. `xpath=...`), or Playwright text engines — see [Locators](https://playwright.dev/python/docs/locators).

### 6.3 Interactions

| Method | Wraps |
|--------|--------|
| `click(selector, timeout, force, button, click_count, delay)` | `locator.wait_for(state='attached')` then `locator.click` |
| `double_click` / `right_click` | `click` with `click_count=2` or `button='right'` |
| `hover` | `locator.hover` |
| `fill` | `locator.fill` (clears first) |
| `type_text` | `locator.type` with optional per-key `delay` |
| `press_key` | `locator.press` |
| `clear_field` | `fill(selector, "")` |
| `get_text` | `locator.text_content()` |
| `get_inner_text` | `locator.inner_text()` |
| `get_attribute` | `locator.get_attribute` |
| `get_property` | `ElementHandle.get_property` |

### 6.4 Selects and files

| Method | Wraps |
|--------|--------|
| `select_option` | `locator.select_option` by `value`, `label`, or `index` |
| `get_selected_options` | `page.evaluate` on `document.querySelector` — **selector must be valid inside `querySelector`** (avoid complex XPath here). |
| `upload_file` | `locator.set_input_files` |
| `download_file(trigger_selector)` | `page.expect_download` **with** `click(trigger_selector)`; saves under `downloads/{suggested_filename}` |

### 6.5 Waits

| Method | Wraps |
|--------|--------|
| `wait_for_element(selector, state, timeout)` | `locator.wait_for` — states: `attached`, `detached`, `visible`, `hidden` |
| `wait_for_text` | `wait_for_function` on element text / regex |
| `wait_for_url` | `page.wait_for_url` |
| `wait_for_load_state` | `page.wait_for_load_state` |

### 6.6 JavaScript and scrolling

| Method | Wraps |
|--------|--------|
| `execute_script(script, *args)` | `page.evaluate(script, args)` |
| `scroll_to_element` | `locator.scroll_into_view_if_needed` |
| `scroll_page` | `page.evaluate` window scroll |
| `evaluate_on_selector` | `element.evaluate(expression)` |

### 6.7 Frames and dialogs

| Method | Notes |
|--------|--------|
| `switch_to_frame(selector)` | Gets frame element, `content_frame()`, replaces `self.page` with **Frame** object (same surface as Page for many calls). |
| `switch_to_main_frame` | Restores `PlaywrightManager.get_current_page()` as `self.page`. |
| `handle_dialog` | Registers `page.on('dialog', ...)` for accept/dismiss/prompt text. |

### 6.8 Utilities

| Method | Wraps |
|--------|--------|
| `take_screenshot` | `ScreenshotUtils.take_playwright_screenshot` |
| `get_page_source` | `page.content()` |
| `get_viewport_size` / `set_viewport_size` | `page.viewport_size` / `set_viewport_size` |
| `get_element_count` | `query_selector_all` length |
| `wait_and_retry(action, max_attempts, wait_between)` | Retry loop with sleep |

---

## 7. When to use framework helpers vs raw Playwright

- Use **`PlaywrightBasePage`** for consistent timeouts, logging, and failure screenshots on common actions.
- Use **`self.page` / `self.context`** in tests or page objects for APIs not wrapped here: **routing** (`page.route`), **tracing**, **HAR**, **accessibility**, **clock** mocking, **`expect_*` assertions** from `playwright.sync_api.expect`, multi-tab flows, etc.

---

## 8. Install and run

```bash
pip install -r requirements.txt
playwright install --with-deps chromium
```

CI and local runs should set `PYTHONPATH` so `src` is importable (see project CI and test invocations).

---

## 9. Related documentation

- `docs/UPDATED_ARCHITECTURE.md` — broader framework architecture including reporting and Playwright migration notes.
- Source: `src/core/playwright_manager.py`, `src/core/playwright_base_test.py`, `src/core/playwright_base_page.py`.
