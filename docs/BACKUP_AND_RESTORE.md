# Backup and restoration

## What is protected

A logical PostgreSQL backup contains Relay's authoritative state: queues, jobs, assignments, retries, dead letters, schedules, workflows, workers, API keys, webhook endpoints/deliveries, alert rules/history, job logs, trace spans, API rollups, and migration version.

Redis contains only rate-limit counters and disposable acceleration. It is not part of durable job state and does not need to be restored for correctness.

## Scripts

```sh
PGHOST=... PGPORT=... PGUSER=... PGPASSWORD=... PGDATABASE=relay \
  ./scripts/backup-postgres.sh
```

```sh
CONFIRM_RESTORE=yes PGHOST=... PGUSER=... PGPASSWORD=... PGDATABASE=relay \
  ./scripts/restore-postgres.sh backups/relay-YYYYMMDDTHHMMSSZ.dump
```

`restore-postgres.sh` refuses to run without `CONFIRM_RESTORE=yes` and restores in a single transaction with `--exit-on-error`.

## Verified restoration test

On 2026-12-19 in the development Docker environment:

1. Created a fresh `relay_backup_src` database.
2. Ran all Alembic migrations to head.
3. Inserted a queue named `restore-sentinel`.
4. Ran `pg_dump -Fc` inside the PostgreSQL container.
5. Created an empty `relay_backup_restore` database.
6. Ran `pg_restore --no-owner`.
7. Queried the restored database.

Result: the sentinel queue was present and `alembic_version` contained the head revision. The test databases and dump were then removed.

This proves logical backup and restoration of schema plus data in this environment. It does not prove point-in-time recovery.

## Point-in-time recovery

PITR requires PostgreSQL WAL archiving and base backups configured outside Compose. Document and test that procedure in the target infrastructure before relying on it. Relay itself does not manage WAL archives.

## Recommended policy

- Nightly full logical backups for smaller deployments.
- Continuous WAL archiving plus periodic base backups for low-RPO production.
- Retain daily backups 14-30 days and monthly backups longer if required.
- Encrypt backups at rest and restrict access; they contain API key hashes, webhook secrets, and job data.
- Test restoration quarterly into an isolated database.
- Record the Alembic version of each backup.

## What is not protected

- Lost data since the last backup or WAL segment.
- Redis-only rate-limit state.
- Secrets supplied through the deployment environment.
- Corrupted backups that have not been verified.
- A compromised database host or backup storage.