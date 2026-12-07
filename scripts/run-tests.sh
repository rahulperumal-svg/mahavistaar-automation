#!/usr/bin/env bash
# Run MahaVistaar tests directly using the project virtual environment.
# Slack + email notifications sent automatically by conftest.py at end of run.
#
# Manual run:
#   bash scripts/run-tests.sh
#
# Crontab (2 AM UTC = 7:30 AM IST, for testing):
#   0 2 * * * /home/ubuntu/mahavistaar-automation/scripts/run-tests.sh >> /home/ubuntu/mahavistaar-automation/logs/cron.log 2>&1
#
# Crontab (10 AM IST = 4:30 AM UTC, production):
#   30 4 * * * /home/ubuntu/mahavistaar-automation/scripts/run-tests.sh >> /home/ubuntu/mahavistaar-automation/logs/cron.log 2>&1

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

mkdir -p "$ROOT/logs" "$ROOT/reports"

log() { echo "$(TZ=Asia/Kolkata date '+%Y-%m-%d %H:%M:%S IST') $*"; }

# Load .env
if [[ -f "$ROOT/.env" ]]; then
    set -a; source "$ROOT/.env"; set +a
fi

export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
export HEADLESS=true

# Pick venv
if [[ -x "$ROOT/.venv/bin/python" ]]; then
    PYTHON="$ROOT/.venv/bin/python"
    PYTEST="$ROOT/.venv/bin/pytest"
elif [[ -x "$ROOT/venv/bin/python" ]]; then
    PYTHON="$ROOT/venv/bin/python"
    PYTEST="$ROOT/venv/bin/pytest"
else
    PYTHON="$(command -v python3)"
    PYTEST="$(command -v pytest)"
fi

log "=== MahaVistaar Test Run ==="
log "Python : $PYTHON"
log "Root   : $ROOT"

"$PYTEST"

log "=== Run complete ==="
