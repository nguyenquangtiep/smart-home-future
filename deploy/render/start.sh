#!/bin/sh
# Public demo start: schema migration, then the gated synthetic seed (only when explicitly
# enabled), then the server on the port Render provides. Any failure stops the container, so a
# broken seed is visible in the deploy log instead of serving an empty or wrong database.
set -eu

python -m smarthome.persistence upgrade

if [ "${SMARTHOME_DEMO_SEED_ENABLED:-false}" = "true" ]; then
  python -m smarthome.persistence seed-public-demo
fi

exec python -m smarthome.api.server --host 0.0.0.0 --port "${PORT:-10000}"
