#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
mkdir -p logs

export LOGURU_AUTOINIT=False
export PYDANTIC_AI_NO_BANNER=1

exec flock --nonblock --conflict-exit-code 75 "$root/logs/daily-report.lock" \
    "$root/.venv/bin/python" -B -m scripts.run_daily_report --target both --email
