# Metrics

## Naming

All application metrics use the `relay_` prefix. Counters end in `_total`; durations are `_seconds` histograms; gauges describe current state.

## Counters

`relay_jobs_submitted_total{queue,task_type}`, `relay_jobs_started_total{queue,task_type}`, `relay_jobs_completed_total{queue,task_type}`, `relay_jobs_failed_total{queue,task_type,category}`, `relay_jobs_retried_total{queue,task_type}`, `relay_jobs_cancelled_total{queue}`, `relay_jobs_dead_lettered_total{queue,reason}`, `relay_api_requests_total{method,path,status}`, `relay_worker_registrations_total`, `relay_webhook_deliveries_total{status}`, `relay_workflow_executions_total{status}`, `relay_schedule_occurrences_total{status}`.

## Gauges

`relay_queue_depth{queue,status}`, `relay_workers{status}`, `relay_running_jobs`, `relay_worker_capacity_available`, `relay_retry_wait_jobs`, `relay_dead_letter_entries`, `relay_active_workflow_executions`, `relay_pending_scheduled_jobs`, `relay_process_uptime_seconds`, `relay_event_loop_lag_seconds`.

Gauges are refreshed from PostgreSQL by the maintenance loop. Current-state gauges are not historical totals.

## Histograms

`relay_job_execution_duration_seconds{queue,task_type,outcome}`, `relay_job_queue_wait_seconds{queue}`, `relay_api_request_duration_seconds{method,path}`, `relay_scheduler_processing_duration_seconds`, `relay_webhook_delivery_duration_seconds{status}`, `relay_workflow_duration_seconds{status}`.

Average and percentile latency are derived from histogram buckets by Prometheus, not stored as fabricated averages.

## Cardinality

Labels are bounded: queue names, task types, HTTP method, route template, status/category. Job IDs, worker IDs, request IDs, trace IDs, and user-provided search terms are never metric labels.

## Endpoint

`GET /metrics` returns Prometheus text exposition. It is excluded from API metrics and tracing. Set `RELAY_METRICS_TOKEN` to require `Authorization: Bearer <token>`.

Process and platform collectors expose CPU, memory, file descriptors, and process start information where the platform supports them.