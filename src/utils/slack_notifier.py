"""
Slack Block Kit notifier for MahaVistaar test results.

Design:
  • Simple greeting message
  • Test metrics (Total Test Cases, Total Passed TC, Total Failed TC)
  • Failed test cases table with SL, Use Case Name, and Failed Timestamp
  • Failed use cases summary and Excel report link
  • Action buttons for reports and dashboard

Requires SLACK_WEBHOOK_URL or SLACK_BOT_TOKEN + SLACK_CHANNEL_ID in environment.
Optional: SLACK_APP_NAME, SLACK_APP_ICON for app-style alert branding.
Optional: REPORT_EXCEL_URL, REPORT_BASE_URL, or UPLOAD_TO_S3 + S3_BUCKET for download link.
"""

import json
import os
import urllib.request
from collections import Counter
from datetime import datetime
from typing import Dict, List, Optional

from loguru import logger

_LAST_RUN_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "reports", ".last_run.json",
)

_USE_CASE_ORDER = [
    "Scheme Information", "GFR", "Agmarknet Mandi Price", "Weather Forecast",
    "Soil Health Card status", "Crop Advisory", "Pest and Disease",
    "PM-KISAN Installment Status", "PMFBY Policy Status", "PMFBY Claim Status",
]

# Shorter labels in the failed-use-case bullet list
_USE_CASE_DISPLAY = {
    "Government Fertilizer Recommendation": "GFR",
}

_SHORT_CODE = {
    "Scheme Information":               "SCHEME",
    "GFR":                              "GFR",
    "Agmarknet Mandi Price":            "MANDI",
    "Weather Forecast":                 "WEATHER",
    "Soil Health Card status":          "SHC",
    "Crop Advisory":                    "CROP",
    "Pest and Disease":                 "PEST",
    "Government Fertilizer Recommendation": "GFR",
    "PM-KISAN Installment Status":      "PMKISAN",
    "PMFBY Policy Status":              "PMFBY_POLICY",
    "PMFBY Claim Status":               "PMFBY_CLAIM",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _compute(results: List[Dict]) -> Dict:
    total   = len(results)
    passed  = sum(1 for r in results if (r.get("overall_status") or "").lower() == "pass")
    failed  = sum(1 for r in results if (r.get("overall_status") or "").lower() == "fail")
    skipped = total - passed - failed

    tts_pass    = sum(1 for r in results if (r.get("tts_status") or "").lower() == "pass")
    tts_fail    = sum(1 for r in results if (r.get("tts_status") or "").lower() == "fail")
    tts_skipped = sum(1 for r in results if (r.get("tts_status") or "").lower() == "skipped")

    durs    = [float(r.get("duration_sec") or 0) for r in results]
    avg_lat = round(sum(durs) / len(durs), 1) if durs else 0.0

    return {
        "total": total, "passed": passed, "failed": failed, "skipped": skipped,
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "avg_latency": avg_lat,
        "tts_pass": tts_pass, "tts_fail": tts_fail, "tts_skipped": tts_skipped,
    }


def _progress_bar(pass_rate: float, segments: int = 10) -> str:
    filled = round(pass_rate / 100 * segments)
    filled = max(0, min(segments, filled))
    return ":large_green_square:" * filled + ":black_large_square:" * (segments - filled)


def _sidebar_color(pass_rate: float) -> str:
    if pass_rate >= 80: return "#2ECC71"
    if pass_rate >= 60: return "#F39C12"
    return "#E74C3C"


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _alert_title(failed: int, pass_rate: float) -> str:
    if failed == 0:
        return "✅ MahaVistaar Test Report — All Passed"
    if pass_rate < 60:
        return "🚨 MahaVistaar Test Alert — Critical Failures"
    return "⚠️ MahaVistaar Test Alert"


def _app_branding() -> Dict[str, str]:
    name = os.getenv("SLACK_APP_NAME", "MahaVistaar Automation").strip()
    icon = os.getenv("SLACK_APP_ICON", ":robot_face:").strip()
    branding: Dict[str, str] = {"username": name}
    if icon.startswith("http://") or icon.startswith("https://"):
        branding["icon_url"] = icon
    else:
        branding["icon_emoji"] = icon
    return branding


def _parse_use_case_results_overview(ws) -> tuple:
    """Extract Use Case Results table from the Overview sheet."""
    rows = list(ws.iter_rows(values_only=True))
    header_idx = None
    for i, row in enumerate(rows):
        if row and str(row[0] or "").strip() == "Use Case Results":
            header_idx = i + 1
            break
    if header_idx is None or header_idx >= len(rows):
        return [], None

    data_rows: List[Dict] = []
    total_row = None
    for row in rows[header_idx + 1:]:
        if not row or row[0] is None:
            continue
        first = str(row[0]).strip()
        if first.upper() == "TOTAL":
            total_row = {
                "status":    str(row[2] or ""),
                "en":        str(row[3] or ""),
                "hi":        str(row[4] or ""),
                "pass_rate": str(row[5] or ""),
                "latency":   str(row[6] or ""),
            }
            break
        data_rows.append({
            "num":       row[0],
            "use_case":  str(row[1] or ""),
            "status":    str(row[2] or ""),
            "en":        str(row[3] or ""),
            "hi":        str(row[4] or ""),
            "pass_rate": str(row[5] or ""),
            "latency":   str(row[6] or ""),
        })
    return data_rows, total_row


def _parse_excel_report(report_path: str) -> Optional[Dict]:
    """Load metrics and failed rows from the generated Excel report."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        logger.warning("openpyxl not available — cannot read Excel report")
        return None

    try:
        wb = load_workbook(report_path, read_only=True, data_only=True)
    except Exception as exc:
        logger.error(f"Failed to read report {report_path}: {exc}")
        return None

    metrics = {"total": 0, "passed": 0, "failed": 0}
    generated_at = ""
    failed_rows: List[Dict] = []
    use_case_results: List[Dict] = []
    use_case_total = None

    if "Overview" in wb.sheetnames:
        ws = wb["Overview"]
        rows = list(ws.iter_rows(values_only=True))
        # MahaVistaar's report uses a labelled metric row rather than the
        # Legacy numeric-card layout below.
        for row in rows:
            if not row or row[0] is None:
                continue
            if str(row[0]).strip() == "Generated":
                generated_at = str(row[1] or "")
            elif str(row[0]).strip() == "Total":
                try:
                    metrics["total"] = int(row[1] or 0)
                    metrics["passed"] = int(row[3] or 0)
                    metrics["failed"] = int(row[5] or 0)
                except (TypeError, ValueError):
                    pass
        for row in rows:
            if row and row[0] and str(row[0]).startswith("Generated:"):
                generated_at = str(row[0]).replace("Generated:", "").split("|")[0].strip()
        # Metric card value row: Total / Passed / Failed in columns A, C, E
        for row in rows:
            if not row or row[0] is None:
                continue
            try:
                total_v = int(float(row[0]))
                passed_v = int(float(row[2])) if len(row) > 2 and row[2] is not None else None
                failed_v = int(float(row[4])) if len(row) > 4 and row[4] is not None else None
                if passed_v is None or failed_v is None:
                    continue
                if total_v > 0 and 0 <= passed_v <= total_v and 0 <= failed_v <= total_v:
                    metrics["total"] = total_v
                    metrics["passed"] = passed_v
                    metrics["failed"] = failed_v
                    break
            except (TypeError, ValueError):
                continue
        use_case_results, use_case_total = _parse_use_case_results_overview(ws)

    if "Test details" in wb.sheetnames:
        ws = wb["Test details"]
        rows = list(ws.iter_rows(values_only=True))
        if rows:
            headers = [str(value or "").strip() for value in rows[0]]
            try:
                status_col = headers.index("Status")
                suite_col = headers.index("Suite")
                case_col = headers.index("Test case ID")
                title_col = headers.index("Title")
                failure_col = headers.index("Failure detail")
                for row in rows[1:]:
                    if len(row) <= status_col or str(row[status_col] or "").strip().lower() != "fail":
                        continue
                    failed_rows.append({
                        "sl": row[case_col],
                        "use_case": str(row[suite_col] or ""),
                        "question": f"{row[case_col] or ''} | {row[title_col] or ''}",
                        "reason": str(row[failure_col] or ""),
                        "timestamp": generated_at,
                    })
            except ValueError:
                pass

    for sheet_name in wb.sheetnames:
        if sheet_name == "Overview":
            continue
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if len(rows) < 3:
            continue

        headers = [str(h or "").strip() for h in rows[1]]
        if "Overall Status" not in headers:
            continue

        status_col = headers.index("Overall Status")
        reason_col = headers.index("AI Judge Reason") if "AI Judge Reason" in headers else None
        question_col = headers.index("Question") if "Question" in headers else None
        sl_col = headers.index("SL") if "SL" in headers else 0

        for row in rows[2:]:
            if not row or row[sl_col] is None:
                continue
            status = str(row[status_col] or "").strip().lower()
            if status != "fail":
                continue
            failed_rows.append({
                "sl": row[sl_col],
                "use_case": sheet_name,
                "question": str(row[question_col] or "") if question_col is not None else "",
                "reason": str(row[reason_col] or "") if reason_col is not None else "",
                "timestamp": generated_at,
            })

    wb.close()
    metrics["pass_rate"] = round(metrics["passed"] / metrics["total"] * 100, 1) if metrics["total"] else 0.0
    return {
        "metrics": metrics,
        "failed_rows": failed_rows,
        "generated_at": generated_at,
        "use_case_results": use_case_results,
        "use_case_total": use_case_total,
    }


def _report_url(report_filename: str = "", report_path: str = "") -> str:
    """Resolve a downloadable report URL — uploads the actual file to S3 first."""
    if report_path and os.path.isfile(report_path) and _env_bool("UPLOAD_TO_S3"):
        uploaded = _upload_report_to_s3(report_path)
        if uploaded:
            return uploaded

    excel_url = os.getenv("REPORT_EXCEL_URL", "").strip()
    if excel_url:
        return excel_url

    base = os.getenv("REPORT_BASE_URL", "").strip().rstrip("/")
    if base and report_filename:
        from urllib.parse import quote
        return f"{base}/{quote(report_filename)}"
    return ""


def _upload_report_to_s3(report_path: str) -> str:
    """Upload the Excel report to S3 and return a presigned download URL."""
    bucket = os.getenv("S3_BUCKET", "").strip()
    region = os.getenv("AWS_REGION", "").strip()
    prefix = os.getenv("S3_PREFIX", "").strip()
    if prefix and not prefix.endswith("/"):
        prefix = f"{prefix}/"

    if not bucket or not region:
        logger.warning("UPLOAD_TO_S3=true but S3_BUCKET or AWS_REGION is missing")
        return ""

    filename = os.path.basename(report_path)
    key = f"{prefix}{filename}"

    try:
        import boto3
        from botocore.config import Config as BotoConfig

        s3 = boto3.client(
            "s3",
            region_name=region,
            config=BotoConfig(retries={"mode": "standard", "max_attempts": 5}),
        )
        s3.upload_file(
            report_path,
            bucket,
            key,
            ExtraArgs={
                "ContentType": (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                ),
            },
        )
        expires = int(os.getenv("S3_PRESIGN_EXPIRES_SEC", str(60 * 60 * 24)))
        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": bucket,
                "Key": key,
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
            },
            ExpiresIn=expires,
        )
        logger.info(f"Report uploaded to s3://{bucket}/{key} — download URL generated")
        return url
    except Exception as exc:
        logger.error(f"S3 report upload failed: {exc}")
        return ""


def _load_last_run() -> Optional[float]:
    try:
        if os.path.exists(_LAST_RUN_FILE):
            with open(_LAST_RUN_FILE) as f:
                return json.load(f).get("pass_rate")
    except Exception:
        pass
    return None


def _save_last_run(pass_rate: float) -> None:
    try:
        os.makedirs(os.path.dirname(_LAST_RUN_FILE), exist_ok=True)
        with open(_LAST_RUN_FILE, "w") as f:
            json.dump({"pass_rate": pass_rate, "timestamp": datetime.now().isoformat()}, f)
    except Exception:
        pass


def _vs_last_run_badge(current: float) -> Optional[str]:
    prev = _load_last_run()
    if prev is None:
        return None
    delta = round(current - prev, 1)
    if delta > 0:
        return f"↗ +{delta}% vs last run"
    if delta < 0:
        return f"↘ {delta}% vs last run"
    return f"→ No change vs last run"


def _top_issues(results: List[Dict], max_issues: int = 5) -> List[Dict]:
    """Return failing / partial use cases sorted by severity, with top reason."""
    ordered = [uc for uc in _USE_CASE_ORDER if any(r.get("use_case") == uc for r in results)]
    for uc in dict.fromkeys(r.get("use_case", "") for r in results):
        if uc not in ordered:
            ordered.append(uc)

    issues = []
    for uc in ordered:
        uc_res  = [r for r in results if r.get("use_case") == uc]
        total_u = len(uc_res)
        pass_u  = sum(1 for r in uc_res if (r.get("overall_status") or "").lower() == "pass")

        if pass_u == total_u:
            continue  # all passed — no issue

        failed_res = [r for r in uc_res if (r.get("overall_status") or "").lower() != "pass"]
        reasons    = [
            (r.get("ai_judge_reason") or r.get("error") or "").strip()[:80]
            for r in failed_res
            if (r.get("ai_judge_reason") or r.get("error") or "").strip()
        ]
        top_reason = Counter(reasons).most_common(1)[0][0] if reasons else "Failures detected"

        code     = _SHORT_CODE.get(uc) or (failed_res[0].get("code") if failed_res else uc[:12])
        severity = "Fail" if pass_u == 0 else "Partial"

        issues.append({
            "code":     code,
            "reason":   top_reason,
            "severity": severity,
        })

    issues.sort(key=lambda x: 0 if x["severity"] == "Fail" else 1)
    return issues[:max_issues]


# ── Payload builder ───────────────────────────────────────────────────────────

def build_payload(
    results:         List[Dict],
    report_filename: str = "",
    report_url:      str = "",
    excel_data:      Optional[Dict] = None,
    start_time:      Optional[datetime] = None,
    end_time:        Optional[datetime] = None,
    run_id:          Optional[int] = None,
) -> Dict:
    if excel_data and excel_data.get("metrics") and excel_data["metrics"].get("total"):
        m = dict(excel_data["metrics"])
    else:
        m = _compute(results)

    now = end_time or datetime.now()
    report_url = report_url or _report_url(report_filename, report_path="")

    blocks: List[Dict] = []

    # ── Header ─────────────────────────────────────────────────────────────────
    blocks.append({
        "type": "header",
        "text": {
            "type": "plain_text",
            "text": _alert_title(m["failed"], m["pass_rate"]),
            "emoji": True,
        },
    })

    # ── Greeting + metrics + run summary ───────────────────────────────────────
    blocks.append({
        "type": "section",
        "text": {
            "type": "mrkdwn",
            "text": (
                "Hey Team,\n\n"
                "Sharing today's MahaVistaar Testing report 😃\n\n"
                f"Total Test Cases : {m['total']}\n"
                f"Total Passed TC  : {m['passed']}\n"
                f"Total Failed TC    : {m['failed']}"
            ),
        },
    })

    # ── Failed use cases summary ───────────────────────────────────────────────
    failed_rows = (excel_data or {}).get("failed_rows") or []
    if not failed_rows and m["failed"] > 0:
        for r in results:
            if (r.get("overall_status") or "").lower() != "fail":
                continue
            failed_rows.append({
                "sl": r.get("sl", len(failed_rows) + 1),
                "use_case": r.get("use_case", "Unknown"),
                "question": (r.get("question") or "")[:80],
                "reason": (r.get("ai_judge_reason") or r.get("error") or "")[:100],
                "timestamp": now.strftime("%Y-%m-%d %H:%M"),
            })

    if failed_rows:
        use_case_counts = Counter(
            row.get("use_case", "Unknown") for row in failed_rows
        )
        lines = [
            f"• {_USE_CASE_DISPLAY.get(uc, uc)} — *{count} failed*"
            for uc, count in use_case_counts.most_common()
        ]
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*Here is the report on the failed TC based on each use case:*\n" + "\n".join(lines),
            },
        })

    # ── Excel report button ───────────────────────────────────────────────────
    if report_url:
        blocks.append({
            "type": "actions",
            "elements": [{
                "type": "button",
                "text": {
                    "type": "plain_text",
                    "text": "⌘  Full details in the Excel report",
                    "emoji": False,
                },
                "url": report_url,
                "style": "primary",
            }],
        })

    fallback = (
        f"MahaVistaar QA — {m['passed']}/{m['total']} passed ({m['pass_rate']}%)"
        + (f" | Report: {report_url}" if report_url else "")
    )

    payload = {"text": fallback, "blocks": blocks}
    payload.update(_app_branding())
    return payload


def _post_payload(payload: Dict) -> bool:
    """Send via Slack Bot API (app message) or incoming webhook."""
    bot_token = os.getenv("SLACK_BOT_TOKEN", "").strip()
    channel   = os.getenv("SLACK_CHANNEL_ID", "").strip()

    if bot_token and channel:
        api_body = {
            "channel": channel,
            "text": payload.get("text", "Automation report"),
            "blocks": payload.get("blocks", []),
            "unfurl_links": False,
            "unfurl_media": False,
        }
        try:
            req = urllib.request.Request(
                "https://slack.com/api/chat.postMessage",
                data=json.dumps(api_body).encode("utf-8"),
                headers={
                    "Content-Type": "application/json; charset=utf-8",
                    "Authorization": f"Bearer {bot_token}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if body.get("ok"):
                    logger.info("Slack app alert sent successfully")
                    return True
                logger.warning(f"Slack API error: {body.get('error', 'unknown')}")
                return False
        except Exception as exc:
            logger.error(f"Slack bot API failed: {exc}")
            return False

    webhook = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not webhook:
        logger.warning("Set SLACK_BOT_TOKEN + SLACK_CHANNEL_ID or SLACK_WEBHOOK_URL")
        return False

    try:
        req = urllib.request.Request(
            webhook,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                logger.info("Slack webhook alert sent successfully")
                return True
            logger.warning(f"Slack webhook returned HTTP {resp.status}")
            return False
    except Exception as exc:
        logger.error(f"Slack webhook failed: {exc}")
        return False


# ── Public API ────────────────────────────────────────────────────────────────

def send(
    results:     List[Dict],
    report_path: str = "",
    start_time:  Optional[datetime] = None,
    end_time:    Optional[datetime] = None,
    run_id:      Optional[int] = None,
) -> bool:
    """
    Post the Block Kit alert to Slack as an App message.
    Uses SLACK_BOT_TOKEN + SLACK_CHANNEL_ID when set, else SLACK_WEBHOOK_URL.
    Returns True on success, False if credentials missing or call fails.
    """
    bot_token = os.getenv("SLACK_BOT_TOKEN", "").strip()
    channel   = os.getenv("SLACK_CHANNEL_ID", "").strip()
    webhook   = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not ((bot_token and channel) or webhook):
        logger.warning(
            "Slack not configured — set SLACK_BOT_TOKEN + SLACK_CHANNEL_ID "
            "or SLACK_WEBHOOK_URL"
        )
        return False

    excel_data = None
    if report_path and os.path.isfile(report_path):
        excel_data = _parse_excel_report(report_path)
    if excel_data and excel_data.get("metrics") and excel_data["metrics"].get("total"):
        m = dict(excel_data["metrics"])
        logger.info(
            f"Loaded report from sheet: {m['total']} tests, "
            f"{len(excel_data.get('failed_rows', []))} failures"
        )
    else:
        m = _compute(results)

    _save_last_run(m["pass_rate"])

    filename   = os.path.basename(report_path) if report_path else ""
    report_url = _report_url(filename, report_path=report_path)
    payload    = build_payload(
        results,
        report_filename=filename,
        report_url=report_url,
        excel_data=excel_data,
        start_time=start_time,
        end_time=end_time or datetime.now(),
        run_id=run_id,
    )

    return _post_payload(payload)


# ── CLI test ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    """
    Send a test Slack alert with dummy data to verify the webhook and layout.

    Usage:
        python -m src.utils.slack_notifier
    """
    from datetime import timedelta
    from dotenv import load_dotenv
    load_dotenv()

    _start = datetime(2026, 5, 24, 16, 58, 4)
    _end   = datetime(2026, 5, 24, 17, 19, 5)

    _mock_results = [
        # Scheme Info — mixed
        *[{"use_case": "Scheme Information", "code": "KCC",   "language": "en", "overall_status": "Pass", "tts_status": "Pass", "judge_verdict": "Pass", "judge_reason": "Response includes eligibility and interest rates with source.", "duration_sec": 4.1}] * 4,
        *[{"use_case": "Scheme Information", "code": "SATHI", "language": "en", "overall_status": "Fail", "tts_status": "Fail", "judge_verdict": "Fail", "judge_reason": "No source citation in response", "duration_sec": 3.8}] * 2,
        *[{"use_case": "Scheme Information", "code": "PKVY",  "language": "hi", "overall_status": "Fail", "tts_status": "Skipped", "judge_verdict": "Fail", "judge_reason": "No data returned from knowledge base", "duration_sec": 5.2}] * 2,
        # Mandi — all pass
        *[{"use_case": "Agmarknet Mandi Price", "code": "MANDI", "language": "en", "overall_status": "Pass", "tts_status": "Pass", "judge_verdict": "Pass", "judge_reason": "Mandi price provided with source.", "duration_sec": 3.5}] * 3,
        *[{"use_case": "Agmarknet Mandi Price", "code": "MANDI", "language": "hi", "overall_status": "Pass", "tts_status": "Pass", "judge_verdict": "Pass", "judge_reason": "Mandi price provided with source.", "duration_sec": 4.0}] * 3,
        # Weather — all pass
        *[{"use_case": "Weather Forecast", "code": "WEATHER", "language": "en", "overall_status": "Pass", "tts_status": "Pass", "judge_verdict": "Pass", "judge_reason": "Weather data with IMD citation.", "duration_sec": 3.2}] * 6,
        # GFR — partial
        {"use_case": "GFR", "code": "GFR", "language": "en", "overall_status": "Pass",  "tts_status": "Pass",    "judge_verdict": "Pass", "judge_reason": "GFR recommendation provided.", "duration_sec": 6.1},
        {"use_case": "GFR", "code": "GFR", "language": "hi", "overall_status": "Fail",  "tts_status": "Fail",    "judge_verdict": "Fail", "judge_reason": "Organic recommendation missing", "duration_sec": 5.8},
        # PMFBY Claim — partial
        {"use_case": "PMFBY Claim Status",   "code": "PMFBY_CLAIM", "language": "en", "overall_status": "Pass", "tts_status": "Pass", "judge_verdict": "Pass", "judge_reason": "Claim status retrieved.", "duration_sec": 7.3},
        {"use_case": "PMFBY Claim Status",   "code": "PMFBY_CLAIM", "language": "hi", "overall_status": "Fail", "tts_status": "Skipped", "judge_verdict": "Fail", "judge_reason": "EN passed, HI turn 3 failed", "duration_sec": 8.1},
    ]

    _report_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "reports",
        "MAHAVISTAAR_TEST_RESULTS (24-05-2026).xlsx",
    )

    # Use actual sheet data when the report file exists; empty results list is fine
    _results = []
    if os.path.isfile(_report_file):
        print(f"Using report file: {_report_file}")
    else:
        print("Report file not found — using mock results")
        _results = _mock_results

    print("Sending test Slack alert…")
    ok = send(
        _results,
        report_path=_report_file if os.path.isfile(_report_file) else "",
        start_time=_start,
        end_time=_end,
        run_id=14,
    )
    print("✅ Sent successfully" if ok else "❌ Failed — check SLACK_WEBHOOK_URL in .env")
