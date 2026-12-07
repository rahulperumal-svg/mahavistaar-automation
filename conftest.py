"""
Pytest configuration and hooks for the test automation framework.

This module provides pytest hooks for:
- screenshot attachment
- HTML reporting
- MahaVistaar result collection
- Excel report generation
- Slack/email notifications
- test failure logging
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from loguru import logger

from src.core.config_manager import ConfigManager
from src.utils.screenshot_utils import ScreenshotUtils
from src.utils.mh_tts import check_tts


# ============================================================
# GLOBALS
# ============================================================

_failures_log = Path("logs/test_failures.log")

# Screenshot paths stored by pytest nodeid.
# Example:
# {
#     "src/tests/test_x.py::test_case": [
#         "C:/.../screenshot.png"
#     ]
# }
_screenshot_paths = {}


# ============================================================
# FAILURE LOGGING
# ============================================================

def _log_failure(nodeid: str, error_repr: str) -> None:
    """Append a failed test's error details to logs/test_failures.log."""

    _failures_log.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    separator = "=" * 70

    entry = (
        f"\n{separator}\n"
        f"[{timestamp}] FAILED: {nodeid}\n"
        f"{separator}\n"
        f"{error_repr}\n"
    )

    with open(
        _failures_log,
        "a",
        encoding="utf-8"
    ) as fh:
        fh.write(entry)

    logger.error(
        "TEST FAILED: {}\n{}",
        nodeid,
        error_repr
    )


# ============================================================
# SCREENSHOT CONFIGURATION
# ============================================================

def _screenshot_mode() -> str:
    """
    Controls when automatic screenshots are taken.

    all  -> screenshot every test
    fail -> screenshot only failed tests
    off  -> disable automatic screenshots

    Default is ALL so every test case gets a screenshot.
    """

    return os.getenv(
        "SCREENSHOT_MODE",
        "all"
    ).strip().lower()


def _slug(value: str) -> str:
    """Convert test name into a safe filename."""

    value = (value or "").strip()

    output = []

    for char in value:

        if char.isalnum() or char in {
            "_",
            "-",
            "."
        }:
            output.append(char)

        elif char in {
            " ",
            ":",
            "/",
            "[",
            "]",
            "(",
            ")",
            ","
        }:
            output.append("_")

    return "".join(output)[:180] or "test"


def _auto_screenshot(
    item,
    status: str
) -> list[str]:
    """
    Take one automatic screenshot for the test.

    Supports:
    - Playwright page
    - Selenium driver
    """

    mode = _screenshot_mode()

    # Screenshots disabled.
    if mode in {
        "off",
        "false",
        "0",
        "no"
    }:
        return []

    # If mode is FAIL, don't screenshot passed tests.
    if (
        mode != "all"
        and status != "FAILED"
    ):
        return []

    if not hasattr(
        item,
        "instance"
    ):
        return []

    test_instance = item.instance

    screenshot_name = _slug(
        f"{item.name}_{status.lower()}"
    )

    screenshot_paths = []

    try:

        # ----------------------------------------------------
        # PLAYWRIGHT
        # ----------------------------------------------------

        if (
            hasattr(test_instance, "page")
            and test_instance.page
        ):

            path = ScreenshotUtils.take_playwright_screenshot(
                test_instance.page,
                screenshot_name
            )

            screenshot_paths.append(
                os.path.abspath(path)
            )

            logger.info(
                f"Playwright screenshot created: {path}"
            )

        # ----------------------------------------------------
        # SELENIUM
        # ----------------------------------------------------

        elif (
            hasattr(test_instance, "driver")
            and test_instance.driver
        ):

            path = ScreenshotUtils.take_screenshot(
                test_instance.driver,
                screenshot_name
            )

            screenshot_paths.append(
                os.path.abspath(path)
            )

            logger.info(
                f"Selenium screenshot created: {path}"
            )

    except Exception as exc:

        logger.warning(
            f"Automatic screenshot failed "
            f"for {item.name}: {exc}"
        )

    return screenshot_paths


# ============================================================
# COLLECT SCREENSHOTS
# ============================================================

def _collect_all_screenshots(
    test_instance,
    test_name
):
    """
    Collect screenshots already created during the test.

    If the test itself has _collected_screenshots,
    use those.

    Otherwise look inside the configured screenshot directory.
    """

    screenshot_paths = []

    try:

        # ----------------------------------------------------
        # SCREENSHOTS REGISTERED BY TEST INSTANCE
        # ----------------------------------------------------

        if (
            hasattr(
                test_instance,
                "_collected_screenshots"
            )
            and test_instance._collected_screenshots
        ):

            screenshot_paths = (
                test_instance
                ._collected_screenshots
                .copy()
            )

            logger.info(
                f"Found {len(screenshot_paths)} "
                f"screenshots from test instance"
            )

        else:

            # ------------------------------------------------
            # FALLBACK: SCREENSHOT DIRECTORY
            # ------------------------------------------------

            screenshot_dir = (
                ScreenshotUtils
                ._get_screenshot_directory()
            )

            if screenshot_dir.exists():

                screenshot_files = []

                for screenshot_file in screenshot_dir.glob(
                    "*.png"
                ):

                    absolute_path = os.path.abspath(
                        str(screenshot_file)
                    )

                    screenshot_files.append(
                        (
                            absolute_path,
                            os.path.getmtime(
                                absolute_path
                            )
                        )
                    )

                # Newest first.
                screenshot_files.sort(
                    key=lambda x: x[1],
                    reverse=True
                )

                # Keep a maximum of 10.
                screenshot_paths = [
                    path
                    for path, _ in screenshot_files[:10]
                ]

                logger.info(
                    f"Found {len(screenshot_paths)} "
                    f"recent screenshots"
                )

        # ----------------------------------------------------
        # NORMALIZE TO ABSOLUTE PATHS
        # ----------------------------------------------------

        absolute_screenshot_paths = []

        for path in screenshot_paths:

            try:

                if os.path.isabs(path):

                    absolute_screenshot_paths.append(
                        path
                    )

                else:

                    absolute_screenshot_paths.append(
                        os.path.abspath(path)
                    )

            except Exception:

                absolute_screenshot_paths.append(
                    path
                )

        # ----------------------------------------------------
        # CHRONOLOGICAL ORDER
        # ----------------------------------------------------

        def modification_time(path):

            try:
                return os.path.getmtime(path)

            except Exception:
                return 0

        absolute_screenshot_paths.sort(
            key=modification_time
        )

        logger.info(
            f"Collected "
            f"{len(absolute_screenshot_paths)} "
            f"screenshots for test "
            f"{test_name}"
        )

        for index, path in enumerate(
            absolute_screenshot_paths,
            start=1
        ):

            logger.info(
                f"  Screenshot {index}: "
                f"{os.path.basename(path)}"
            )

        return absolute_screenshot_paths

    except Exception as exc:

        logger.warning(
            f"Error collecting screenshots: {exc}"
        )

        return screenshot_paths


# ============================================================
# PYTEST CONFIGURATION
# ============================================================

def pytest_configure(config):
    """
    Configure pytest with framework-specific settings.
    """

    logger.info(
        "Configuring pytest for "
        "test automation framework"
    )

    test_env = os.getenv(
        "TEST_ENVIRONMENT",
        ConfigManager.get(
            "environment.default",
            "dev"
        )
    )

    browser = os.getenv(
        "BROWSER",
        ConfigManager.get(
            "browser.default",
            "chromium"
        )
    )

    headless = (
        os.getenv(
            "HEADLESS",
            "false"
        ).lower()
        == "true"
    )

    config.test_environment = test_env
    config.browser = browser
    config.headless = headless

    logger.info(
        f"Test environment: {test_env}"
    )

    logger.info(
        f"Browser: {browser}"
    )

    logger.info(
        f"Headless: {headless}"
    )


# ============================================================
# TEST REPORT HOOK
# ============================================================

@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_makereport(
    item,
    call
):
    """
    Main pytest test-report hook.

    Responsibilities:
    - capture PASS/FAIL status
    - store pytest report on item
    - collect question/response
    - collect screenshots
    - store screenshot paths
    - add results to ALL_RESULTS
    """

    outcome = yield

    report = outcome.get_result()

    # Store report on item.
    # This is useful later for session statistics.
    setattr(
        item,
        f"rep_{report.when}",
        report
    )

    logger.info(
        f"pytest_runtest_makereport called: "
        f"{item.name}, "
        f"phase: {report.when}"
    )

    if report.when != "call" and not (report.when == "setup" and (report.failed or report.skipped)):
        return

    test_instance = getattr(item, "instance", None)
    callspec = getattr(item, "callspec", None)
    case = callspec.params.get("case") if callspec else None
    question = getattr(test_instance, "last_question", "")
    response = getattr(test_instance, "last_response", "")
    expected = getattr(test_instance, "report_expected", getattr(case, "expected", ""))
    language = getattr(test_instance, "report_language", "")

    tts_status = "N/A"
    tts_evidence = ""
    if os.getenv("MH_CHECK_TTS") == "1" and response:
        tts_status, tts_evidence = check_tts(test_instance.page)
        report.sections.append(("TTS check", f"{tts_status}. {tts_evidence}"))
        if report.passed and tts_status == "Fail" and getattr(test_instance, "tts_affects_result", True):
            report.outcome = "failed"
            report.longrepr = f"TTS failed. {tts_evidence}"

    if report.when == "call" and not report.skipped:
        if question and response and not getattr(test_instance, "ai_verdict", ""):
            from src.utils.ai_judge import evaluate

            try:
                judgment = evaluate(question, response, expected, (language or "en").lower())
            except Exception as error:
                judgment = {
                    "verdict": "Not Evaluated",
                    "reason": f"The judge request failed ({type(error).__name__}).",
                }
            test_instance.ai_verdict = judgment["verdict"]
            test_instance.ai_reason = judgment["reason"]
            test_instance.ai_model = judgment.get("model", "")

        verdict = getattr(test_instance, "ai_verdict", "")
        reason = getattr(test_instance, "ai_reason", "")
        if verdict:
            report.sections.append(("AI judge", f"{verdict}. {reason}"))
        if report.passed and verdict == "Fail":
            report.outcome = "failed"
            report.longrepr = f"AI judge failed. {reason}"

    test_status = (
        "FAILED"
        if report.failed
        else "PASSED"
    )

    logger.info(
        f"Test {item.name} "
        f"{test_status}, "
        f"processing results"
    )

    # ========================================================
    # FAILURE LOG
    # ========================================================

    if report.failed:

        try:

            error_repr = str(
                report.longrepr
            )

        except Exception:

            error_repr = "Unknown test failure"

        _log_failure(
            item.nodeid,
            error_repr
        )

    # ========================================================
    # MAHAVISTAAR RESULT COLLECTION
    # ========================================================

    try:

        from src.utils.shared_results import (
            ALL_RESULTS
        )

        status = "Skip" if report.skipped else "Error" if report.failed and report.when == "setup" else "Fail" if report.failed else "Pass"

        failure_detail = ""

        if report.failed:

            try:
                failure_detail = str(
                    report.longrepr
                )

            except Exception:
                failure_detail = "Test failed"

        ALL_RESULTS.append(
            {
                "suite": getattr(
                    case,
                    "sheet",
                    "Smoke"
                ),

                "test_case_id": str(
                    getattr(
                        case,
                        "test_case_id",
                        item.name
                    )
                ),

                "title": getattr(
                    case,
                    "title",
                    item.name
                ),

                "question": question,

                "expected": expected,

                "response": response,
                "language": language,
                "location": getattr(test_instance, "report_location", ""),
                "service_status": getattr(test_instance, "service_status", ""),
                "service_evidence": getattr(test_instance, "service_evidence", ""),
                "tts_status": tts_status,
                "tts_evidence": tts_evidence,
                "ai_verdict": getattr(test_instance, "ai_verdict", ""),
                "ai_reason": getattr(test_instance, "ai_reason", ""),
                "ai_model": getattr(test_instance, "ai_model", ""),
                "response_sec": getattr(test_instance, "response_latency_sec", None),

                "status": status,

                "duration_sec": round(
                    report.duration,
                    2
                ),

                "failure_detail": (
                    failure_detail
                ),

                "nodeid": item.nodeid,
            }
        )

        logger.info(
            f"Result stored: "
            f"{item.name} | "
            f"{status} | "
            f"Question: {question[:100]}"
        )

    except Exception as exc:

        logger.warning(
            f"Could not add MahaVistaar "
            f"result row: {exc}"
        )

    # ========================================================
    # SCREENSHOTS
    # ========================================================

    test_instance = getattr(
        item,
        "instance",
        None
    )

    if not test_instance:

        logger.warning(
            f"No test instance found "
            f"for {item.name}"
        )

        return

    logger.info(
        f"Test instance found: "
        f"{type(test_instance)}"
    )

    # --------------------------------------------------------
    # Existing screenshots
    # --------------------------------------------------------

    all_screenshots = (
        _collect_all_screenshots(
            test_instance,
            item.name
        )
    )

    # --------------------------------------------------------
    # Automatic screenshot
    # --------------------------------------------------------

    auto_screenshots = (
        _auto_screenshot(
            item,
            test_status
        )
    )

    for screenshot_path in auto_screenshots:

        if screenshot_path not in all_screenshots:

            all_screenshots.append(
                screenshot_path
            )

    # --------------------------------------------------------
    # Final fallback screenshot
    # --------------------------------------------------------

    if not all_screenshots:

        try:

            if (
                hasattr(
                    test_instance,
                    "page"
                )
                and test_instance.page
            ):

                screenshot_path = (
                    ScreenshotUtils
                    .take_playwright_screenshot(
                        test_instance.page,
                        f"{item.name}_{test_status}"
                    )
                )

                screenshot_path = (
                    os.path.abspath(
                        screenshot_path
                    )
                )

                all_screenshots.append(
                    screenshot_path
                )

                logger.info(
                    f"Final Playwright screenshot "
                    f"taken: {screenshot_path}"
                )

            elif (
                hasattr(
                    test_instance,
                    "driver"
                )
                and test_instance.driver
            ):

                screenshot_path = (
                    ScreenshotUtils
                    .take_screenshot(
                        test_instance.driver,
                        f"{item.name}_{test_status}"
                    )
                )

                screenshot_path = (
                    os.path.abspath(
                        screenshot_path
                    )
                )

                all_screenshots.append(
                    screenshot_path
                )

                logger.info(
                    f"Final Selenium screenshot "
                    f"taken: {screenshot_path}"
                )

        except Exception as exc:

            logger.warning(
                f"Failed to take final "
                f"screenshot: {exc}"
            )

    # --------------------------------------------------------
    # Store screenshot paths
    # --------------------------------------------------------

    if all_screenshots:

        item._screenshot_paths = (
            all_screenshots
        )

        _screenshot_paths[
            item.nodeid
        ] = all_screenshots

        logger.info(
            f"Stored "
            f"{len(all_screenshots)} "
            f"screenshots for report"
        )

    else:

        logger.warning(
            f"No screenshots available "
            f"for test: {item.name}"
        )


# ============================================================
# CLEAN CONSOLE RESULT
# ============================================================

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_logreport(report):
    """
    Print one clean PASS/FAIL/SKIP line
    for each actual test call.
    """

    if getattr(
        report,
        "when",
        None
    ) != "call":

        return

    nodeid = getattr(
        report,
        "nodeid",
        ""
    )

    name = (
        nodeid.split("::")[-1]
        if nodeid
        else "unknown"
    )

    if report.passed:

        print(
            f"PASS {name}"
        )

    elif report.failed:

        print(
            f"FAIL {name}"
        )

    elif report.skipped:

        print(
            f"SKIP {name}"
        )


# ============================================================
# HTML REPORT TITLE
# ============================================================

def pytest_html_report_title(report):

    report.title = (
        "MahaVistaar QA Automation "
        "- Test Results"
    )


# ============================================================
# HTML TABLE HEADER
# ============================================================

def pytest_html_results_table_header(
    cells
):

    cells.insert(
        1,
        '<th class="sortable" '
        'data-column-type="text">'
        'Environment'
        '</th>'
    )

    cells.insert(
        2,
        '<th class="sortable" '
        'data-column-type="text">'
        'Browser'
        '</th>'
    )

    cells.append(
        '<th class="sortable" '
        'data-column-type="text">'
        'Screenshot'
        '</th>'
    )


# ============================================================
# HTML TABLE ROW
# ============================================================

def pytest_html_results_table_row(
    report,
    cells
):

    logger.info(
        f"pytest_html_results_table_row "
        f"called for: "
        f"{getattr(report, 'nodeid', 'unknown')}"
    )

    environment = ConfigManager.get(
        "environment.default",
        "dev"
    )

    browser = ConfigManager.get(
        "browser.default",
        "chromium"
    )

    cells.insert(
        1,
        f'<td class="col-environment">'
        f'{environment}'
        f'</td>'
    )

    cells.insert(
        2,
        f'<td class="col-browser">'
        f'{browser}'
        f'</td>'
    )

    # ========================================================
    # GET SCREENSHOTS
    # ========================================================

    screenshot_paths = []

    if (
        hasattr(
            report,
            "_screenshot_paths"
        )
        and report._screenshot_paths
    ):

        screenshot_paths = (
            report._screenshot_paths
        )

        logger.info(
            f"Found "
            f"{len(screenshot_paths)} "
            f"screenshots on report"
        )

    elif (
        hasattr(
            report,
            "nodeid"
        )
        and report.nodeid in _screenshot_paths
    ):

        screenshot_paths = (
            _screenshot_paths[
                report.nodeid
            ]
        )

        logger.info(
            f"Found "
            f"{len(screenshot_paths)} "
            f"screenshots in global storage"
        )

    # ========================================================
    # DISPLAY SCREENSHOTS
    # ========================================================

    if screenshot_paths:

        screenshot_links = []

        for index, screenshot_path in enumerate(
            screenshot_paths,
            start=1
        ):

            filename = os.path.basename(
                screenshot_path
            )

            step_description = (
                filename
                .replace(
                    ".png",
                    ""
                )
                .replace(
                    "_",
                    " "
                )
                .title()
            )

            screenshot_link = f"""
            <div style="
                margin-bottom:8px;
                padding:4px;
                border:1px solid #e0e0e0;
                border-radius:4px;
                background:#f9f9f9;
            ">

                <a
                    href="{screenshot_path}"
                    target="_blank"
                    style="
                        text-decoration:none;
                        color:#007bff;
                    "
                >

                    <img
                        src="{screenshot_path}"
                        style="
                            max-width:120px;
                            max-height:90px;
                            border:1px solid #ddd;
                            border-radius:3px;
                            cursor:pointer;
                            display:block;
                            margin:0 auto;
                        "
                        title="
                            Click to view full size screenshot
                        "
                    />

                    <div style="
                        text-align:center;
                        margin-top:3px;
                    ">

                        <small>
                            Screenshot {index}
                        </small>

                    </div>

                </a>

            </div>
            """

            screenshot_links.append(
                screenshot_link
            )

        screenshot_html = f"""
        <div style="
            max-height:300px;
            overflow-y:auto;
            padding:5px;
            background:#fafafa;
            border-radius:4px;
        ">

            <div style="
                text-align:center;
                margin-bottom:8px;
                font-size:10px;
                color:#666;
                font-weight:bold;
            ">

                📸 Screenshots
                ({len(screenshot_paths)})

            </div>

            {''.join(screenshot_links)}

        </div>
        """

        cells.append(
            '<td class="col-screenshot">'
            f'{screenshot_html}'
            '</td>'
        )

        logger.info(
            f"Screenshot gallery added: "
            f"{len(screenshot_paths)}"
        )

    else:

        cells.append(
            '<td class="col-screenshot" '
            'style="text-align:center; '
            'color:#999; '
            'font-style:italic;">'
            'No screenshots'
            '</td>'
        )

        logger.warning(
            f"No screenshots available "
            f"for {getattr(report, 'nodeid', 'unknown')}"
        )


# ============================================================
# HTML EXTRA CONTENT
# ============================================================

def pytest_html_results_table_html(
    report,
    data
):

    screenshot_paths = []

    if (
        hasattr(
            report,
            "_screenshot_paths"
        )
        and report._screenshot_paths
    ):

        screenshot_paths = (
            report._screenshot_paths
        )

    elif (
        hasattr(
            report,
            "nodeid"
        )
        and report.nodeid in _screenshot_paths
    ):

        screenshot_paths = (
            _screenshot_paths[
                report.nodeid
            ]
        )

    # ========================================================
    # ATTACH SCREENSHOTS TO PYTEST HTML
    # ========================================================

    if (
        screenshot_paths
        and pytest_html
    ):

        if not hasattr(
            report,
            "extra"
        ):

            report.extra = []

        for screenshot_path in screenshot_paths:

            absolute_path = (
                screenshot_path
                if os.path.isabs(
                    screenshot_path
                )
                else os.path.abspath(
                    screenshot_path
                )
            )

            try:

                report.extra.append(
                    pytest_html.extras.image(
                        absolute_path
                    )
                )

            except Exception as exc:

                logger.warning(
                    f"Could not attach "
                    f"screenshot extra: {exc}"
                )

        logger.info(
            f"Screenshots added to HTML "
            f"extras: "
            f"{len(screenshot_paths)}"
        )

    # ========================================================
    # PASS/FAIL STATUS
    # ========================================================

    if report.passed:

        data.append(
            '<div class="test-passed">'
            '✅ Test Passed'
            '</div>'
        )

    elif report.failed:

        data.append(
            '<div class="test-failed">'
            '❌ Test Failed'
            '</div>'
        )

        data.append(
            '<div class="failure-info">'
            'Check screenshot and logs '
            'for details'
            '</div>'
        )


# ============================================================
# COMBINED EXCEL REPORT
# ============================================================

@pytest.fixture(
    scope="session",
    autouse=True
)
def _write_combined_report_at_end():

    """
    Generate one consolidated MahaVistaar
    Excel report after the entire test run.

    Also sends Slack/email notifications.
    """

    _session_start = datetime.now()

    report_path = ""

    yield

    _session_end = datetime.now()

    # ========================================================
    # GENERATE EXCEL REPORT
    # ========================================================

    try:

        from src.utils.shared_results import (
            ALL_RESULTS
        )

        from src.utils.mh_results_writer import (
            generate_report
        )

        print(
            f"\n[REPORT] Results collected: "
            f"{len(ALL_RESULTS)}"
        )

        if ALL_RESULTS:

            report_path = generate_report(
                ALL_RESULTS
            )

            print(
                "[REPORT] MahaVistaar Excel "
                f"report written: {report_path}"
            )

        else:

            print(
                "[REPORT] WARNING: "
                "No results collected "
                "— report not written"
            )

    except Exception as exc:

        print(
            "[REPORT] ERROR: "
            f"Failed to write combined report: "
            f"{exc}"
        )

    # ========================================================
    # CRON RUN
    # ========================================================

    if os.getenv(
        "CRON_RUN",
        ""
    ).strip().lower() in {
        "1",
        "true",
        "yes"
    }:

        print(
            "[NOTIFY] Skipped "
            "(CRON_RUN=1 — cron script "
            "sends Slack/email after upload)"
        )

        return

    # ========================================================
    # SLACK / EMAIL
    # ========================================================

    try:

        from src.utils.shared_results import (
            ALL_RESULTS
        )

        from src.utils.slack_notifier import (
            send as slack_send
        )

        from src.utils.email_notifier import (
            send as email_send
        )

        if ALL_RESULTS:

            # ------------------------------------------------
            # SLACK
            # ------------------------------------------------

            print(
                "[NOTIFY] Sending Slack notification..."
            )

            slack_ok = slack_send(
                ALL_RESULTS,
                report_path=report_path,
                start_time=_session_start,
                end_time=_session_end,
            )

            print(
                "[NOTIFY] Slack: "
                f"{'sent' if slack_ok else 'FAILED'}"
            )

            # ------------------------------------------------
            # EMAIL
            # ------------------------------------------------

            print(
                "[NOTIFY] Sending email notification..."
            )

            email_ok = email_send(
                ALL_RESULTS,
                report_path=report_path,
                start_time=_session_start,
                end_time=_session_end,
            )

            print(
                "[NOTIFY] Email: "
                f"{'sent' if email_ok else 'FAILED (check SMTP config)'}"
            )

        else:

            print(
                "[NOTIFY] No results "
                "— Slack/email skipped"
            )

    except Exception as exc:

        import traceback

        print(
            f"[NOTIFY] ERROR: {exc}"
        )

        traceback.print_exc()


# ============================================================
# SESSION START
# ============================================================

def pytest_sessionstart(session):
    """
    Prepare report directories before the test run.
    """

    logger.info(
        "Starting test session"
    )

    # ========================================================
    # RESET FAILURE LOG
    # ========================================================

    _failures_log.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        _failures_log,
        "w",
        encoding="utf-8"
    ) as fh:

        fh.write(
            "# Test failure log — "
            f"run started "
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        )

    # ========================================================
    # REPORTS DIRECTORY
    # ========================================================

    reports_dir = Path(
        "reports"
    )

    reports_dir.mkdir(
        exist_ok=True
    )

    # ========================================================
    # CLEAR HTML REPORT
    # ========================================================

    html_report = (
        reports_dir /
        "report.html"
    )

    if html_report.exists():

        html_report.unlink()

        logger.info(
            f"Cleared HTML report: "
            f"{html_report}"
        )

    # ========================================================
    # CLEAR ALLURE RESULTS
    # ========================================================

    allure_results_dir = (
        reports_dir /
        "allure-results"
    )

    if allure_results_dir.exists():

        shutil.rmtree(
            allure_results_dir
        )

        logger.info(
            f"Cleared allure-results: "
            f"{allure_results_dir}"
        )

    allure_results_dir.mkdir(
        exist_ok=True
    )

    # ========================================================
    # CLEAR COVERAGE
    # ========================================================

    coverage_dir = (
        reports_dir /
        "coverage"
    )

    if coverage_dir.exists():

        shutil.rmtree(
            coverage_dir
        )

        logger.info(
            f"Cleared coverage directory: "
            f"{coverage_dir}"
        )

    # ========================================================
    # CLEAR ASSETS
    # ========================================================

    assets_dir = (
        reports_dir /
        "assets"
    )

    if assets_dir.exists():

        shutil.rmtree(
            assets_dir
        )

        logger.info(
            f"Cleared assets directory: "
            f"{assets_dir}"
        )

    # ========================================================
    # CLEAR SCREENSHOTS
    # ========================================================

    screenshots_dir = Path(
        ConfigManager.get_screenshot_dir()
    )

    if screenshots_dir.exists():

        shutil.rmtree(
            screenshots_dir
        )

        logger.info(
            f"Cleared screenshots directory: "
            f"{screenshots_dir}"
        )

    screenshots_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    logger.info(
        f"Reports directory: "
        f"{reports_dir.absolute()}"
    )

    logger.info(
        f"Screenshots directory: "
        f"{screenshots_dir.absolute()}"
    )


# ============================================================
# SESSION FINISH
# ============================================================

def pytest_sessionfinish(
    session,
    exitstatus
):
    """
    Log final test statistics.
    """

    logger.info(
        f"Test session finished "
        f"with exit status: "
        f"{exitstatus}"
    )

    case_results_path = os.getenv("MH_CASE_RESULTS_PATH")
    if case_results_path:
        from src.utils.shared_results import ALL_RESULTS

        Path(case_results_path).write_text(json.dumps(ALL_RESULTS, ensure_ascii=False), encoding="utf-8")

    total_tests = getattr(
        session,
        "testscollected",
        0
    )

    passed_tests = 0
    failed_tests = 0
    skipped_tests = 0

    # ========================================================
    # COUNT FROM PYTEST ITEMS
    # ========================================================

    if hasattr(
        session,
        "items"
    ):

        for item in session.items:

            report = getattr(
                item,
                "rep_call",
                None
            )

            if not report:
                continue

            if report.passed:

                passed_tests += 1

            elif report.failed:

                failed_tests += 1

            elif report.skipped:

                skipped_tests += 1

    # ========================================================
    # FALLBACK
    # ========================================================

    if (
        passed_tests
        + failed_tests
        + skipped_tests
        == 0
        and exitstatus == 0
    ):

        passed_tests = total_tests

    # ========================================================
    # LOG SUMMARY
    # ========================================================

    logger.info(
        f"Total tests: {total_tests}"
    )

    logger.info(
        f"Passed: {passed_tests}"
    )

    logger.info(
        f"Failed: {failed_tests}"
    )

    logger.info(
        f"Skipped: {skipped_tests}"
    )


# ============================================================
# PYTEST HTML
# ============================================================

try:

    import pytest_html

except ImportError:

    logger.warning(
        "pytest-html not available, "
        "screenshot attachment may "
        "not work properly"
    )

    pytest_html = None
