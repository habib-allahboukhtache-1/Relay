# Observability architecture

## Goals

Relay operators must be able to answer: what is running, what is slow, what is failing, which queue or worker is responsible, and is the control plane itself healthy. All telemetry represents real persisted or measured behavior.

## Components and telemetry

| Component | Telemetry |
| --- | --- |
| Relay API | HTTP counters and latency histograms, API rollups, request spans, structured logs, health components |
| Worker runtime | Task execution spans, trace propagation into API calls, handler logs, timeout and cancellation events |
| Scheduler | Schedule-run counters, scheduler duration histogram, occurrence history, maintenance heartbeat |
| Workflow engine | Workflow execution counters and duration histogram, step state, job logs |
| Recovery services | Assignment expiration/timeout counters, retry and dead-letter counters, maintenance heartbeat |
| Webhook dispatcher | Delivery outcome counters and delivery duration histogram |
| PostgreSQL | Authoritative job, worker, schedule, workflow, log, trace, alert, and rollup storage |
| Prometheus endpoint | `/metrics` exposition of counters, gauges, histograms, and process metrics |

## Data lifecycle

1. Domain code updates PostgreSQL and emits a metric or log in the same operation.
2. Spans are serialized into a bounded in-process queue and persisted by a background writer.
3. API requests are buffered into minute rollups and flushed by maintenance.
4. Webhook and alert outboxes are delivered asynchronously.
5. Retention removes old telemetry in bounded batches.

## Failure isolation

- The span exporter never raises into request handling; a full queue drops spans.
- Rate limiting fails open when Redis is unavailable.
- Webhook and alert delivery run outside job execution.
- Maintenance heartbeat staleness is reported as degraded, not as API unreadiness.
- Job processing never depends on the observability frontend or Prometheus.

## Storage split

- PostgreSQL: job logs, spans, API rollups, alert rules/instances/notifications, service heartbeats.
- Prometheus-compatible scrape endpoint: live counters, gauges, and histograms.
- Structured process logs: stdout, collected by the deployment environment.
- No Elasticsearch, Jaeger, or hosted monitoring vendor is required.