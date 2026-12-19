# Operations handbook

## Start, stop, inspect

```sh
docker compose up -d
docker compose ps
docker compose logs -f api
docker compose restart api
docker compose down
```

Use `--env-file .env` explicitly when the file is not in the Compose directory. Never run `down -v` against data you need.

## Health

- `/health/live`: process liveness. It must not depend on PostgreSQL, Redis, or workers.
- `/health/ready`: PostgreSQL and Redis checks; `503` when a required dependency is unavailable.
- `/api/v1/observability/health`: component-level diagnostics including maintenance heartbeat, workers, and telemetry tables.
- `/metrics`: Prometheus exposition, optionally protected by `RELAY_METRICS_TOKEN`.

## Logs

API and worker logs are structured JSON on stdout (`RELAY_LOG_FORMAT=console` for local readability). Persistent job logs are searchable at `/observability/logs` or `GET /api/v1/logs`.

## Worker failures

1. `GET /api/v1/workers?status=UNHEALTHY`.
2. Inspect `GET /api/v1/workers/{id}` and its assignments.
3. Check worker process logs and its Relay URL.
4. A dead worker is marked unhealthy, then offline; its assignment lease expires.
5. Relay retries or dead-letters the job according to policy.
6. Restart the worker with the same application task modules; it registers a fresh token.

Do not manually mark a worker healthy without a real heartbeat.

## Queue backlog

1. Inspect `/queues` and `/observability#queues`.
2. Compare `queued` with subscribed worker capacity.
3. Check failure rate and oldest waiting time.
4. Scale workers or fix the failing task type.
5. Do not delete jobs to make the metric look better.

## Failed jobs and dead letters

Use `/jobs?status=FAILED`, job detail, and `/api/v1/dead-letters`. Inspect the error category and attempts. Requeue only after correcting the cause; requeue creates a linked new job. Discard is permanent and requires confirmation.

## Scheduler problems

- Check the maintenance heartbeat in health diagnostics.
- Inspect schedules and `schedule_executions`.
- Verify the next occurrence and timezone.
- A stale maintenance loop does not break API readiness but delays activation; restart the API if it does not recover.
- Multiple API instances are safe for schedule processing due to row locks.

## Redis unavailable (validated)

Verified in the development environment:

- `/health/live` stayed `200`.
- `/health/ready` returned `503`.
- Queue and job submission still worked because rate limiting fails open.
- After Redis restarted, `/health/ready` returned `200`.

Durable state is in PostgreSQL. Investigate readiness, but do not expect Redis loss to delete jobs.

## PostgreSQL unavailable

Durable work cannot progress without PostgreSQL. Expect readiness failure and API errors. Restore database availability first, then verify migrations and readiness. Do not attempt to continue on Redis-only state.

## Webhook delivery failures

Inspect `/settings` delivery history or `GET /api/v1/webhooks/{id}/deliveries`. Check receiver status, timeout, and response body. Failed endpoints retry up to their configured maximum; disabled or deleted endpoints fail deliveries immediately. Rotate the secret through the API and deploy the new secret to the receiver; old signatures remain valid for 24 hours.

## Alerts

Rules are managed through `/api/v1/alert-rules`; active instances through `/api/v1/alerts`. Acknowledge records attention; resolve closes the instance. Acknowledge does not clear the underlying condition.

## API keys

Create least-privilege keys, store secrets immediately, revoke compromised keys, and rotate on a schedule. The first key is bootstrapped with `relay-admin`.

## Retention

Telemetry cleanup runs periodically. Tune `RELAY_*_RETENTION_DAYS` before storage becomes an operational issue. Job and workflow history is not removed by telemetry retention.