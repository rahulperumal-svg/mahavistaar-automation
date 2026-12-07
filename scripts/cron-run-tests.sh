#!/usr/bin/env bash
# Scheduled automation: run pytest, write reports (see pytest.ini: reports/report.html, coverage, allure).
#
# Install on macOS/Linux crontab (every 2 minutes — quote paths if they contain spaces):
#   */2 * * * * "/home/ubuntu/mahavistaar-automation/scripts/cron-run-tests.sh" >> "/home/ubuntu/mahavistaar-automation/logs/cron-tests.log" 2>&1
#
# Cron uses a minimal PATH; this script prefers the project .venv or venv if present.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
# conftest skips Slack/email; this script sends one report after S3 upload
export CRON_RUN=1

log() {
  local msg="$*"
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $msg"
  if command -v logger >/dev/null 2>&1; then
    logger -t "kenpath-cron-tests" -- "$msg" || true
  fi
}

ist_now() {
  TZ="Asia/Kolkata" date +%Y-%m-%dT%H:%M:%S%z
}

slack_notify() {
  # Optional: send alerts to Slack when failures occur.
  # Configure in .env:
  #   SLACK_WEBHOOK_URL=...
  # Optional:
  #   SLACK_NOTIFY_DEBUG=true   (prints Slack HTTP status/response to logs)
  local text="$*"
  if [[ -z "${SLACK_WEBHOOK_URL:-}" ]]; then
    return 0
  fi
  if ! command -v curl >/dev/null 2>&1; then
    log "curl not found; cannot send Slack notification"
    return 0
  fi

  local payload
  # Use Python's JSON encoder to preserve real newlines correctly.
  if [[ -z "${PYTHON:-}" ]]; then
    if command -v python3 >/dev/null 2>&1; then
      PYTHON="$(command -v python3)"
    elif command -v python >/dev/null 2>&1; then
      PYTHON="$(command -v python)"
    else
      log "python not found; cannot safely JSON-encode Slack payload"
      return 0
    fi
  fi
  payload="$("$PYTHON" -c 'import json,sys; print(json.dumps({"text": sys.argv[1]}))' "$text")"

  local resp_file http_code
  resp_file="$(mktemp -t slack-webhook.XXXXXX)"
  http_code="$(curl -sS -o "$resp_file" -w "%{http_code}" -X POST -H "Content-Type: application/json" --data "$payload" "$SLACK_WEBHOOK_URL" || echo "000")"

  if [[ "${SLACK_NOTIFY_DEBUG:-false}" == "true" ]]; then
    log "Slack webhook HTTP $http_code response: $(tr -d '\n' <"$resp_file" 2>/dev/null || true)"
  fi

  if [[ "$http_code" != "200" ]]; then
    log "Slack notification failed (HTTP $http_code). Enable SLACK_NOTIFY_DEBUG=true for response details."
  fi
  rm -f "$resp_file" || true
}

email_notify() {
  # Send the same message via email using SMTP (Python).
  # Required env (recommended to keep in .env, not hardcode):
  #   SMTP_HOST=smtp.gmail.com (example)
  #   SMTP_PORT=587
  #   SMTP_USER=...
  #   SMTP_PASS=...
  #
  # Optional:
  #   EMAIL_FROM=vasanth@kenpath.io
  #   EMAIL_TO=pvasnth10102001@gmail.com
  #
  # Note: "From" must typically match/authenticate with SMTP provider; otherwise it may be rejected.
  local subject="$1"
  local body_text="$2"
  local body_html="$3"

  local email_from="${EMAIL_FROM:-vasanth@kenpath.io}"
  local email_to="${EMAIL_TO:-pvasnth10102001@gmail.com}"

  if [[ -z "${SMTP_HOST:-}" || -z "${SMTP_PORT:-}" || -z "${SMTP_USER:-}" || -z "${SMTP_PASS:-}" ]]; then
    log "SMTP not configured (SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASS); skipping email notification"
    return 0
  fi
  if [[ -z "${PYTHON:-}" ]]; then
    log "PYTHON not set; skipping email notification"
    return 0
  fi

  "$PYTHON" - "$subject" "$body_text" "$body_html" "$email_from" "$email_to" "$SMTP_HOST" "$SMTP_PORT" "$SMTP_USER" "$SMTP_PASS" <<'PY'
import smtplib
import ssl
import sys
from email.message import EmailMessage

subject, body_text, body_html, email_from, email_to, host, port_s, user, pw = sys.argv[1:]
port = int(port_s)

# Gmail app passwords are often pasted with spaces; strip them.
pw = pw.replace(" ", "")

msg = EmailMessage()
msg["Subject"] = subject
msg["From"] = email_from
msg["To"] = email_to
msg.set_content(body_text)
if body_html.strip():
    msg.add_alternative(body_html, subtype="html")

context = ssl.create_default_context()

def send_via_starttls() -> None:
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.ehlo()
        # For Gmail (587), STARTTLS is required for AUTH.
        s.starttls(context=context)
        s.ehlo()
        s.login(user, pw)
        s.send_message(msg)

def send_via_ssl() -> None:
    with smtplib.SMTP_SSL(host, port, timeout=30, context=context) as s:
        s.ehlo()
        s.login(user, pw)
        s.send_message(msg)

try:
    if port == 465:
        send_via_ssl()
    else:
        send_via_starttls()
except Exception as e:
    # Print a clear error but let the cron job continue (bash wraps caller with `|| true`).
    print(
        f"Email send failed via SMTP (host={host!r} port={port} user={user!r} from={email_from!r} to={email_to!r}): {e}",
        file=sys.stderr,
    )
    raise
PY
}

RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
SLACK_SENT=0
EMAIL_SENT=0

declare -i PYTEST_STATUS=0
declare -i S3_XLSX_OK=0
declare -i S3_HTML_OK=0
S3_XLSX_URL=""
S3_HTML_URL=""
S3_XLSX_PRESIGNED_URL=""
S3_HTML_PRESIGNED_URL=""
S3_NOTE=""
TEST_TOTAL=""
TEST_PASSED=""
TEST_FAILED=""
TEST_SKIPPED=""
CHECKS_TOTAL=""
CHECKS_PASSED=""
CHECKS_FAILED=""
CHECKS_SKIPPED=""

slack_link() {
  # Slack link markup: <url|label>
  # If url is empty, print a placeholder.
  local url="$1"
  local label="$2"
  if [[ -n "$url" ]]; then
    printf '<%s|%s>' "$url" "$label"
  else
    printf '%s' '<not available>'
  fi
}

email_markdown_link() {
  local url="$1"
  local label="$2"
  if [[ -n "$url" ]]; then
    printf '[%s](%s)' "$label" "$url"
  else
    printf '%s' '<not available>'
  fi
}

format_duration_hms() {
  local total_s="$1"
  local m s
  m="$(( total_s / 60 ))"
  s="$(( total_s % 60 ))"
  if (( m > 0 )); then
    printf '%d minutes %d seconds' "$m" "$s"
  else
    printf '%d seconds' "$s"
  fi
}

emit_api_result() {
  # Prints a single JSON line that the Flask API can parse.
  # Output format:
  #   __AUTOMATION_RESULT__ { ...json... }
  local started_at="$1"
  local finished_at="$2"
  local duration_s="$3"
  local exit_code="$4"

  local excel_url="${S3_XLSX_PRESIGNED_URL:-}"
  local html_url="${S3_HTML_PRESIGNED_URL:-}"

  local py_bin="${PYTHON:-}"
  if [[ -z "$py_bin" ]]; then
    if command -v python3 >/dev/null 2>&1; then
      py_bin="python3"
    elif command -v python >/dev/null 2>&1; then
      py_bin="python"
    else
      py_bin=""
    fi
  fi

  # Use CHECKS_* (Excel-level) counts — same source of truth as email/Slack/DB.
  local emit_total="${CHECKS_TOTAL:-${TEST_TOTAL:-0}}"
  local emit_passed="${CHECKS_PASSED:-${TEST_PASSED:-0}}"
  local emit_failed="${CHECKS_FAILED:-${TEST_FAILED:-0}}"
  local emit_skipped="${CHECKS_SKIPPED:-${TEST_SKIPPED:-0}}"

  if [[ -z "$py_bin" ]]; then
    # Fallback: no Python — use exit_code only
    local passed_fb=false
    [[ "$exit_code" == "0" ]] && passed_fb=true
    echo "__AUTOMATION_RESULT__ {\"start_time\":\"$started_at\",\"end_time\":\"$finished_at\",\"passed\":$passed_fb,\"excel_presigned_url\":\"$excel_url\",\"html_presigned_url\":\"$html_url\",\"duration_seconds\":$duration_s,\"exit_code\":$exit_code,\"total_cases\":$emit_total,\"passed_cases\":$emit_passed,\"failed_cases\":$emit_failed}"
    return 0
  fi

  "$py_bin" - "$started_at" "$finished_at" "$duration_s" "$exit_code" "$excel_url" "$html_url" \
    "$emit_total" "$emit_passed" "$emit_failed" "$emit_skipped" <<'PY'
import json, sys

started_at, finished_at, duration_s, exit_code, excel_url, html_url, \
    total_cases, passed_cases, failed_cases, skipped_cases = sys.argv[1:]

def norm_url(u: str):
    u = (u or "").strip()
    return u if u else None

exit_code_i = int(exit_code)
total_i   = int(total_cases)
passed_i  = int(passed_cases)
failed_i  = int(failed_cases)
skipped_i = int(skipped_cases)

# Same rule used by DB insert and Slack/email:
# (passed + skipped) / total >= 95% → passed
if total_i > 0:
    pass_pct = (passed_i + skipped_i) / total_i * 100
else:
    # No Excel data — fall back to exit code
    pass_pct = 100.0 if exit_code_i == 0 else 0.0

passed = pass_pct >= 95

payload = {
    "start_time": started_at,
    "end_time": finished_at,
    "passed": passed,
    "pass_fail": "passed" if passed else "failed",
    "excel_presigned_url": norm_url(excel_url),
    "html_presigned_url": norm_url(html_url),
    "duration_seconds": int(duration_s),
    "exit_code": exit_code_i,
    "total_cases":  total_i,
    "passed_cases": passed_i,
    "failed_cases": failed_i,
}

print("__AUTOMATION_RESULT__ " + json.dumps(payload, separators=(",", ":"), ensure_ascii=True))
PY
}

send_report_notifications() {
  # Single Slack + email from MAHAVISTAAR_TEST_RESULTS.
  if [[ -z "${PYTHON:-}" ]]; then
    log "[NOTIFY] PYTHON not set — skipping report notifications"
    return 0
  fi
  export RUN_STARTED_AT="${STARTED_AT:-}"
  export RUN_FINISHED_AT="${1:-}"
  if [[ -n "${S3_XLSX_PRESIGNED_URL:-}" ]]; then
    export REPORT_EXCEL_URL="${S3_XLSX_PRESIGNED_URL}"
  fi
  log "[STEP 4/5] sending Slack + email (MahaVistaar report)"
  if "$PYTHON" "$ROOT/scripts/send_run_notifications.py" "$ROOT"; then
    SLACK_SENT=1
    EMAIL_SENT=1
    log "[STEP 4/5] report notifications sent"
  else
    log "[STEP 4/5] WARNING: report notifications failed or no Excel report found"
    # Allow failure handler to send a minimal alert if the report is missing.
  fi
}

send_success_summary() {
  local finished_at="$2"
  send_report_notifications "$finished_at"
}

send_failure_summary() {
  local reason="$1"
  local started_at="$2"
  local finished_at="$3"
  local duration_s="$4"
  local exit_code="$5"

  # Prefer the full VISTAAR Excel report (same format as success).
  send_report_notifications "$finished_at"
  if (( SLACK_SENT == 1 && EMAIL_SENT == 1 )); then
    return 0
  fi

  local run_date duration_human
  run_date="${started_at:0:10}"
  duration_human="$(format_duration_hms "$duration_s")"

  local required_action
  required_action="- Review the log file above to find which test case(s) failed, then re-run the job."

  # Build test result counts block (same as success email)
  local counts_block counts_block_html
  local _fp="${CHECKS_PASSED:-${TEST_PASSED:-}}"
  local _ff="${CHECKS_FAILED:-${TEST_FAILED:-}}"
  local _fs="${CHECKS_SKIPPED:-${TEST_SKIPPED:-}}"
  local _ft="${CHECKS_TOTAL:-${TEST_TOTAL:-}}"

  if [[ -n "$_ft" ]]; then
    counts_block="Test Results:
- Total:   ${_ft}
- Passed:  ${_fp:-0}
- Failed:  ${_ff:-0}
- Skipped: ${_fs:-0}"
    counts_block_html="<p><b>Test Results:</b></p>
<ul>
  <li>Total: ${_ft}</li>
  <li>Passed: ${_fp:-0}</li>
  <li style=\"color:red\"><b>Failed: ${_ff:-0}</b></li>
  <li>Skipped: ${_fs:-0}</li>
</ul>"
  else
    counts_block=""
    counts_block_html=""
  fi

  # Build failed test names block
  local failed_block="" failed_block_html="" _fname _fhtml_items
  if [[ -n "${FAILED_TEST_NAMES:-}" ]]; then
    _fhtml_items=""
    while IFS= read -r _fname; do
      [[ -z "$_fname" ]] && continue
      failed_block+="  - ${_fname}"$’\n’
      _fhtml_items+="<li>${_fname}</li>"
    done <<< "${FAILED_TEST_NAMES}"
    failed_block="Failed Use Cases:"$’\n’"${failed_block}"
    failed_block_html="<p><b>Failed Use Cases:</b></p><ul>${_fhtml_items}</ul>"
  fi

  local msg
  msg="$(cat <<EOF
Hi Team,

Today’s scheduled cron job FAILED.

Error:
- ${reason}

Run Details (IST):
- Date: ${run_date}
- Started: ${started_at}
- Finished: ${finished_at}
- Duration: ${duration_s}s
- Exit code: ${exit_code}
${counts_block:+
${counts_block}}${failed_block:+

${failed_block}}
Required action:
- Check logs: ${ROOT}/logs/cron-tests.log
${required_action}${S3_NOTE:+

⚠️  S3 note: ${S3_NOTE}}
EOF
)"

  if (( SLACK_SENT == 0 )); then
    slack_notify "$msg" && log "Failure Slack notification sent" || log "WARNING: Failure Slack notification failed"
    SLACK_SENT=1
  fi

  if (( EMAIL_SENT == 0 )); then
    local email_body_text email_body_html
    email_body_text="$(cat <<EOF
Hi Team,

Today’s scheduled cron job FAILED.

Error:
- ${reason}

Run Details (IST):
- Date: ${run_date}
- Started: ${started_at}
- Finished: ${finished_at}
- Duration: ${duration_human}
- Exit code: ${exit_code}
${counts_block:+
${counts_block}}${failed_block:+

${failed_block}}
Required action:
- Check logs: ${ROOT}/logs/cron-tests.log
${required_action}

Regards,
Vasanth
EOF
)"
    email_body_html="$(cat <<EOF
<p>Hi Team,</p>

<p>Today’s scheduled cron job <b style="color:red">FAILED</b>.</p>

<p><b>Error:</b><br/>${reason}</p>

<p><b>Run Details (IST):</b></p>
<ul>
  <li>Date: ${run_date}</li>
  <li>Started: ${started_at}</li>
  <li>Finished: ${finished_at}</li>
  <li>Duration: ${duration_human}</li>
  <li>Exit code: ${exit_code}</li>
</ul>

${counts_block_html}
${failed_block_html}
<p><b>Required action:</b><br/>
Check logs: <code>${ROOT}/logs/cron-tests.log</code><br/>
${required_action}</p>
${S3_NOTE:+<p>⚠️ <b>S3 note:</b> ${S3_NOTE}</p>}
<p>Regards,<br/>Vasanth</p>
EOF
)"
    email_notify "BH Vistaar – Daily Cron Job FAILED" "$email_body_text" "$email_body_html" \
      && log "Failure email notification sent" \
      || log "WARNING: Failure email notification failed"
    EMAIL_SENT=1
  fi
}

db_insert_run() {
  local start_time="$1"
  local end_time="$2"
  local duration_s="$3"
  local excel_url="$4"
  local total_cases="${5:-0}"
  local passed_cases="${6:-0}"
  local failed_cases="${7:-0}"
  local triggered_by="${TRIGGERED_BY:-cron_job}"

  if [[ -z "${PYTHON:-}" ]]; then
    log "[DB] Python not found — skipping DB insert"
    return 0
  fi

  log "[DB] inserting run record into PostgreSQL (total=${total_cases} passed=${passed_cases} failed=${failed_cases})"

  "$PYTHON" - "$start_time" "$end_time" "$duration_s" "$excel_url" \
    "$triggered_by" "$total_cases" "$passed_cases" "$failed_cases" "$ROOT" <<'PY'
import os, sys, psycopg2
from pathlib import Path

start_time, end_time, duration_s, excel_url, \
    triggered_by, total_cases, passed_cases, failed_cases, root = sys.argv[1:]

# ── Read DB credentials directly from .env file ────────────────────────────
# IMPORTANT: do NOT rely on os.environ for DB_PASSWORD.
# `source .env` in bash mangles special chars like $ and & in the password.
# Reading the file directly in Python bypasses bash and gets the exact value.
def _read_dotenv(root: str) -> dict:
    env_file = Path(root) / ".env"
    result = {}
    if not env_file.exists():
        return result
    for raw in env_file.read_text(errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        result[key.strip()] = val.strip().strip("'\"")
    return result

dotenv = _read_dotenv(root)

def _cfg(key: str, default: str = "") -> str:
    return dotenv.get(key) or os.environ.get(key, default)

db_host     = _cfg("DB_HOST", "localhost")
db_port     = int(_cfg("DB_PORT", "5432"))
db_name     = _cfg("DB_NAME", "automation_reports")
db_user     = _cfg("DB_USER", "postgres")
db_password = _cfg("DB_PASSWORD", "")
db_table    = _cfg("DB_TABLE", "automation_runs")

# ── Validate S3 URL ────────────────────────────────────────────────────────
excel_url = excel_url.strip() if excel_url else ""
if "amazonaws.com" not in excel_url and "s3.kenpath" not in excel_url:
    excel_url = None

# ── Compute status from counts ─────────────────────────────────────────────
# Skipped counts as pass. Threshold: (passed + skipped) / total >= 95% → "passed".
total_i   = int(total_cases)
passed_i  = int(passed_cases)
failed_i  = int(failed_cases)
skipped_i = total_i - passed_i - failed_i  # derive skipped from totals
if total_i > 0:
    pass_pct = (passed_i + max(skipped_i, 0)) / total_i * 100
else:
    pass_pct = 0
status    = "passed" if pass_pct >= 95 else "failed"

# ── Insert ─────────────────────────────────────────────────────────────────
try:
    conn = psycopg2.connect(
        host=db_host, port=db_port, dbname=db_name,
        user=db_user, password=db_password, connect_timeout=10,
    )
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""INSERT INTO {db_table}
                    (start_time, end_time, time_taken_seconds, excel_sheet_url,
                     triggered_by, suite, total_cases, passed_cases, failed_cases, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    start_time, end_time, int(duration_s), excel_url,
                    triggered_by, "BH Vistaar",
                    total_i, passed_i, failed_i, status,
                ),
            )
    conn.close()
    print(f"[DB] inserted_into_db: true  (total={total_i} passed={passed_i} failed={failed_i} status={status})")
except Exception as e:
    print(f"[DB] inserted_into_db: false — {e}", file=sys.stderr)
    sys.exit(1)
PY
}

on_exit() {
  local exit_code=$?
  local finished_at duration_s
  finished_at="$(ist_now)"
  duration_s="$(( $(date +%s) - START_EPOCH ))"

  # Always emit machine-readable result for the API.
  # Any slack/email failures should not block this output.
  emit_api_result "$STARTED_AT" "$finished_at" "$duration_s" "$exit_code" || true

  # Insert run record into DB — skip if triggered via API (API handles its own insert).
  # Use CHECKS_* (Excel-level counts) to match what email/Slack reports.
  # Fall back to TEST_* if Excel parsing didn't run (e.g. pytest crash).
  local db_total="${CHECKS_TOTAL:-${TEST_TOTAL:-0}}"
  local db_passed="${CHECKS_PASSED:-${TEST_PASSED:-0}}"
  local db_failed="${CHECKS_FAILED:-${TEST_FAILED:-0}}"

  db_insert_run \
    "$STARTED_AT" "$finished_at" "$duration_s" "${S3_XLSX_PRESIGNED_URL:-}" \
    "$db_total" "$db_passed" "$db_failed" || true

  # ── Determine effective pass/fail using Excel counts (same logic as DB) ────
  # Pytest exit code 1 simply means "at least one test assertion failed" — but
  # session teardown errors, fixture errors, or edge-case pytest internals can
  # also produce exit code 1 even when every test case passed in the Excel sheet.
  #
  # The source of truth is the Excel 5-check counts, NOT the raw pytest exit code.
  # This keeps Slack/email consistent with the dashboard (DB uses pass-rate >= 95%).
  local _eff_passed _eff_failed _eff_skipped _eff_total _eff_pass_skipped _eff_pass_pct is_failure
  _eff_passed="${CHECKS_PASSED:-${TEST_PASSED:-0}}"
  _eff_failed="${CHECKS_FAILED:-${TEST_FAILED:-0}}"
  _eff_skipped="${CHECKS_SKIPPED:-${TEST_SKIPPED:-0}}"
  _eff_total=$(( _eff_passed + _eff_failed + _eff_skipped ))
  # Skipped counts as pass — threshold: (passed + skipped) / total >= 95%
  _eff_pass_skipped=$(( _eff_passed + _eff_skipped ))

  if (( exit_code > 1 )); then
    # Critical crash (exit 2-5: collection error, no tests found, interrupted, etc.)
    is_failure=1
  elif (( _eff_total == 0 )); then
    # No Excel data — fall back to raw exit code
    is_failure=$(( exit_code != 0 ? 1 : 0 ))
  else
    # (passed + skipped) / total >= 95% → success, otherwise failure
    _eff_pass_pct=$(( _eff_pass_skipped * 100 / _eff_total ))
    is_failure=$(( _eff_pass_pct < 95 ? 1 : 0 ))
  fi

  if (( is_failure == 1 )); then
    # Send failure Slack + email (send_failure_summary handles both)
    send_failure_summary "Script exited with non-zero status." "$STARTED_AT" "$finished_at" "$duration_s" "$exit_code"
    return 0
  fi

  # Success path — send Slack + email
  send_success_summary "$STARTED_AT" "$finished_at" "$duration_s"
}

on_err() {
  local line_no="$1"
  local finished_at duration_s
  finished_at="$(ist_now)"
  duration_s="$(( $(date +%s) - START_EPOCH ))"
  send_failure_summary "Unexpected error at line ${line_no}." "$STARTED_AT" "$finished_at" "$duration_s" "1"
}

trap on_exit EXIT
trap 'on_err $LINENO' ERR
trap 'send_failure_summary "Job was stopped forcefully (SIGINT)." "$STARTED_AT" "$(ist_now)" "$(( $(date +%s) - START_EPOCH ))" "130"; exit 130' INT
trap 'send_failure_summary "Job was terminated (SIGTERM)." "$STARTED_AT" "$(ist_now)" "$(( $(date +%s) - START_EPOCH ))" "143"; exit 143' TERM

aws_cli() {
  # Cron often runs with a minimal PATH; try common macOS locations too.
  if [[ -n "${AWS_CLI:-}" && -x "${AWS_CLI}" ]]; then
    echo "${AWS_CLI}"
    return 0
  fi
  if command -v aws >/dev/null 2>&1; then
    command -v aws
    return 0
  fi
  if [[ -x "/opt/homebrew/bin/aws" ]]; then
    echo "/opt/homebrew/bin/aws"
    return 0
  fi
  if [[ -x "/usr/local/bin/aws" ]]; then
    echo "/usr/local/bin/aws"
    return 0
  fi
  return 1
}

# Load env vars (AWS creds, S3 settings, etc.) from project .env if present.
# Cron runs with a minimal environment, so this makes the job self-contained.
if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

STARTED_AT="$(ist_now)"
START_EPOCH="$(date +%s)"

if [[ -x "$ROOT/.venv/bin/pytest" ]]; then
  PYTEST="$ROOT/.venv/bin/pytest"
elif [[ -x "$ROOT/venv/bin/pytest" ]]; then
  PYTEST="$ROOT/venv/bin/pytest"
else
  PYTEST="pytest"
fi

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
elif [[ -x "$ROOT/venv/bin/python" ]]; then
  PYTHON="$ROOT/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  PYTHON="$(command -v python)"
else
  PYTHON=""
fi

mkdir -p "$ROOT/reports" "$ROOT/logs"

log "[STEP 1/5] pytest started"
STATUS=0
PYTEST_OUT_FILE="$(mktemp -t kenpath-pytest.XXXXXX)"
# Disable ERR trap and errexit during pytest so exit code 1 (some tests failed)
# does not fire on_err. pipefail is also cleared so the tee pipeline doesn't
# propagate a spurious non-zero status through the trap.
trap '' ERR
set +eo pipefail
"$PYTEST" 2>&1 | tee "$PYTEST_OUT_FILE"
STATUS="${PIPESTATUS[0]}"
set -eo pipefail
trap 'on_err $LINENO' ERR
PYTEST_STATUS="$STATUS"

# Parse pytest summary like:
# "== 62 passed, 62 skipped, 1 warning in 702.20s (0:11:42) =="
if [[ -n "${PYTHON:-}" ]]; then
  read -r TEST_PASSED TEST_FAILED TEST_SKIPPED < <(
    "$PYTHON" - "$PYTEST_OUT_FILE" <<'PY'
import re, sys
path = sys.argv[1]
passed = failed = skipped = 0
summary_line = ""
with open(path, "r", errors="ignore") as f:
    for line in f:
        if "passed" in line and " in " in line and line.strip().startswith("="):
            summary_line = line.strip()
if summary_line:
    def pick(key: str) -> int:
        m = re.search(rf"(\d+)\s+{re.escape(key)}\b", summary_line)
        return int(m.group(1)) if m else 0
    passed = pick("passed")
    failed = pick("failed") + pick("error") + pick("errors")
    skipped = pick("skipped")
print(passed, failed, skipped)
PY
  )
  TEST_TOTAL="$(( TEST_PASSED + TEST_FAILED + TEST_SKIPPED ))"
fi

log "[STEP 1/5] pytest finished — total=${TEST_TOTAL:-?} passed=${TEST_PASSED:-?} failed=${TEST_FAILED:-?} skipped=${TEST_SKIPPED:-?} exit=${STATUS}"

# Capture names of failed test cases from pytest output before deleting the file.
# Lines look like: FAILED tests/...::ClassName::test_method[param] - AssertionError: ...
FAILED_TEST_NAMES=""
if [[ -f "$PYTEST_OUT_FILE" ]]; then
  FAILED_TEST_NAMES="$(grep -E '^FAILED ' "$PYTEST_OUT_FILE" \
    | sed 's/^FAILED //' \
    | sed 's/ - .*//' \
    | sed 's/.*\[//' \
    | sed 's/\]//' \
    | head -30 || true)"
fi

rm -f "$PYTEST_OUT_FILE" >/dev/null 2>&1 || true
if (( STATUS != 0 )); then
  # Exit code 1 = some test cases failed — this is a normal outcome.
  # Do NOT exit early; continue to S3 upload, Slack, email, and DB insert
  # so the full run record (with pass/fail counts and Excel URL) is stored in DB.
  # Only exit early for critical pytest errors (exit code 2-5 = crash/no tests/etc.)
  if (( STATUS > 1 )); then
    log "[STEP 1/5] CRITICAL — pytest exited with status ${STATUS} (not a test failure — aborting)"
    send_failure_summary "pytest crashed (exit=${STATUS})." "$STARTED_AT" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(( $(date +%s) - START_EPOCH ))" "$STATUS"
    exit "$STATUS"
  fi
  log "[STEP 1/5] ${TEST_FAILED:-?} test case(s) failed — continuing to upload results and insert into DB"
fi

log "[STEP 2/5] parsing Excel report"
# Parse latest MAHAVISTAAR_TEST_RESULTS Overview metrics.
if [[ -n "${PYTHON:-}" ]]; then
  checks_summary="$("$PYTHON" - "$ROOT" <<'PY'
import glob
import os
import sys

root = sys.argv[1]
if root not in sys.path:
    sys.path.insert(0, root)

patterns = [
    os.path.join(root, "reports", "MAHAVISTAAR_TEST_RESULTS*.xlsx"),
    os.path.join(root, "MAHAVISTAAR_TEST_RESULTS*.xlsx"),
]
paths = []
for pattern in patterns:
    paths.extend(glob.glob(pattern))
if not paths:
    print("", "", "", "")
    raise SystemExit(0)

paths.sort(key=os.path.getmtime, reverse=True)
from src.utils.slack_notifier import _parse_excel_report

data = _parse_excel_report(paths[0]) or {}
m = data.get("metrics") or {}
total = int(m.get("total") or 0)
passed = int(m.get("passed") or 0)
failed = int(m.get("failed") or 0)
skipped = max(0, total - passed - failed)
print(total, passed, failed, skipped)
PY
)"
  read -r CHECKS_TOTAL CHECKS_PASSED CHECKS_FAILED CHECKS_SKIPPED <<<"$checks_summary"
fi

log "[STEP 2/5] Excel parsed — checks total=${CHECKS_TOTAL:-?} passed=${CHECKS_PASSED:-?} failed=${CHECKS_FAILED:-?} skipped=${CHECKS_SKIPPED:-?}"

# Optional: upload dated MahaVistaar reports to S3.
# Enable by setting: UPLOAD_TO_S3=true
# Required env (store in .env, do not hardcode here):
#   S3_BUCKET=...
#   AWS_REGION=...
#   S3_PREFIX=reports/   (must end with / if set)
if [[ "${UPLOAD_TO_S3:-false}" == "true" ]]; then
  : "${S3_BUCKET:?S3_BUCKET must be set when UPLOAD_TO_S3=true}"
  : "${AWS_REGION:?AWS_REGION must be set when UPLOAD_TO_S3=true}"
  S3_PREFIX="${S3_PREFIX:-}"

  log "[STEP 3/5] S3 upload started (bucket=$S3_BUCKET region=$AWS_REGION)"

  # NOTE: S3 upload failures are non-fatal — test results are already written to
  # Excel and DB. A network blip or credential expiry should NOT mark the whole
  # run as failed. We log a warning, set S3_NOTE, and continue to notifications.

  if AWS_BIN="$(aws_cli)"; then
    shopt -s nullglob
    xlsx_files=( "$ROOT"/reports/MAHAVISTAAR_TEST_RESULTS\ \(*\).xlsx "$ROOT"/MAHAVISTAAR_TEST_RESULTS\ \(*\).xlsx )
    html_files=( "$ROOT"/reports/report.html )
    shopt -u nullglob

    if (( ${#xlsx_files[@]} > 0 )); then
      latest_xlsx="$(ls -1t "${xlsx_files[@]}" 2>/dev/null | head -n 1 || true)"
      if [[ -n "${latest_xlsx:-}" ]]; then
        dest_xlsx="s3://$S3_BUCKET/${S3_PREFIX}$(basename "$latest_xlsx")"
        S3_XLSX_URL="$dest_xlsx"
        log "[STEP 3/5] uploading XLSX: $(basename "$latest_xlsx")"
        if "$AWS_BIN" s3 cp "$latest_xlsx" "$dest_xlsx" --region "$AWS_REGION" --only-show-errors; then
          log "[STEP 3/5] XLSX upload OK: $dest_xlsx"
          S3_XLSX_OK=1
          if presigned="$("$AWS_BIN" s3 presign "$dest_xlsx" --region "$AWS_REGION" --expires-in 86400 2>/dev/null)"; then
            S3_XLSX_PRESIGNED_URL="$presigned"
            log "[STEP 3/5] XLSX presigned URL generated (valid 24h)"
          else
            log "[STEP 3/5] WARNING: failed to generate presigned URL for XLSX — report link will be unavailable"
            S3_NOTE="S3 presigned URL generation failed for XLSX."
          fi
        else
          log "[STEP 3/5] WARNING: XLSX upload failed for $dest_xlsx — continuing without S3 report link"
          S3_NOTE="S3 upload failed for XLSX (${dest_xlsx}). Check AWS credentials / bucket policy."
        fi
      fi
    else
      log "[STEP 3/5] WARNING: no XLSX file found to upload"
      S3_NOTE="No XLSX results file found to upload."
    fi

    if (( ${#html_files[@]} > 0 )); then
      latest_html="$(ls -1t "${html_files[@]}" 2>/dev/null | head -n 1 || true)"
      if [[ -n "${latest_html:-}" ]]; then
        dest_html="s3://$S3_BUCKET/${S3_PREFIX}$(basename "$latest_html")"
        S3_HTML_URL="$dest_html"
        log "[STEP 3/5] uploading HTML: $(basename "$latest_html")"
        if "$AWS_BIN" s3 cp "$latest_html" "$dest_html" --region "$AWS_REGION" --only-show-errors; then
          log "[STEP 3/5] HTML upload OK: $dest_html"
          S3_HTML_OK=1
          if presigned="$("$AWS_BIN" s3 presign "$dest_html" --region "$AWS_REGION" --expires-in 86400 2>/dev/null)"; then
            S3_HTML_PRESIGNED_URL="$presigned"
            log "[STEP 3/5] HTML presigned URL generated (valid 24h)"
          else
            log "[STEP 3/5] WARNING: failed to generate presigned URL for HTML"
          fi
        else
          log "[STEP 3/5] WARNING: HTML upload failed for $dest_html — continuing"
          S3_NOTE="${S3_NOTE:+${S3_NOTE} }S3 upload failed for HTML (${dest_html})."
        fi
      fi
    else
      log "[STEP 3/5] WARNING: no HTML file found to upload"
    fi
  else
    log "[STEP 3/5] WARNING: aws CLI not found — skipping S3 upload"
    S3_NOTE="AWS CLI not found on this server. Install awscli or set AWS_CLI env var to the binary path."
  fi
else
  log "[STEP 3/5] S3 upload skipped (UPLOAD_TO_S3 is not true)"
fi

log "[STEP 4/5] sending Slack notification"
log "[STEP 5/5] sending email notification"

log "[STEP 5/5] all steps complete — run finished"
exit "$STATUS"
