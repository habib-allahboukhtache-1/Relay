#!/usr/bin/env sh
# Restore a Relay logical backup. This is destructive.
# Usage: CONFIRM_RESTORE=yes ./scripts/restore-postgres.sh backups/relay-....dump
set -eu

if [ "${CONFIRM_RESTORE:-}" != "yes" ]; then
  echo "Refusing to restore without CONFIRM_RESTORE=yes" >&2
  exit 1
fi

if [ "${1:-}" = "" ]; then
  echo "Usage: CONFIRM_RESTORE=yes $0 <backup.dump>" >&2
  exit 2
fi

DATABASE="${PGDATABASE:-relay}"
pg_restore \
  --clean \
  --if-exists \
  --no-owner \
  --no-acl \
  --exit-on-error \
  --single-transaction \
  --dbname="$DATABASE" \
  "$1"

echo "Restore completed into $DATABASE"
