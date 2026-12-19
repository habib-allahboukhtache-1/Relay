#!/usr/bin/env sh
# Health-check a deployed Relay API and frontend.
# Usage: RELAY_API_URL=https://... RELAY_FRONTEND_URL=https://... ./scripts/healthcheck.sh
set -eu

: "${RELAY_API_URL:?set RELAY_API_URL}"
FRONTEND_URL="${RELAY_FRONTEND_URL:-}"

check() {
  url="$1"
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 90 "$url")"
  printf '%s -> %s\n' "$url" "$code"
  [ "$code" = "200" ]
}

check "${RELAY_API_URL%/}/health/live"
check "${RELAY_API_URL%/}/health/ready"
if [ -n "$FRONTEND_URL" ]; then
  check "${FRONTEND_URL%/}/"
fi
