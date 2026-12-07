#!/usr/bin/env bash
# Run the MahaVistaar test suite in a Docker container.
# Each run creates a named container — use `docker logs <name>` to inspect output.
#
# Usage (manual):
#   bash scripts/docker-run-tests.sh
#
# Crontab (2 AM UTC = 7:30 AM IST, for testing):
#   0 2 * * * /home/ubuntu/mahavistaar-automation/scripts/docker-run-tests.sh >> /home/ubuntu/mahavistaar-automation/logs/cron-docker.log 2>&1
#
# Crontab (10 AM IST = 4:30 AM UTC, production):
#   30 4 * * * /home/ubuntu/mahavistaar-automation/scripts/docker-run-tests.sh >> /home/ubuntu/mahavistaar-automation/logs/cron-docker.log 2>&1

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="mahavistaar-tests:latest"
CONTAINER_NAME="mahavistaar-$(TZ=Asia/Kolkata date +%Y%m%d-%H%M%S)"
LOG_DIR="$ROOT/logs"
REPORTS_DIR="$ROOT/reports"

mkdir -p "$LOG_DIR" "$REPORTS_DIR"

log() { echo "$(TZ=Asia/Kolkata date '+%Y-%m-%d %H:%M:%S IST') $*"; }

log "=== MahaVistaar Docker Test Run ==="
log "Container : $CONTAINER_NAME"
log "Image     : $IMAGE"
log "Reports   : $REPORTS_DIR"

log "Building image (picks up latest code from git pull)..."
docker build -t "$IMAGE" "$ROOT"
log "Image built."

log "Starting container..."

docker run \
    --name "$CONTAINER_NAME" \
    --env-file "$ROOT/.env" \
    -e HEADLESS=true \
    --shm-size=2g \
    -v "$REPORTS_DIR:/app/reports" \
    -v "$LOG_DIR:/app/logs" \
    "$IMAGE"

EXIT_CODE=$?

log "Container finished with exit code: $EXIT_CODE"
log "Container name : $CONTAINER_NAME"
log "View logs      : docker logs $CONTAINER_NAME"
log "Tail logs      : docker logs -f $CONTAINER_NAME"
log "Remove when done: docker rm $CONTAINER_NAME"

exit "$EXIT_CODE"
