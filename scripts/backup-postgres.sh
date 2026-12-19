#!/usr/bin/env sh
# Logical PostgreSQL backup for Relay.
# Provide standard libpq variables: PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE.
set -eu

BACKUP_DIR="${BACKUP_DIR:-./backups}"
DATABASE="${PGDATABASE:-relay}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUTPUT="${BACKUP_DIR}/relay-${TIMESTAMP}.dump"

mkdir -p "$BACKUP_DIR"
pg_dump \
  --format=custom \
  --no-owner \
  --no-acl \
  --file="$OUTPUT" \
  "$DATABASE"

echo "Backup written: $OUTPUT"
