#!/bin/sh
# Public demo start: schema migration, then the gated synthetic seed (only when explicitly
# enabled), then the server on the port Render provides. Any failure stops the container, so a
# broken seed is visible in the deploy log instead of serving an empty or wrong database.
set -eu

# The allowed Origin is this service's HTTPS address. Render provides it as RENDER_EXTERNAL_URL,
# so it always matches the real domain; a missing or non-HTTPS value stops the start.
origin="${SMARTHOME_ALLOWED_ORIGINS:-${RENDER_EXTERNAL_URL:-}}"
origin="${origin%/}"
case "$origin" in
  https://*) export SMARTHOME_ALLOWED_ORIGINS="$origin" ;;
  *)
    echo "refusing: set SMARTHOME_ALLOWED_ORIGINS or RENDER_EXTERNAL_URL to the https:// address" >&2
    exit 2
    ;;
esac

python -m smarthome.persistence upgrade

if [ "${SMARTHOME_DEMO_SEED_ENABLED:-false}" = "true" ]; then
  python -m smarthome.persistence seed-public-demo
fi

exec python -m smarthome.api.server --host 0.0.0.0 --port "${PORT:-10000}"
