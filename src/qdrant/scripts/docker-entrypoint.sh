#!/usr/bin/env bash
set -euo pipefail

# Propagate Qdrant's native service env vars to init_qdrant.sh if present
export QDRANT_URL="${QDRANT_URL:-http://127.0.0.1:${QDRANT__SERVICE__HTTP_PORT:-6333}}"
export QDRANT_API_KEY="${QDRANT_API_KEY:-${QDRANT__SERVICE__API_KEY:-}}"

# Start Qdrant in the background using the official entrypoint
/qdrant/entrypoint.sh "$@" &
QDRANT_PID=$!

cleanup() {
  if kill -0 "$QDRANT_PID" 2>/dev/null; then
    kill -TERM "$QDRANT_PID" 2>/dev/null || true
    wait "$QDRANT_PID" 2>/dev/null || true
  fi
}
trap cleanup SIGTERM SIGINT

# Wait for readiness and initialize collections/indexes
if ! /scripts/init_qdrant.sh; then
  echo "Error: Qdrant initialization failed; shutting down." >&2
  cleanup
  exit 1
fi

# Keep Qdrant in the foreground
wait "$QDRANT_PID"