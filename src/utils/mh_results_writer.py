"""Create the consolidated MahaVistaar Excel execution report."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from datetime import datetime
from typing import Dict, List

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_PASS_FILL = PatternFill("solid", fgColor="C6EFCE")
_FAIL_FILL = PatternFill("solid", fgColor="FFC7CE")
_SKIP_FILL = PatternFill("solid", fgColor="FFEB9C")
_SECRET_QUERY = re.compile(r"""([?&](?:token|key|access_token|api_key)=)[^\s&#"'<>]+""", re.I)
_DETAIL_EVIDENCE = (
    ("Language", "language"), ("District", "location"),
    ("Service or video status", "service_status"), ("Service or video evidence", "service_evidence"),
    ("Response (s)", "response_sec"), ("TTS", "tts_status"), ("TTS Evidence", "tts_evidence"),
    ("AI Judge", "ai_verdict"), ("AI Judge Reason", "ai_reason"), ("AI Model", "ai_model"),
)


def _detail_value(value):
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", _SECRET_QUERY.sub(r"\1[redacted]", value))
        return ("'" + value if value.startswith("=") else value)[:32767]
    return value


def _report_path() -> str:
    stamp = os.getenv("MH_RESULTS_DATE") or datetime.now().strftime("%d-%m-%Y")
    report_dir = os.getenv("MH_RESULTS_DIR") or os.path.join(PROJECT_ROOT, "reports")
    return os.path.join(report_dir, f"MAHAVISTAAR_TEST_RESULTS ({stamp}).xlsx")


def _status_fill(status: str):
    return {"Pass": _PASS_FILL, "Fail": _FAIL_FILL, "Skip": _SKIP_FILL}.get(status)


def _write_header(ws, headers: List[str]) -> None:
    ws.append(headers)
    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.fill = _HEADER_FILL
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{header_row}"


def _fit_columns(ws, widths: Dict[int, int]) -> None:
    for column, width in widths.items():
        ws.column_dimensions[get_column_letter(column)].width = width
    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def generate_report(results: List[Dict], report_path: str | None = None) -> str:
    """Write summary and test-case details for one MahaVistaar test run."""
    path = report_path or _report_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)

    workbook = Workbook()
    overview = workbook.active
    overview.title = "Overview"

    total = len(results)
    passed = sum(result["status"] == "Pass" for result in results)
    failed = sum(result["status"] == "Fail" for result in results)
    skipped = sum(result["status"] == "Skip" for result in results)
    errors = total - passed - failed - skipped
    pass_rate = round((passed / total * 100) if total else 0, 1)

    overview.append(["MahaVistaar Automation Results"])
    overview["A1"].font = Font(size=16, bold=True, color="FFFFFF")
    overview["A1"].fill = _HEADER_FILL
    overview.merge_cells("A1:E1")
    overview.append(["Generated", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Target", _detail_value(os.getenv("CHAT_URL", ""))])
    overview.append(["Total", total, "Passed", passed, "Failed", failed, "Skipped", skipped, "Pass rate", f"{pass_rate}%", "Errors", errors])
    overview.append([])
    _write_header(overview, ["Suite", "Total", "Passed", "Failed", "Skipped", "Pass rate", "Errors"])

    suites = defaultdict(list)
    for result in results:
        suites[result["suite"]].append(result)
    for suite, suite_results in sorted(suites.items()):
        suite_passed = sum(result["status"] == "Pass" for result in suite_results)
        suite_failed = sum(result["status"] == "Fail" for result in suite_results)
        suite_skipped = sum(result["status"] == "Skip" for result in suite_results)
        suite_errors = len(suite_results) - suite_passed - suite_failed - suite_skipped
        suite_rate = round(suite_passed / len(suite_results) * 100, 1) if suite_results else 0
        overview.append([suite, len(suite_results), suite_passed, suite_failed, suite_skipped, f"{suite_rate}%", suite_errors])
    _fit_columns(overview, {1: 38, 2: 16, 3: 16, 4: 16, 5: 14, 6: 14})

    details = workbook.create_sheet("Test details")
    headers = ["Suite", "Test case ID", "Title", "Question", "Expected result", "Response", "Status", "Duration (s)", "Failure detail", "Pytest node ID"]
    _write_header(details, headers + [label for label, _ in _DETAIL_EVIDENCE])
    for result in results:
        values = [
            result["suite"], result["test_case_id"], result["title"], result["question"],
            result["expected"], result["response"], result["status"], result["duration_sec"],
            result["failure_detail"], result["nodeid"],
        ]
        values.extend(result.get(field, "") for _, field in _DETAIL_EVIDENCE)
        details.append([_detail_value(value) for value in values])
        fill = _status_fill(result["status"])
        if fill:
            details.cell(details.max_row, 7).fill = fill
    _fit_columns(details, {
        1: 30, 2: 16, 3: 45, 4: 55, 5: 55, 6: 70, 7: 12, 8: 14, 9: 70, 10: 60,
        11: 12, 12: 18, 13: 22, 14: 48, 15: 14, 16: 14, 17: 38, 18: 16, 19: 50, 20: 22,
    })

    workbook.save(path)
    return path
