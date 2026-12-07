"""Run MahaVistaar tests and save reports in a directory unique to this run."""

import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import which
from urllib.parse import urlsplit
from uuid import uuid4

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def read_counts(junit_report: Path) -> dict[str, int] | None:
    if not junit_report.is_file():
        return None

    try:
        suite = ET.parse(junit_report).getroot().find("testsuite")
        if suite is None:
            return None
        total = int(suite.attrib["tests"])
        failed = int(suite.attrib["failures"])
        errors = int(suite.attrib["errors"])
        skipped = int(suite.attrib["skipped"])
    except (ET.ParseError, OSError, KeyError, ValueError):
        return None

    return {
        "total": total,
        "passed": total - failed - errors - skipped,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
    }


def write_dashboard(case_results: Path, output: Path, started_at: datetime, log, *, target: str = "") -> None:
    runtime_dir = Path(os.getenv("MH_WORKBOOK_RUNTIME", str(ROOT / "reports" / ".workbook-runtime")))
    modules = runtime_dir / "node_modules"
    bundled_node = modules.resolve().parent / "bin" / ("node.exe" if os.name == "nt" else "node")
    node = str(bundled_node) if bundled_node.is_file() else which("node")
    if not node or not modules.is_dir():
        log.write("Dashboard workbook runtime is unavailable. The standard Excel report is retained.\n")
        return
    started_label = started_at.strftime("%d %b %Y %H:%M IST")
    if target:
        started_label = f"{target.upper()} | {started_label}"
    subprocess.run(
        [
            node, str(ROOT / "scripts" / "write_daily_workbook.mjs"), str(runtime_dir.resolve()),
            str(case_results), str(output), started_label,
        ],
        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True,
    )


def run_target(target: str, chat_url: str, token: str, suite: str) -> tuple[int, dict]:
    started_at = datetime.now(IST)
    stamp = f"{started_at:%Y-%m-%d_%H-%M-%S}_{uuid4().hex[:8]}"
    run_dir = ROOT / "reports" / "daily" / target / stamp
    report_dir = run_dir / "reports"
    report_dir.mkdir(parents=True)
    print(f"Run folder: {run_dir}", flush=True)

    junit_report = report_dir / "junit.xml"
    html_report = report_dir / "report.html"
    report_date = f"{started_at:%d-%m-%Y}"
    excel_report = report_dir / f"MAHAVISTAAR_TEST_RESULTS ({report_date}).xlsx"
    dashboard = report_dir / f"VISTAAR_TEST_RESULTS_{target.upper()} ({report_date}).xlsx"
    case_results = run_dir / "case-results.json"
    judged_results = run_dir / "case-results-judged.json"
    log_path = run_dir / "pytest-console.log"

    env = os.environ.copy()
    env.update(
        CHAT_URL=chat_url,
        CHAT_TOKEN=token,
        HEADLESS="true",
        CRON_RUN="1",
        MH_RESULTS_DIR=str(report_dir),
        MH_RESULTS_DATE=report_date,
        MH_SCREENSHOT_DIR=str(report_dir / "screenshots"),
        MH_CASE_RESULTS_PATH=str(case_results),
        MH_CHECK_TTS="1",
        PYTHONIOENCODING="utf-8",
    )

    command = [
        sys.executable, "-m", "pytest",
        "-c", str(ROOT / "pytest.ini"),
        "--html", str(html_report),
        "--alluredir", str(report_dir / "allure-results"),
        "--junitxml", str(junit_report),
        "-p", "no:cacheprovider",
    ]
    tests_path = ROOT / "src" / "tests"
    command.append(str(tests_path / "test_mh_external_apis.py" if suite == "external_apis" else tests_path))
    if suite == "smoke":
        command.extend(("-m", "smoke"))

    with log_path.open("w", encoding="utf-8") as log:
        try:
            exit_code = subprocess.run(
                command, cwd=run_dir, env=env, stdout=log, stderr=subprocess.STDOUT
            ).returncode
        except OSError as exc:
            log.write(f"Could not start pytest: {exc}\n")
            exit_code = 2
        if case_results.is_file():
            try:
                subprocess.run(
                    [
                        sys.executable, "-B", "-m", "scripts.grade_case_results",
                        str(case_results), str(judged_results), "--cache", str(run_dir / "judge-cache.json"),
                    ],
                    cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True,
                )
            except (OSError, subprocess.CalledProcessError) as exc:
                log.write(f"Could not finish grading the captured answers: {exc}\n")
            try:
                report_input = judged_results if judged_results.is_file() else case_results
                write_dashboard(report_input, dashboard, started_at, log, target=target)
            except (OSError, subprocess.CalledProcessError) as exc:
                log.write(f"Could not write the dashboard workbook: {exc}\n")

    counts = read_counts(junit_report)
    if counts is None or exit_code not in (0, 1):
        status = "error"
    else:
        status = "passed" if exit_code == 0 else "failed"

    artifacts = {
        "html": html_report,
        "excel": dashboard if dashboard.is_file() else excel_report,
        "standard_excel": excel_report,
        "junit": junit_report,
        "log": log_path,
        "case_results": judged_results if judged_results.is_file() else case_results,
    }
    summary = {
        "status": status,
        "suite": suite,
        "target": target,
        "target_host": urlsplit(chat_url).hostname,
        "started_at": started_at.isoformat(timespec="seconds"),
        "finished_at": datetime.now(IST).isoformat(timespec="seconds"),
        "pytest_exit_code": exit_code,
        "tests": counts,
        "reports": {
            name: str(path) if path.is_file() else None for name, path in artifacts.items()
        },
    }
    output = json.dumps(summary, indent=2)
    (run_dir / "summary.json").write_text(output + "\n", encoding="utf-8")
    print(output)
    return (2 if status == "error" else exit_code), summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("prod", "dev", "both"), default="prod")
    parser.add_argument("--email", action="store_true", help="Email the current Excel reports to EMAIL_TO over SMTP.")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--smoke", action="store_true", help="Run only the quick UI smoke tests.")
    selection.add_argument("--external-apis", action="store_true", help="Run only the 24 external API checks.")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    targets = {
        "prod": (os.getenv("CHAT_URL", "https://prodaskvistaar.mahapocra.gov.in/chat"), os.getenv("CHAT_TOKEN", "")),
        "dev": (os.getenv("DEV_CHAT_URL", "https://vistaar-dev.mahapocra.gov.in/"), os.getenv("DEV_CHAT_TOKEN", "")),
    }
    suite = "external_apis" if args.external_apis else "smoke" if args.smoke else "full"
    if args.target == "both":
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run_target, target, *settings, suite) for target, settings in targets.items()]
            runs = [job.result() for job in jobs]
    else:
        runs = [run_target(args.target, *targets[args.target], suite)]

    exit_code = max(code for code, _ in runs)
    if args.email:
        if not __package__:
            sys.path.insert(0, str(ROOT))
        from src.utils.email_notifier import send_daily_reports

        summaries = [summary for _, summary in runs]
        if not send_daily_reports(summaries):
            return max(exit_code, 2)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
