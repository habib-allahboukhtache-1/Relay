# Analytics

## Windows

The observability API accepts `window_seconds` from 60 seconds to 30 days. The UI offers the last hour, 6 hours, 24 hours, and 7 days. The alert evaluator uses each rule's own window.

## Metric series

Supported series: `jobs_submitted`, `jobs_completed`, `jobs_failed`, `retries`, `dead_letters`, `execution_duration_avg_ms`, `queue_wait_avg_ms`, `api_requests`, `api_avg_latency_ms`, `api_error_rate`.

Series are SQL aggregates grouped into configurable time buckets. Optional queue and task-type filters apply to job-derived series. Empty buckets are not fabricated as zero; a range with no rows is shown as no samples.

## Current-state analytics

- Overview: submitted/completed/failed/retrying counts, success and failure rates, backlog, active workers, capacity utilization, average execution duration, active alerts, dead letters.
- Queues: depth by status, oldest waiting time, average claim wait, failure rate, throughput, available subscribed capacity, and diagnostics.
- Workers: status, active/max jobs, utilization, windowed completions/failures, average duration, disconnects, last heartbeat.
- Workflows: definition status counts and windowed execution outcomes.
- API: request/error counts and average latency by route template from minute rollups.

## API request rollups

The middleware buffers `(minute, method, path template, status class)` aggregates in memory. Maintenance flushes them to `api_request_rollups` with an upsert. This avoids one database write per request. At most the current minute is lost on an abrupt process exit.

## Aggregation safety

Rollups are keyed by minute and dimensions and updated with `ON CONFLICT`, so a retried flush adds to the same bucket rather than duplicating rows. Historical queries never load the entire raw history into application memory.

## Retention

API rollups default to 90 days. Job logs, traces, webhook deliveries, and alert history have independent retention settings. See [TELEMETRY_STORAGE.md](TELEMETRY_STORAGE.md).