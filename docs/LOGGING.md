# Logging

## Process logs

Structured logs are emitted with structlog. JSON is the default; `RELAY_LOG_FORMAT=console` provides readable local output.

Common fields:

```json
{
  "event": "http_request",
  "level": "info",
  "timestamp": "2026-12-18T00:00:00Z",
  "service": "relay-api",
  "environment": "development",
  "component": "api",
  "request_id": "...",
  "trace_id": "...",
  "method": "GET",
  "path": "/api/v1/jobs",
  "status_code": 200,
  "duration_ms": 12.3
}
```

Worker logs use `service: relay-worker` and `component: worker`. Maintenance services bind their own component where relevant.

## Redaction

A recursive processor replaces values whose keys contain password, token, secret, authorization, api_key, credential, key_hash, or cookie with `[REDACTED]`. Job payloads and results are not logged wholesale. Handlers remain responsible for not placing sensitive data in their own log messages.

## Correlation

- `request_id` comes from `X-Request-ID` (validated) or a generated UUID.
- `trace_id` comes from the active OpenTelemetry span.
- Worker and API logs include job/assignment identifiers where relevant.

The API returns `X-Request-ID` and `X-Trace-ID`.

## Job execution logs

Persistent `job_logs` rows attach to a job and optionally an assignment and worker. Sources:

- `SYSTEM`: claim, completion, failure/retry, cancellation, recovery.
- `TASK`: handler-authored entries via `TaskContext.log(...)`.

Levels are `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. Context is JSON. Task logs are reported by the worker through `/internal/v1/assignments/{id}/logs`; report failures never fail the job.

Search: `GET /api/v1/logs` and `GET /api/v1/jobs/{job_id}/logs`, filterable by job, worker, workflow execution, trace, level, source, time, and text.

Application stdout logs are separate from persistent job logs. Retention: job logs 30 days by default (`RELAY_JOB_LOG_RETENTION_DAYS`).