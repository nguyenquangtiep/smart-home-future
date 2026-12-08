#!/usr/bin/env sh
# Opt-in launcher for the S2-10 Level B laboratory. Stages, in order:
#   run_lab.sh init       mark a fresh, empty lab root as owned by this laboratory (no Docker needed)
#   run_lab.sh up         create the runtime, start Home Assistant, PostgreSQL and the TLS proxy
#   run_lab.sh bootstrap  create the non-admin Home Assistant account (fresh runtime only)
#   run_lab.sh seed       apply the database schema and seed the synthetic home, owner and profile
#   run_lab.sh backend    start the Smart Home Future backend and wait until it is healthy
#   run_lab.sh test       run lab/ha-level-b tests in the runner container
#   run_lab.sh restart-ha restart only the lab Home Assistant container (recovery test)
#   run_lab.sh logs       print filtered diagnostics (never tokens or passwords)
#   run_lab.sh down       stop containers and remove the lab network
#   run_lab.sh purge      stop everything, then delete the lab root (only if it carries the marker)
# Every action needs SMARTHOME_LAB_OPT_IN=1 and SMARTHOME_LAB_ROOT, an existing directory that is
# not inside the repository and is not a symbolic link. Images come only from images.env.
# Secrets are read from files inside the lab root at the moment they are needed; none is printed.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd -P)
repo_root=$(cd "$here/../.." && pwd -P)
digest_re='^[a-z0-9./_-]+@sha256:[0-9a-f]{64}$'
marker_name=".shf-ha-level-b-lab"
action="${1:-}"
# Git Bash on Windows gives POSIX paths (/c/...) that the Windows Docker CLI cannot open. Docker
# needs native paths there; cygpath is absent on Linux runners, where the path is used unchanged.
native() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi
}
compose() {
  # Arguments are quoted so that a repository path containing spaces is passed intact.
  docker compose -f "$(native "$here")/compose.yml" "$@"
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
export SMARTHOME_LAB_RUNTIME_DIR="$(native "$root/runtime")"
export SMARTHOME_LAB_SECRETS_DIR="$(native "$root/secrets")"
export SMARTHOME_LAB_STATE_DIR="$(native "$root/state")"

# Committed digest pins; refuse anything that is not a digest reference.
. "$here/images.env"
for ref in "$HA_IMAGE_PINNED" "$PROXY_IMAGE_PINNED" "$RUNNER_BASE_IMAGE_PINNED" "$POSTGRES_IMAGE_PINNED"; do
  printf '%s\n' "$ref" | grep -Eq "$digest_re" || { echo "refused: '$ref' is not a digest-pinned reference" >&2; exit 2; }
done
export HA_IMAGE="$HA_IMAGE_PINNED" PROXY_IMAGE="$PROXY_IMAGE_PINNED" RUNNER_BASE_IMAGE="$RUNNER_BASE_IMAGE_PINNED"
export POSTGRES_IMAGE="$POSTGRES_IMAGE_PINNED"
export HA_VERSION_PINNED="$HA_VERSION"
export SHF_UID="$(id -u)" SHF_GID="$(id -g)"

case "$action" in
  init|up|bootstrap|seed|backend|test|restart-ha|down|purge|logs) ;;
  *) echo "usage: run_lab.sh init|up|bootstrap|seed|backend|test|down|purge|logs" >&2; exit 2 ;;
esac

# Export whatever secrets exist so that compose can interpolate them. Values are never printed.
pg_file="$SMARTHOME_LAB_SECRETS_DIR/pg-password"
token_file="$SMARTHOME_LAB_SECRETS_DIR/ha-lab-token"
owner_file="$SMARTHOME_LAB_SECRETS_DIR/lab-owner-password"
admin_token_file="$SMARTHOME_LAB_SECRETS_DIR/ha-admin-token"
[ -f "$pg_file" ] && SMARTHOME_LAB_PG_PASSWORD="$(cat "$pg_file")" && export SMARTHOME_LAB_PG_PASSWORD
[ -f "$token_file" ] && SMARTHOME_HA_TOKEN="$(cat "$token_file")" && export SMARTHOME_HA_TOKEN
[ -f "$owner_file" ] && SMARTHOME_LAB_OWNER_PASSWORD="$(cat "$owner_file")" && export SMARTHOME_LAB_OWNER_PASSWORD
[ -f "$admin_token_file" ] && SMARTHOME_LAB_ADMIN_TOKEN="$(cat "$admin_token_file")" && export SMARTHOME_LAB_ADMIN_TOKEN

if [ "$action" != "init" ] && [ "$action" != "logs" ] && [ "$action" != "down" ] && [ "$action" != "purge" ]; then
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
    mkdir -p "$SMARTHOME_LAB_RUNTIME_DIR" "$SMARTHOME_LAB_SECRETS_DIR" "$SMARTHOME_LAB_STATE_DIR"
    [ -f "$SMARTHOME_LAB_RUNTIME_DIR/configuration.yaml" ] || cp "$here/ha-config/configuration.yaml" "$SMARTHOME_LAB_RUNTIME_DIR/"
    if [ ! -f "$pg_file" ]; then
      # Per-run PostgreSQL password, hex so that it is safe inside a connection URL.
      (umask 077; od -An -N24 -tx1 /dev/urandom | tr -d ' \n' > "$pg_file")
      SMARTHOME_LAB_PG_PASSWORD="$(cat "$pg_file")"; export SMARTHOME_LAB_PG_PASSWORD
    fi
    compose up -d postgres homeassistant tls-proxy
    echo "lab up: Home Assistant $HA_VERSION_PINNED, PostgreSQL and the TLS proxy on the internal network; no host port is published."
    ;;
  bootstrap)
    [ -f "$root/$marker_name" ] || { echo "refused: run 'up' first" >&2; exit 2; }
    compose --profile bootstrap run --rm lab-bootstrap
    ;;
  seed)
    [ -f "$token_file" ] || { echo "refused: no non-admin token; run 'bootstrap' first" >&2; exit 2; }
    [ -f "$pg_file" ] || { echo "refused: no PostgreSQL password; run 'up' first" >&2; exit 2; }
    [ ! -f "$owner_file" ] || { echo "refused: this lab root is already seeded; use a fresh root" >&2; exit 2; }
    compose --profile seed run --rm lab-seed
    ;;
  backend)
    [ -f "$owner_file" ] || { echo "refused: run 'seed' first" >&2; exit 2; }
    [ -f "$token_file" ] && [ -f "$pg_file" ] || { echo "refused: missing lab secrets" >&2; exit 2; }
    compose up -d --build backend
    i=0
    until compose exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" >/dev/null 2>&1; do
      i=$((i + 1))
      [ "$i" -lt 60 ] || { echo "refused: the backend did not become healthy within 120 s" >&2; exit 2; }
      sleep 2
    done
    echo "backend is healthy."
    ;;
  test)
    [ -f "$root/$marker_name" ] || { echo "refused: no lab marker" >&2; exit 2; }
    [ -f "$owner_file" ] || { echo "refused: no lab owner password; run 'seed' first" >&2; exit 2; }
    [ -n "$(compose ps -q backend 2>/dev/null)" ] || { echo "refused: the backend is not running; run 'backend' first" >&2; exit 2; }
    compose --profile test run --build --rm lab-runner
    ;;
  restart-ha)
    # Restarts only the lab Home Assistant container, to exercise gateway recovery. Nothing else.
    [ -n "$(compose ps -q homeassistant 2>/dev/null)" ] || { echo "refused: Home Assistant is not running" >&2; exit 2; }
    compose restart homeassistant
    i=0
    until compose exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://172.31.250.20:8123/', timeout=2)" >/dev/null 2>&1; do
      i=$((i + 1))
      [ "$i" -lt 90 ] || { echo "refused: Home Assistant did not answer within 180 s after restart" >&2; exit 2; }
      sleep 2
    done
    echo "Home Assistant restarted and answering."
    ;;
  down)
    compose --profile test --profile bootstrap --profile seed down -v --remove-orphans
    ;;
  logs)
    # Diagnostics only: keep warnings and errors; never print tokens, passwords or auth frames.
    { compose logs --no-color --tail 400 homeassistant 2>&1 | grep -iE 'demo|light|error|warning|exception|traceback' | tail -n 100; \
      compose logs --no-color --tail 400 backend 2>&1 | grep -iE 'error|warning|exception|traceback' | tail -n 100; } || true
    ;;
  purge)
    compose --profile test --profile bootstrap --profile seed down -v --remove-orphans || true
    # Never delete while any container of this project still exists: bind mounts would be cut under it.
    if [ -n "$(compose --profile test --profile bootstrap --profile seed ps -aq 2>/dev/null)" ]; then
      echo "refused: lab containers still exist; the lab root was NOT deleted" >&2
      exit 2
    fi
    [ -f "$root/$marker_name" ] || { echo "refused: no lab marker, nothing deleted" >&2; exit 2; }
    case "$(basename "$root")" in shf-ha-level-b.*) ;; *) echo "refused: unexpected lab root name" >&2; exit 2 ;; esac
    # Home Assistant writes root-owned files; remove them as root from the pinned image, scoped to this root only.
    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
      docker run --rm --user 0:0 --network none --entrypoint /bin/sh \
        -v "$root:/lab" "$RUNNER_BASE_IMAGE" -c 'rm -rf /lab/runtime /lab/secrets /lab/state' || true
    fi
    rm -rf -- "$root"
    echo "purged the lab root."
    ;;
esac
