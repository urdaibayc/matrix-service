#!/usr/bin/env bash
set -euo pipefail

compose_cmd() {
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    docker compose "$@"
  elif command -v podman >/dev/null 2>&1; then
    podman compose "$@"
  else
    echo "Neither docker compose nor podman compose is installed." >&2
    exit 1
  fi
}

echo "Validating compose.yml..."
compose_cmd -f compose.yml config --quiet

grep -q 'continuwuity:' compose.yml
grep -q 'notifier:' compose.yml
grep -q 'caddy:' compose.yml
grep -q 'cloudflared:' compose.yml
grep -q 'CONTINUWUITY_ALLOW_REGISTRATION=false' compose.yml
grep -q 'reverse_proxy continuwuity:6167' caddy/Caddyfile
grep -q 'reverse_proxy notifier:8000' caddy/Caddyfile

echo "All matrix-service compose checks passed."
