#!/usr/bin/env sh
# Opt-in launcher for the S2-10 Level B laboratory.
#   run_lab.sh up     start Home Assistant and the TLS proxy on the internal lab network
#   run_lab.sh test   run lab/ha-level-b tests in the runner container (needs SMARTHOME_HA_TOKEN)
#   run_lab.sh down   stop containers and remove the lab network
#   run_lab.sh purge  down, then delete the disposable runtime and TLS directories
# Every action requires SMARTHOME_LAB_OPT_IN=1. Images come only from images.env (digest pins).
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
repo_root=$(cd "$here/../.." && pwd)
digest_re='^[a-z0-9./_-]+@sha256:[0-9a-f]{64}$'
action="${1:-up}"
compose="docker compose -f $here/compose.yml"

[ "${SMARTHOME_LAB_OPT_IN:-}" = "1" ] || { echo "refused: set SMARTHOME_LAB_OPT_IN=1 to run the lab" >&2; exit 2; }
: "${SMARTHOME_LAB_SECRETS_DIR:?set SMARTHOME_LAB_SECRETS_DIR to a directory outside the repository}"
: "${SMARTHOME_LAB_RUNTIME_DIR:?set SMARTHOME_LAB_RUNTIME_DIR to a directory outside the repository}"

# Resolve both directories and refuse any location inside the repository tree.
for dir in "$SMARTHOME_LAB_SECRETS_DIR" "$SMARTHOME_LAB_RUNTIME_DIR"; do
  [ -d "$dir" ] || mkdir -p "$dir"
  resolved=$(cd "$dir" && pwd)
  case "$resolved" in
    "$repo_root"|"$repo_root"/*) echo "refused: $dir is inside the repository" >&2; exit 2 ;;
  esac
done

# Load the committed pins and refuse anything that is not a digest reference.
. "$here/images.env"
for ref in "$HA_IMAGE_PINNED" "$PROXY_IMAGE_PINNED" "$RUNNER_BASE_IMAGE_PINNED"; do
  printf '%s\n' "$ref" | grep -Eq "$digest_re" || { echo "refused: '$ref' is not a digest-pinned reference" >&2; exit 2; }
done
export HA_IMAGE="$HA_IMAGE_PINNED" PROXY_IMAGE="$PROXY_IMAGE_PINNED" RUNNER_BASE_IMAGE="$RUNNER_BASE_IMAGE_PINNED"

command -v docker >/dev/null 2>&1 || { echo "BLOCKED: docker is not available on this host" >&2; exit 3; }
docker info >/dev/null 2>&1 || { echo "BLOCKED: docker daemon is not running" >&2; exit 3; }

case "$action" in
  up)
    # Seed the disposable runtime once; never overwrite an existing runtime state.
    mkdir -p "$SMARTHOME_LAB_RUNTIME_DIR"
    [ -f "$SMARTHOME_LAB_RUNTIME_DIR/configuration.yaml" ] || cp "$here/ha-config/configuration.yaml" "$SMARTHOME_LAB_RUNTIME_DIR/"
    $compose up -d homeassistant tls-proxy
    echo "lab up: HA $HA_VERSION on the internal network; no host port is published."
    ;;
  test)
    [ -n "${SMARTHOME_HA_TOKEN:-}" ] || { echo "refused: export SMARTHOME_HA_TOKEN in this shell (never write it to a file)" >&2; exit 2; }
    $compose --profile test run --rm lab-runner
    ;;
  down)
    $compose --profile test down -v --remove-orphans
    ;;
  purge)
    $compose --profile test down -v --remove-orphans
    case "$SMARTHOME_LAB_RUNTIME_DIR" in */ha-runtime|*/ha-runtime/) rm -rf -- "$SMARTHOME_LAB_RUNTIME_DIR" ;; *) echo "refused: runtime dir must end in ha-runtime" >&2; exit 2 ;; esac
    rm -rf -- "$SMARTHOME_LAB_SECRETS_DIR/tls"
    echo "purged the runtime state and the lab TLS material."
    ;;
  *) echo "usage: run_lab.sh up|test|down|purge" >&2; exit 2 ;;
esac
