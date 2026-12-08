#!/bin/sh
# Public demo start: checks the allowed origin, then starts the server on the port Render
# provides. Migration and the gated demo seed happen inside the application, under the lock.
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

# Schema upgrade and the demo seed run inside the application, after it holds the database
# instance lock (see smarthome.api.main). Running them here would race the previous instance
# during a zero-downtime handover.
exec python -m smarthome.api.server --host 0.0.0.0 --port "${PORT:-10000}"
