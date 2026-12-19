#!/bin/sh
set -eu

exec relay-worker \
  --name "${RELAY_WORKER_NAME:-render-worker}" \
  --url "http://127.0.0.1:${PORT:-10000}" \
  --concurrency "${RELAY_WORKER_CONCURRENCY:-2}" \
  --poll-interval "${RELAY_WORKER_POLL_INTERVAL:-1}"
