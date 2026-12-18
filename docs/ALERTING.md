# Alerting

## Rules

An alert rule selects a metric, comparison operator (`GT`, `GTE`, `LT`, `LTE`), threshold, evaluation window, severity, cooldown, enabled flag, and optional notification URL.

Supported metrics: `queue_backlog`, `jobs_failure_rate`, `dead_letter_count`, `offline_workers`, `online_workers`, `retry_wait_jobs`, `timeout_count`, `webhook_failed_count`, `api_error_rate`, `api_avg_latency_ms`.

Metrics come from authoritative PostgreSQL state or flushed API rollups. Values are evaluated by the maintenance service.

## States

```text
OK/RESOLVED --breach--> PENDING --sustained for window--> FIRING
                                  \--condition clears--> RESOLVED
```

- One active (`PENDING` or `FIRING`) instance per rule is enforced by a partial unique index.
- `started_at`, `last_evaluated_at`, `value`, `resolved_at`, and `acknowledged_at` are persisted.
- Acknowledging does not change the condition; it records operator attention.
- Manual resolution closes the active instance.

## Notifications

A rule may provide a notification URL. On the `PENDING -> FIRING` transition, Relay writes an `alert_notifications` outbox row unless the rule's cooldown is still active. The dispatcher sends JSON asynchronously, validates the destination for SSRF, does not follow redirects, and retries up to three times with backoff. Notification failure never affects job execution.

## API

`POST/GET /api/v1/alert-rules`, `GET/PATCH /api/v1/alert-rules/{id}`, enable/disable, `GET /api/v1/alerts`, acknowledge/resolve, and `GET /api/v1/alert-notifications`.

Rules and alert data require `observability:read` for reads and `alerts:manage` for mutations.