#!/bin/bash
set -euo pipefail

PROJECT_ROOT="/home/ubuntu/mahavistaar-automation"
LOGS_DIR="$PROJECT_ROOT/logs"
REPORTS_DIR="$PROJECT_ROOT/reports"
LOG_FILE="$LOGS_DIR/cron-tests.log"

mkdir -p "$LOGS_DIR" "$REPORTS_DIR"
cd "$PROJECT_ROOT"
touch "$LOG_FILE"

export PYTHONPATH="$PROJECT_ROOT:${PYTHONPATH:-}"
export CRON_RUN=1

if [[ -x "$PROJECT_ROOT/venv/bin/python" ]]; then
  PYTHON="$PROJECT_ROOT/venv/bin/python"
elif [[ -x "$PROJECT_ROOT/.venv/bin/python" ]]; then
  PYTHON="$PROJECT_ROOT/.venv/bin/python"
else
  PYTHON="python3"
fi

if [[ -x "$PROJECT_ROOT/venv/bin/pytest" ]]; then
  PYTEST="$PROJECT_ROOT/venv/bin/pytest"
elif [[ -x "$PROJECT_ROOT/.venv/bin/pytest" ]]; then
  PYTEST="$PROJECT_ROOT/.venv/bin/pytest"
else
  PYTEST="pytest"
fi

export PYTHON
export PYTEST

if [[ -f "$PROJECT_ROOT/.env" ]]; then
  set -a
  source "$PROJECT_ROOT/.env"
  set +a
fi

bash "$PROJECT_ROOT/scripts/cron-run-tests.sh" >> "$LOG_FILE" 2>&1
exit $?
