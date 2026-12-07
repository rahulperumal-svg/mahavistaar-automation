"""
Email notifier for MahaVistaar test results.

Sends an HTML + plain-text summary after each run.
Failed use cases table in the body + Excel report file attached.

Requires SMTP_* and EMAIL_* vars in environment.
"""

import html
import os
import re
import smtplib
import ssl
import sys
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from loguru import logger

from src.utils.slack_notifier import (
    _compute,
    _parse_excel_report,
    _report_url,
)


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _parse_pass_rate_pct(pass_rate: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)\s*%", str(pass_rate or ""))
    return float(match.group(1)) if match else 0.0


def _pass_rate_bar_color(pct: float) -> str:
    """Match Excel overview pass-rate colours."""
    if pct >= 75:
        return "#375623"
    if pct >= 50:
        return "#9C6500"
    return "#9C0006"


def _pass_rate_bar_html(pass_rate: str, *, invert: bool = False) -> str:
    """Email-safe coloured progress bar + percentage label."""
    pct = max(0.0, min(100.0, _parse_pass_rate_pct(pass_rate)))
    filled_px = max(1, int(round(100 * pct / 100))) if pct > 0 else 0
    empty_px = 100 - filled_px
    pct_label = f"{pct:.0f}%" if pct == int(pct) else f"{pct:.1f}%"

    if invert:
        fill_color = "#FFFFFF"
        track_color = "rgba(255,255,255,0.35)"
        label_color = "#FFFFFF"
    else:
        fill_color = _pass_rate_bar_color(pct)
        track_color = "#E0E0E0"
        label_color = fill_color

    bar_cells = ""
    if filled_px > 0:
        bar_cells += (
            f"<td width='{filled_px}' bgcolor='{fill_color}' "
            f"style='width:{filled_px}px; background-color:{fill_color}; "
            f"height:10px; line-height:10px; font-size:1px;'>&nbsp;</td>"
        )
    if empty_px > 0:
        bar_cells += (
            f"<td width='{empty_px}' bgcolor='{track_color}' "
            f"style='width:{empty_px}px; background-color:{track_color}; "
            f"height:10px; line-height:10px; font-size:1px;'>&nbsp;</td>"
        )

    return (
        "<table cellpadding='0' cellspacing='0' border='0' "
        "style='display:inline-table; vertical-align:middle; border-collapse:collapse;'>"
        "<tr>"
        f"<td style='padding:0; vertical-align:middle;'>"
        f"<table cellpadding='0' cellspacing='0' border='0' width='100' "
        f"style='width:100px; border-collapse:collapse;'>"
        f"<tr>{bar_cells}</tr>"
        f"</table>"
        f"</td>"
        f"<td style='padding:0 0 0 8px; vertical-align:middle; "
        f"font-size:12px; font-weight:bold; color:{label_color}; white-space:nowrap;'>"
        f"{html.escape(pct_label)}"
        f"</td>"
        "</tr></table>"
    )


def _use_case_results_plain(use_case_rows: List[Dict], total_row: Optional[Dict]) -> str:
    if not use_case_rows:
        return "No use case results available."

    lines = ["# | Use Case | Status | EN | HI | Pass Rate | Latency", "--- | --- | --- | --- | --- | --- | ---"]
    for row in use_case_rows:
        pct = _parse_pass_rate_pct(str(row.get("pass_rate", "")))
        pct_label = f"{pct:.0f}%" if pct == int(pct) else f"{pct:.1f}%"
        lines.append(
            f"{row.get('num', '')} | {row.get('use_case', '')} | {row.get('status', '')} | "
            f"{row.get('en', '')} | {row.get('hi', '')} | {pct_label} | {row.get('latency', '')}"
        )
    if total_row:
        total_pct = _parse_pass_rate_pct(str(total_row.get("pass_rate", "")))
        total_pct_label = f"{total_pct:.0f}%" if total_pct == int(total_pct) else f"{total_pct:.1f}%"
        lines.append(
            f"TOTAL | | {total_row.get('status', '')} | {total_row.get('en', '')} | "
            f"{total_row.get('hi', '')} | {total_pct_label} | {total_row.get('latency', '')}"
        )
    return "\n".join(lines)


def _use_case_results_html(use_case_rows: List[Dict], total_row: Optional[Dict]) -> str:
    if not use_case_rows:
        return "<p>No use case results available.</p>"

    th = (
        "padding: 8px; border: 1px solid #B8CCE4; background: #1F4E79; "
        "color: #fff; text-align: center; font-size: 13px; font-weight: bold;"
    )
    td = "padding: 8px; border: 1px solid #ddd; font-size: 12px; vertical-align: middle;"
    td_left = td + " text-align: left;"
    td_center = td + " text-align: center;"
    footer_td = (
        "padding: 8px; border: 1px solid #ddd; font-size: 12px; font-weight: bold; "
        "vertical-align: middle; background: #F5F5F5; color: #333;"
    )
    footer_label = footer_td + " background: #E8EEF4; color: #1F4E79; text-align: center;"
    footer_left = footer_td + " text-align: left;"
    footer_center = footer_td + " text-align: center;"

    rows_html = []
    for i, row in enumerate(use_case_rows):
        bg = "#f0f7ff" if i % 2 else "#ffffff"
        rows_html.append(
            f"<tr style='background:{bg};'>"
            f"<td style='{td_center} width:30px;'>{html.escape(str(row.get('num', '')))}</td>"
            f"<td style='{td_left}'>{html.escape(str(row.get('use_case', '')))}</td>"
            f"<td style='{td_center}'>{html.escape(str(row.get('status', '')))}</td>"
            f"<td style='{td_center}'>{html.escape(str(row.get('en', '')))}</td>"
            f"<td style='{td_center}'>{html.escape(str(row.get('hi', '')))}</td>"
            f"<td style='{td_left}'>{_pass_rate_bar_html(str(row.get('pass_rate', '')))}</td>"
            f"<td style='{td_center}'>{html.escape(str(row.get('latency', '')))}</td>"
            "</tr>"
        )

    if total_row:
        rows_html.append(
            f"<tr>"
            f"<td style='{footer_label}' colspan='2'>TOTAL</td>"
            f"<td style='{footer_center}'>{html.escape(str(total_row.get('status', '')))}</td>"
            f"<td style='{footer_center}'>{html.escape(str(total_row.get('en', '')))}</td>"
            f"<td style='{footer_center}'>{html.escape(str(total_row.get('hi', '')))}</td>"
            f"<td style='{footer_left}'>{_pass_rate_bar_html(str(total_row.get('pass_rate', '')))}</td>"
            f"<td style='{footer_center}'>{html.escape(str(total_row.get('latency', '')))}</td>"
            "</tr>"
        )

    return (
        "<table cellpadding='0' cellspacing='0' "
        "style='border-collapse: collapse; width: 100%; margin-top: 8px;'>"
        f"<thead><tr>"
        f"<th style='{th}'>#</th>"
        f"<th style='{th} text-align:left;'>Use Case</th>"
        f"<th style='{th}'>Status</th>"
        f"<th style='{th}'>EN</th>"
        f"<th style='{th}'>HI</th>"
        f"<th style='{th} text-align:left;'>Pass Rate</th>"
        f"<th style='{th}'>Latency</th>"
        f"</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def _failed_table_plain(failed_rows: List[Dict]) -> str:
    if not failed_rows:
        return "No failed use cases — all tests passed."

    lines = ["SL | Use Case | Question | Reason", "--- | --- | --- | ---"]
    for row in failed_rows:
        sl = str(row.get("sl", ""))
        uc = str(row.get("use_case", "")).replace("|", "/")
        q = str(row.get("question", "")).replace("\n", " ").replace("|", "/")
        r = str(row.get("reason", "")).replace("\n", " ").replace("|", "/")
        lines.append(f"{sl} | {uc} | {q} | {r}")
    return "\n".join(lines)


def _failed_table_html(failed_rows: List[Dict]) -> str:
    if not failed_rows:
        return "<p>No failed use cases — all tests passed.</p>"

    th = (
        "padding: 8px; border: 1px solid #ccc; background: #1F4E79; "
        "color: #fff; text-align: left; font-size: 13px;"
    )
    td = "padding: 8px; border: 1px solid #ddd; font-size: 12px; vertical-align: top;"
    rows_html = []
    for i, row in enumerate(failed_rows):
        bg = "#f9f9f9" if i % 2 else "#ffffff"
        rows_html.append(
            f"<tr style='background:{bg};'>"
            f"<td style='{td} width:40px;'>{html.escape(str(row.get('sl', '')))}</td>"
            f"<td style='{td} width:140px;'>{html.escape(str(row.get('use_case', '')))}</td>"
            f"<td style='{td}'>{html.escape(str(row.get('question', '')))}</td>"
            f"<td style='{td}'>{html.escape(str(row.get('reason', '')))}</td>"
            "</tr>"
        )

    return (
        "<table cellpadding='0' cellspacing='0' "
        "style='border-collapse: collapse; width: 100%; margin-top: 8px;'>"
        f"<thead><tr>"
        f"<th style='{th}'>SL</th>"
        f"<th style='{th}'>Use Case</th>"
        f"<th style='{th}'>Question</th>"
        f"<th style='{th}'>Reason</th>"
        f"</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def _report_button_html(report_url: str) -> str:
    """Email-safe button (works in Gmail, Outlook, Apple Mail)."""
    url = html.escape(report_url, quote=True)
    label = html.escape("⌘  Full details in the Excel report")
    return (
        "<table cellpadding='0' cellspacing='0' border='0' "
        "style='margin: 20px 0 8px 0;'>"
        "<tr><td align='left'>"
        "<table cellpadding='0' cellspacing='0' border='0'>"
        "<tr>"
        "<td align='center' bgcolor='#2E7D32' "
        "style='border-radius: 6px; mso-padding-alt: 12px 24px;'>"
        f"<a href='{url}' target='_blank' "
        "style='display: inline-block; padding: 12px 24px; "
        "font-family: Arial, sans-serif; font-size: 14px; font-weight: bold; "
        "color: #ffffff; text-decoration: none; border-radius: 6px; "
        f"background-color: #2E7D32;'>{label}</a>"
        "</td></tr></table>"
        "</td></tr></table>"
    )


def build_email(
    results:         List[Dict],
    report_filename: str = "",
    report_url:      str = "",
    excel_data:      Optional[Dict] = None,
    start_time:      Optional[datetime] = None,
    end_time:        Optional[datetime] = None,
) -> Tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body)."""
    if excel_data and excel_data.get("metrics") and excel_data["metrics"].get("total"):
        m = dict(excel_data["metrics"])
    else:
        m = _compute(results)

    now = end_time or datetime.now()
    date_str = now.strftime("%d %B %Y")
    subject = f"MahaVistaar Testing Report — {date_str}"

    failed_rows = (excel_data or {}).get("failed_rows") or []
    use_case_rows = (excel_data or {}).get("use_case_results") or []
    use_case_total = (excel_data or {}).get("use_case_total")

    use_case_plain_table = _use_case_results_plain(use_case_rows, use_case_total)
    use_case_html_table = _use_case_results_html(use_case_rows, use_case_total)
    failed_plain_table = _failed_table_plain(failed_rows)
    failed_html_table = _failed_table_html(failed_rows)

    plain = (
        "Hi Everyone,\n\n\n"
        "Sharing today’s MahaVistaar testing report 😃. The detailed report has also been attached.\n\n"
        f"Total Test Cases : {m['total']}\n"
        f"Total Passed TC  : {m['passed']}\n"
        f"Total Failed TC    : {m['failed']}\n\n"
        "Use Case Results\n\n"
        f"{use_case_plain_table}\n\n"
        "Here is the report on the failed TC based on each use case:\n\n"
        f"{failed_plain_table}\n"
    )
    if report_url:
        plain += f"\n⌘ Full details in the Excel report:\n{report_url}\n"

    report_button_html = _report_button_html(report_url) if report_url else ""

    html_body = f"""\
<html><body style="font-family: Arial, sans-serif; color: #333; line-height: 1.5;">
  <p style="margin: 0 0 4px 0;">Hi Everyone,</p>
  <p style="margin: 0 0 8px 0;">Sharing today's MahaVistaar Testing report 😃, also the full report is been attached.<br><br></p>
  <table cellpadding="0" cellspacing="0" style="border-collapse: collapse; line-height: 1.15; margin: 4px 0 12px 0;">
    <tr><td style="padding: 0 12px 2px 0;">Total Test Cases :</td><td style="padding: 0 0 2px 0;"><strong>{m['total']}</strong></td></tr>
    <tr><td style="padding: 0 12px 2px 0;">Total Passed TC  :</td><td style="padding: 0 0 2px 0;"><strong>{m['passed']}</strong></td></tr>
    <tr><td style="padding: 0 12px 0 0;">Total Failed TC    :</td><td style="padding: 0;"><strong>{m['failed']}</strong></td></tr>
  </table>
  <h3 style="color: #1F4E79; margin: 12px 0 6px 0;">Use Case Results</h3>
  {use_case_html_table}
  <h3 style="color: #C0392B; margin: 16px 0 6px 0;">Here is the report on the failed TC based on each use case</h3>
  {failed_html_table}
  {report_button_html}
  <p style="color: #888; font-size: 12px; margin-top: 16px;"><br><br>Thanks,<br>Automated by MahaVistaar QA Framework</p>
</body></html>"""

    return subject, plain, html_body


def _parse_recipients() -> List[str]:
    raw = os.getenv("EMAIL_TO", "").strip()
    if not raw:
        return []
    return [addr.strip() for addr in raw.split(",") if addr.strip()]


def _smtp_configured() -> bool:
    required = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS")
    return all(os.getenv(k, "").strip() for k in required)


def _send_smtp(msg: EmailMessage) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASS", "").strip().replace(" ", "")

    if port == 465:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, timeout=30, context=context) as smtp:
            smtp.login(user, password)
            refused = smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(user, password)
            refused = smtp.send_message(msg)

    if refused:
        raise smtplib.SMTPRecipientsRefused(refused)


def send_daily_reports(summaries: list[dict]) -> bool:
    """Send the results and workbooks from this invocation in one SMTP message."""
    recipients = _parse_recipients()
    if not _smtp_configured() or not recipients:
        print("Report email requires EMAIL_TO and SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS.", file=sys.stderr)
        return False

    started_at = datetime.fromisoformat(summaries[0]["started_at"])
    report_date = started_at.strftime("%d %b %Y")
    msg = EmailMessage()
    msg["Subject"] = f"MahaVistaar QA report | {report_date}"
    msg["From"] = os.getenv("EMAIL_FROM", "").strip() or os.environ["SMTP_USER"].strip()
    msg["To"] = ", ".join(recipients)
    lines = ["Hi team,", "", f"Here are the MahaVistaar QA results for {report_date} (IST).", ""]
    attachments = []

    for summary in sorted(summaries, key=lambda run: run["target"]):
        target = summary["target"].upper()
        counts = summary["tests"]
        if counts is None:
            lines.append(f"{target} — the run did not return test totals.")
        else:
            lines.append(
                f"{target} — {counts['total']} cases, {counts['passed']} passed, "
                f"{counts['failed']} failed, {counts['errors']} errors, {counts['skipped']} skipped."
            )
            if summary["status"] == "error":
                lines.append(f"{target} — the runner reported an execution error.")

        path = summary["reports"].get("excel")
        if path:
            try:
                attachments.append((target, Path(path).read_bytes()))
            except OSError:
                lines.append(f"{target} — the Excel report could not be read.")
        else:
            lines.append(f"{target} — the Excel report is unavailable.")

    lines.extend(("", "Thanks,", "MahaVistaar QA"))
    msg.set_content("\n".join(lines))
    for target, data in attachments:
        msg.add_attachment(
            data,
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=f"MahaVistaar_{target}_{started_at:%Y-%m-%d}.xlsx",
        )

    try:
        _send_smtp(msg)
    except Exception as error:
        print(f"Report email delivery failed ({type(error).__name__}).", file=sys.stderr)
        return False
    print(f"Report email sent with {len(attachments)} Excel attachment(s).")
    return len(attachments) == len(summaries)


def send(
    results:     List[Dict],
    report_path: str = "",
    report_url:  str = "",
    start_time:  Optional[datetime] = None,
    end_time:    Optional[datetime] = None,
) -> bool:
    """
    Send the test report email via SMTP.
    Returns True on success, False if SMTP not configured or send fails.
    """
    if not _smtp_configured():
        logger.warning("SMTP not configured — email notification skipped")
        return False

    recipients = _parse_recipients()
    if not recipients:
        logger.warning("EMAIL_TO not set — email notification skipped")
        return False

    email_from = os.getenv("EMAIL_FROM", os.getenv("SMTP_USER", "")).strip()

    excel_data = None
    if report_path and os.path.isfile(report_path):
        excel_data = _parse_excel_report(report_path)
    if excel_data and excel_data.get("metrics") and excel_data["metrics"].get("total"):
        m = dict(excel_data["metrics"])
    else:
        m = _compute(results)

    filename = os.path.basename(report_path) if report_path else ""
    if not report_url:
        report_url = _report_url(filename, report_path=report_path)

    subject, plain, html_body = build_email(
        results,
        report_filename=filename,
        report_url=report_url,
        excel_data=excel_data,
        start_time=start_time,
        end_time=end_time or datetime.now(),
    )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = email_from
    msg["To"] = ", ".join(recipients)
    msg.set_content(plain)
    msg.add_alternative(html_body, subtype="html")

    if _env_bool("EMAIL_ATTACH_REPORT", True) and report_path and os.path.isfile(report_path):
        with open(report_path, "rb") as fh:
            msg.add_attachment(
                fh.read(),
                maintype="application",
                subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename=filename or "report.xlsx",
            )
        logger.info(f"Excel report attached: {filename}")

    try:
        _send_smtp(msg)
        logger.info(f"Email report sent to {', '.join(recipients)}")
        return True
    except Exception as exc:
        logger.error(f"Email notification failed: {exc}")
        return False


if __name__ == "__main__":
    """
    Send a test email using the latest Excel report.

    Usage:
        python -m src.utils.email_notifier
    """
    from dotenv import load_dotenv

    load_dotenv()

    _start = datetime(2026, 5, 24, 16, 58, 4)
    _end   = datetime(2026, 5, 24, 17, 19, 5)

    _report_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "reports",
        "MAHAVISTAAR_TEST_RESULTS (25-05-2026).xlsx",
    )

    print("Sending test email…")
    ok = send(
        results=[],
        report_path=_report_file if os.path.isfile(_report_file) else "",
        start_time=_start,
        end_time=_end,
    )
    print("✅ Email sent successfully" if ok else "❌ Failed — check SMTP_* and EMAIL_TO in .env")
