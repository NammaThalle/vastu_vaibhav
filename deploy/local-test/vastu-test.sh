#!/usr/bin/env bash
# Test copy of the live app on the MacBook, for checking a release before it is tagged.
#
#   deploy/local-test/vastu-test.sh up            build this checkout and start it
#   deploy/local-test/vastu-test.sh up 1.2.0      run a published release instead
#   deploy/local-test/vastu-test.sh refresh       replace the test data with a fresh copy of live
#   deploy/local-test/vastu-test.sh sync          run the supplier order sync once
#   deploy/local-test/vastu-test.sh backup        make a snapshot and check it restores, as the server does
#   deploy/local-test/vastu-test.sh logs | status | down
#
# Open http://localhost:8020 and sign in with the same account as on vastu.home.
# Everything it writes stays in ~/docker/vastu-test; the live server is only read from.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export VASTU_TEST_DIR="${VASTU_TEST_DIR:-$HOME/docker/vastu-test}"
export VASTU_TEST_PORT="${VASTU_TEST_PORT:-8020}"
LIVE_HOST="${VASTU_LIVE_HOST:-nammathalle@10.0.50.9}"
LIVE_DIR="${VASTU_LIVE_DIR:-docker/vastu}"
SSH_KEY="${VASTU_SSH_KEY:-$HOME/.ssh/homelab_key}"
IMAGES="ghcr.io/nammathalle/vastu_vaibhav"

# Remembers which images the last 'up' used, so sync, logs and down act on the same ones.
STATE="$VASTU_TEST_DIR/images.env"
[[ -f "$STATE" ]] && source "$STATE"

compose() { docker compose -f "$HERE/compose.yml" "$@"; }
ssh_live() { ssh -i "$SSH_KEY" -o ConnectTimeout=10 "$LIVE_HOST" "$@"; }

ensure_folder() {
    mkdir -p "$VASTU_TEST_DIR/data" "$VASTU_TEST_DIR/config" "$VASTU_TEST_DIR/backups"
    chmod 700 "$VASTU_TEST_DIR"
    if [[ ! -f "$VASTU_TEST_DIR/.env" ]]; then
        umask 077
        cat > "$VASTU_TEST_DIR/.env" <<EOF
# Test copy only. Its own signing key, so test logins never work on the live app.
SECRET_KEY=$(openssl rand -hex 32)
ACCESS_TOKEN_EXPIRE_MINUTES=43200
# Supplier portal login, to test the order sync here before it is used on the server.
SUPPLIER_LOGIN=
SUPPLIER_PASSWORD=
EOF
        echo "Created $VASTU_TEST_DIR/.env"
    fi
}

refresh() {
    ensure_folder
    echo "Copying the live database and settings from $LIVE_HOST ..."
    compose stop api migrate >/dev/null 2>&1 || true
    local remote_copy="/tmp/vastu-test-copy.db"
    # sqlite3 .backup takes a consistent copy while the live app keeps running.
    ssh_live "sqlite3 $LIVE_DIR/data/vastu.db '.backup $remote_copy' && chmod 600 $remote_copy"
    scp -q -i "$SSH_KEY" "$LIVE_HOST:$remote_copy" "$VASTU_TEST_DIR/data/vastu.db"
    ssh_live "rm -f $remote_copy"
    scp -q -i "$SSH_KEY" "$LIVE_HOST:$LIVE_DIR/config/app-settings.json" "$VASTU_TEST_DIR/config/app-settings.json"
    rm -f "$VASTU_TEST_DIR/data/vastu.db-wal" "$VASTU_TEST_DIR/data/vastu.db-shm"
    echo "Test data now matches live as of $(date '+%d %b %Y %H:%M')."
}

# Rebuilding moves the image names to the new build and leaves the old one behind untagged.
# Remove those, and any release image other than the one now running, so nothing piles up.
clean_up() {
    docker image prune -f --filter "label=com.docker.compose.project=vastu-test" >/dev/null
    local current="${VASTU_API_IMAGE:-} ${VASTU_WEB_IMAGE:-}" image
    for image in $(docker images --format '{{.Repository}}:{{.Tag}}' "$IMAGES-api" "$IMAGES-web" 2>/dev/null); do
        [[ " $current " == *" $image "* ]] || docker image rm "$image" >/dev/null 2>&1 || true
    done
}

up() {
    ensure_folder
    [[ -f "$VASTU_TEST_DIR/data/vastu.db" ]] || refresh
    if [[ -n "${1:-}" ]]; then
        # Published images are built for the server (amd64) and run under emulation here.
        export VASTU_API_IMAGE="$IMAGES-api:${1#v}" VASTU_WEB_IMAGE="$IMAGES-web:${1#v}"
        export DOCKER_DEFAULT_PLATFORM=linux/amd64
        printf 'export VASTU_API_IMAGE=%s VASTU_WEB_IMAGE=%s DOCKER_DEFAULT_PLATFORM=%s\n' \
            "$VASTU_API_IMAGE" "$VASTU_WEB_IMAGE" "$DOCKER_DEFAULT_PLATFORM" > "$STATE"
        compose pull api web
        compose up -d --no-build --wait --remove-orphans
    else
        unset VASTU_API_IMAGE VASTU_WEB_IMAGE DOCKER_DEFAULT_PLATFORM
        rm -f "$STATE"
        compose up -d --build --wait --remove-orphans
    fi
    clean_up
    echo
    echo "Test copy running: http://localhost:$VASTU_TEST_PORT"
}

case "${1:-}" in
    up) shift; up "${1:-}" ;;
    refresh) refresh; echo "Run 'up' again to start it on the fresh copy." ;;
    sync) compose run --rm api python -m app.cli.supplier_sync ;;
    backup) compose run --rm -v "$VASTU_TEST_DIR/backups:/writable-backups" api sh -c 'python -m app.cli.backup --dest /writable-backups --keep 7 && python -m app.cli.restore_check --dest /writable-backups' ;;
    logs) compose logs -f --tail=100 api ;;
    status) compose ps ;;
    down) compose down --remove-orphans; clean_up ;;
    *) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
