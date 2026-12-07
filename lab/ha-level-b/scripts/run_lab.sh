#!/usr/bin/env sh
# Opt-in launcher for the S2-10 Level B laboratory.
#   run_lab.sh init       mark a fresh, empty lab root as owned by this laboratory (no Docker needed)
#   run_lab.sh up         seed the runtime, start Home Assistant and the TLS proxy
#   run_lab.sh bootstrap  create the lab accounts through the onboarding API (fresh runtime only)
#   run_lab.sh test       run lab/ha-level-b tests in the runner container
#   run_lab.sh down       stop containers and remove the lab network
#   run_lab.sh purge      stop everything, then delete the lab root (only if it carries the marker)
# Every action needs SMARTHOME_LAB_OPT_IN=1 and SMARTHOME_LAB_ROOT, an existing directory that is
# not inside the repository and is not a symbolic link. Images come only from images.env.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd -P)
repo_root=$(cd "$here/../.." && pwd -P)
digest_re='^[a-z0-9./_-]+@sha256:[0-9a-f]{64}$'
marker_name=".shf-ha-level-b-lab"
action="${1:-}"
compose() {
  # Arguments are quoted so that a repository path containing spaces is passed intact.
  docker compose -f "$here/compose.yml" "$@"
}

[ "${SMARTHOME_LAB_OPT_IN:-}" = "1" ] || { echo "refused: set SMARTHOME_LAB_OPT_IN=1 to run the lab" >&2; exit 2; }
: "${SMARTHOME_LAB_ROOT:?set SMARTHOME_LAB_ROOT to a disposable directory created for this run}"
[ -d "$SMARTHOME_LAB_ROOT" ] && [ ! -L "$SMARTHOME_LAB_ROOT" ] || { echo "refused: lab root must be an existing real directory" >&2; exit 2; }
root=$(cd "$SMARTHOME_LAB_ROOT" && pwd -P)
case "$root" in
  "$repo_root"|"$repo_root"/*) echo "refused: lab root is inside the repository" >&2; exit 2 ;;
esac
case "$root" in
  /|"$HOME"|"") echo "refused: unsafe lab root" >&2; exit 2 ;;
esac
export SMARTHOME_LAB_RUNTIME_DIR="$root/runtime"
export SMARTHOME_LAB_SECRETS_DIR="$root/secrets"

# Committed digest pins; refuse anything that is not a digest reference.
. "$here/images.env"
for ref in "$HA_IMAGE_PINNED" "$PROXY_IMAGE_PINNED" "$RUNNER_BASE_IMAGE_PINNED"; do
  printf '%s\n' "$ref" | grep -Eq "$digest_re" || { echo "refused: '$ref' is not a digest-pinned reference" >&2; exit 2; }
done
export HA_IMAGE="$HA_IMAGE_PINNED" PROXY_IMAGE="$PROXY_IMAGE_PINNED" RUNNER_BASE_IMAGE="$RUNNER_BASE_IMAGE_PINNED"
export HA_VERSION_PINNED="$HA_VERSION"
export SHF_UID="$(id -u)" SHF_GID="$(id -g)"

case "$action" in
  init|up|bootstrap|test|down|purge|logs) ;;
  *) echo "usage: run_lab.sh init|up|bootstrap|test|down|purge" >&2; exit 2 ;;
esac

if [ "$action" = "up" ] || [ "$action" = "bootstrap" ] || [ "$action" = "test" ]; then
  command -v docker >/dev/null 2>&1 || { echo "BLOCKED: docker is not available on this host" >&2; exit 3; }
  docker info >/dev/null 2>&1 || { echo "BLOCKED: docker daemon is not running" >&2; exit 3; }
fi

case "$action" in
  init)
    [ -z "$(ls -A "$root")" ] || { echo "refused: init needs a fresh, empty lab root" >&2; exit 2; }
    printf 'owner=smarthome-ha-level-b\n' > "$root/$marker_name"
    echo "lab root initialised."
    ;;
  up)
    [ -f "$root/$marker_name" ] || { echo "refused: run 'init' on a fresh lab root first" >&2; exit 2; }
    mkdir -p "$SMARTHOME_LAB_RUNTIME_DIR" "$SMARTHOME_LAB_SECRETS_DIR"
    [ -f "$SMARTHOME_LAB_RUNTIME_DIR/configuration.yaml" ] || cp "$here/ha-config/configuration.yaml" "$SMARTHOME_LAB_RUNTIME_DIR/"
    compose up -d homeassistant tls-proxy
    echo "lab up: Home Assistant $HA_VERSION_PINNED on the internal network; no host port is published."
    ;;
  bootstrap)
    [ -f "$root/$marker_name" ] || { echo "refused: run 'up' first" >&2; exit 2; }
    compose --profile bootstrap run --rm lab-bootstrap
    ;;
  test)
    [ -f "$root/$marker_name" ] || { echo "refused: no lab marker" >&2; exit 2; }
    token_file="$SMARTHOME_LAB_SECRETS_DIR/ha-lab-token"
    [ -f "$token_file" ] || { echo "refused: no non-admin token; run 'bootstrap' first" >&2; exit 2; }
    SMARTHOME_HA_TOKEN="$(cat "$token_file")"
    export SMARTHOME_HA_TOKEN
    compose --profile test run --build --rm lab-runner
    ;;
  down)
    compose --profile test --profile bootstrap down -v --remove-orphans
    ;;
  logs)
    # Diagnostics only: keep warnings and demo-related lines; never print tokens or auth frames.
    compose logs --no-color --tail 400 homeassistant 2>&1 | grep -iE 'demo|light|error|warning|exception|traceback' | tail -n 150 || true
    ;;
  purge)
    compose --profile test --profile bootstrap down -v --remove-orphans || true
    # Never delete while any container of this project still exists: bind mounts would be cut under it.
    if [ -n "$(compose --profile test --profile bootstrap ps -aq 2>/dev/null)" ]; then
      echo "refused: lab containers still exist; the lab root was NOT deleted" >&2
      exit 2
    fi
    [ -f "$root/$marker_name" ] || { echo "refused: no lab marker, nothing deleted" >&2; exit 2; }
    case "$(basename "$root")" in shf-ha-level-b.*) ;; *) echo "refused: unexpected lab root name" >&2; exit 2 ;; esac
    # Home Assistant writes root-owned files; remove them as root from the pinned image, scoped to this root only.
    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
      docker run --rm --user 0:0 --network none --entrypoint /bin/sh \
        -v "$root:/lab" "$RUNNER_BASE_IMAGE" -c 'rm -rf /lab/runtime /lab/secrets' || true
    fi
    rm -rf -- "$root"
    echo "purged the lab root."
    ;;
esac
