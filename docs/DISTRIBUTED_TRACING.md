# Distributed tracing

## Implementation

Relay uses the OpenTelemetry API/SDK with the W3C `traceparent` propagator. Each API process installs a `TracerProvider` with a custom `QueuedSpanExporter`:

1. A span ends.
2. A JSON-safe record (trace/span/parent IDs, name, service, component, kind, status, timestamps, duration, redacted attributes) is appended to a bounded queue and a 500-span diagnostic ring.
3. A background writer drains the queue into PostgreSQL `trace_spans`.
4. A full queue drops spans rather than blocking a request.

Worker processes create a `worker.execute` consumer span around each handler. The worker HTTP client injects the current trace context into registration, heartbeat, claim, report, and log requests, so API spans for those requests join the worker trace.

## What is persisted

- API server spans for every non-`/metrics` request, including claim and report calls.
- Worker execution spans are created and propagated but are not persisted by the worker itself in this phase; the API-side spans they parent are persisted. This is a documented limitation, not a claim of a complete cross-process span store.

## Attributes

Safe attributes include HTTP method/path, status code, request ID, component, task type, job/assignment IDs, and attempt number. Trace attributes may contain resource identifiers; they must not contain payloads, API keys, worker tokens, or credentials. Attribute values pass through the same secret redaction as logs.

## Querying

- `GET /api/v1/traces` filters by service, status, and time range.
- `GET /api/v1/traces/{trace_id}` returns all spans ordered by start time.
- The frontend trace page renders parent/child indentation, duration bars, errors, and redacted attributes.

Operators trace a job by its API report spans and correlate worker activity through `trace_id` in job logs.