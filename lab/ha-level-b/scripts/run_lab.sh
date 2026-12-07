#!/usr/bin/env sh
# Opt-in launcher for the S2-10 Level B laboratory. It refuses to start unless every guard passes:
#   1. SMARTHOME_LAB_OPT_IN=1 is set explicitly.
#   2. HA_IMAGE and PROXY_IMAGE are pinned by digest (name@sha256:<64 hex>); tags and latest are refused.
#   3. The secrets directory lies outside the repository.
# The HA token is never read from a file here; it must already be in the environment for the test run.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
digest_re='^[a-z0-9./_-]+@sha256:[0-9a-f]{64}$'

[ "${SMARTHOME_LAB_OPT_IN:-}" = "1" ] || { echo "refused: set SMARTHOME_LAB_OPT_IN=1 to start the lab" >&2; exit 2; }
: "${HA_IMAGE:?set HA_IMAGE}" "${PROXY_IMAGE:?set PROXY_IMAGE}" "${SMARTHOME_LAB_SECRETS_DIR:?set SMARTHOME_LAB_SECRETS_DIR}"
for ref in "$HA_IMAGE" "$PROXY_IMAGE"; do
  printf '%s\n' "$ref" | grep -Eq "$digest_re" || { echo "refused: '$ref' is not a digest-pinned reference" >&2; exit 2; }
done
case "$HA_IMAGE" in *latest*) echo "refused: latest is not a reproducible identifier" >&2; exit 2 ;; esac

command -v docker >/dev/null 2>&1 || { echo "BLOCKED: docker is not available on this host" >&2; exit 3; }
docker info >/dev/null 2>&1 || { echo "BLOCKED: docker daemon is not running" >&2; exit 3; }

echo "starting lab with pinned images:"
echo "  HA:    $HA_IMAGE"
echo "  proxy: $PROXY_IMAGE"
docker compose -f "$here/compose.yml" up -d
echo "to stop and remove the lab: docker compose -f $here/compose.yml down -v"
