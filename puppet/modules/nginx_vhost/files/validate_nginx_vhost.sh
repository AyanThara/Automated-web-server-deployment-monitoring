#!/bin/sh
set -eu

if [ "$#" -ne 1 ] || [ -z "${1:-}" ]; then
  echo "Usage: $0 <staged-vhost-file>" >&2
  exit 2
fi

STAGED_FILE="$1"
if [ ! -f "$STAGED_FILE" ]; then
  echo "Staged file not found: $STAGED_FILE" >&2
  exit 2
fi

NGINX_BIN="/opt/homebrew/bin/nginx"
LIVE_MAIN_CONF="/opt/homebrew/etc/nginx/nginx.conf"
LIVE_SERVERS_DIR="/opt/homebrew/etc/nginx/servers"
MANAGED_VHOST_NAME="puppet_8081.conf"
STAGED_BASENAME="$(basename "$STAGED_FILE")"

if [ ! -x "$NGINX_BIN" ] || [ ! -f "$LIVE_MAIN_CONF" ]; then
  echo "Missing Nginx binary or main config: $NGINX_BIN / $LIVE_MAIN_CONF" >&2
  exit 2
fi

TMP_DIR="$(mktemp -d /tmp/puppet-nginx-validate.XXXXXX)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT INT TERM

mkdir -p "$TMP_DIR/servers" "$TMP_DIR/logs" "$TMP_DIR/run"

# Reproduce live `include .../servers/*;` behavior:
# Non-dotfile glob skips hidden files (e.g., .keepme); exclude only the live
# Puppet-managed vhost file and the staged candidate itself.
for src in "$LIVE_SERVERS_DIR"/*; do
  [ -e "$src" ] || continue
  base="$(basename "$src")"
  if [ "$base" = "$MANAGED_VHOST_NAME" ] || [ "$base" = "$STAGED_BASENAME" ]; then
    continue
  fi
  cp -RL "$src" "$TMP_DIR/servers/$base"
done

# Stage the candidate configuration as the managed vhost inside the isolated tree.
cp "$STAGED_FILE" "$TMP_DIR/servers/$MANAGED_VHOST_NAME"

# Build an isolated main nginx.conf pointing pid, log paths, and servers/* to TMP_DIR
# while keeping mime.types and the Ansible-managed :8080 server block intact.
TMP_MAIN_CONF="$TMP_DIR/nginx.conf"
awk -v tmp_dir="$TMP_DIR" '
  /^[[:space:]]*pid[[:space:]]+/ {
    print "pid        " tmp_dir "/run/nginx.pid;"
    next
  }
  /^[[:space:]]*error_log[[:space:]]+\// {
    print "error_log  " tmp_dir "/logs/error.log;"
    next
  }
  /^[[:space:]]*access_log[[:space:]]+\// {
    print "    access_log  " tmp_dir "/logs/access.log;"
    next
  }
  /^[[:space:]]*include[[:space:]]+\/opt\/homebrew\/etc\/nginx\/servers\/\*;/ {
    print "    include " tmp_dir "/servers/*;"
    replaced_include = 1
    next
  }
  { print }
  END {
    if (!replaced_include) {
      exit 42
    }
  }
' "$LIVE_MAIN_CONF" > "$TMP_MAIN_CONF"

"$NGINX_BIN" -t -c "$TMP_MAIN_CONF"

