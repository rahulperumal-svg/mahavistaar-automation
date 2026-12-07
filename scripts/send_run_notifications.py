#!/usr/bin/env python3
"""
Send Slack + email using the latest MAHAVISTAAR_TEST_RESULTS Excel report.

Called from cron-run-tests.sh after pytest and optional S3 upload.
Set REPORT_EXCEL_URL in the environment for the download link in messages.
"""

from __future__ import annotations

import glob
import os
import sys
from datetime import datetime


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _latest_report_path(root: str) -> str:
    patterns = [
        os.path.join(root, "reports", "MAHAVISTAAR_TEST_RESULTS*.xlsx"),
        os.path.join(root, "MAHAVISTAAR_TEST_RESULTS*.xlsx"),
    ]
    paths: list[str] = []
    for pattern in patterns:
        paths.extend(glob.glob(pattern))
    if not paths:
        return ""
    paths.sort(key=os.path.getmtime, reverse=True)
    return paths[0]


def main() -> int:
    root = sys.argv[1] if len(sys.argv) > 1 else _project_root()
    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from dotenv import load_dotenv

        load_dotenv(os.path.join(root, ".env"))
    except ImportError:
        pass

    report_path = _latest_report_path(root)
    if not report_path:
        print("[NOTIFY] No MAHAVISTAAR_TEST_RESULTS*.xlsx found - skipped", file=sys.stderr)
        return 1

    start_s = os.getenv("RUN_STARTED_AT", "").strip()
    end_s = os.getenv("RUN_FINISHED_AT", "").strip()
    start_time = None
    end_time = None
    for val, attr in ((start_s, "start_time"), (end_s, "end_time")):
        if not val:
            continue
        try:
            parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
            if attr == "start_time":
                start_time = parsed
            else:
                end_time = parsed
        except ValueError:
            pass

    from src.utils.email_notifier import send as email_send
    from src.utils.slack_notifier import send as slack_send

    print(f"[NOTIFY] Report: {report_path}")
    slack_ok = slack_send([], report_path=report_path, start_time=start_time, end_time=end_time)
    print(f"[NOTIFY] Slack: {'sent' if slack_ok else 'FAILED'}")
    email_ok = email_send([], report_path=report_path, start_time=start_time, end_time=end_time)
    print(f"[NOTIFY] Email: {'sent' if email_ok else 'FAILED'}")
    if slack_ok or email_ok:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
