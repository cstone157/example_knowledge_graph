#!/bin/bash
set -euo pipefail

/scripts/run-migrations.sh &

exec /startup/docker-entrypoint.sh "$@"