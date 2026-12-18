# Telemetry storage and retention

## PostgreSQL tables

| Table | Purpose | Default retention |
| --- | --- | --- |
| `job_logs` | System and task execution logs | 30 days |
| `trace_spans` | OpenTelemetry span records | 7 days |
| `api_request_rollups` | Minute API aggregates | 90 days |
| `service_heartbeats` | Maintenance/component liveness | Current row only |
| `alert_rules` | Alert configuration | Until disabled/deleted |
| `alert_instances` | Alert state and history | 180 days after resolution |
| `alert_notifications` | Notification outbox/history | 180 days after terminal |

Job, assignment, schedule, workflow, dead-letter, and webhook delivery history is intentionally retained unless its own retention policy applies.

## Prometheus

Live counters, gauges, and histograms are exposed at `/metrics` and stored by the deployment's Prometheus (or compatible) service. Relay does not permanently store every high-frequency metric event in PostgreSQL.

## Cleanup

`RetentionService` runs periodically in the maintenance loop and deletes at most 1000 rows per table per pass. It is safe to repeat and cannot delete tables outside its explicit list.

Configuration: `RELAY_JOB_LOG_RETENTION_DAYS`, `RELAY_TRACE_RETENTION_DAYS`, `RELAY_API_ROLLUP_RETENTION_DAYS`, `RELAY_WEBHOOK_DELIVERY_RETENTION_DAYS`, `RELAY_ALERT_HISTORY_RETENTION_DAYS`.

## Trade-offs

- PostgreSQL is simple, transactional, and queryable, but not a long-term high-volume metrics store.
- Trace and log writes are bounded; data can be dropped under overload instead of impacting job execution.
- Rollups trade per-request write amplification for minute-level granularity.
- No Elasticsearch, Jaeger, or external observability backend is required.