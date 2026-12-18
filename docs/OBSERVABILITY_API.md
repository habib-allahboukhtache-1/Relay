# Observability API

All routes are under `/api/v1` and require `observability:read` (or the development bypass). Alert rule mutations require `alerts:manage`.

## Metrics and analytics

| Method | Path |
| --- | --- |
| `GET` | `/observability/overview?window_seconds=3600` |
| `GET` | `/observability/metrics` |
| `GET` | `/observability/series?metric=&window_seconds=&bucket_seconds=&queue_id=&task_type=` |
| `GET` | `/observability/queues` |
| `GET` | `/observability/workers` |
| `GET` | `/observability/workflows` |
| `GET` | `/observability/api` |
| `GET` | `/observability/health` |

## Logs

| Method | Path |
| --- | --- |
| `GET` | `/logs?job_id=&worker_id=&workflow_execution_id=&trace_id=&level=&source=&start=&end=&q=&limit=&offset=` |
| `GET` | `/jobs/{job_id}/logs` |

## Traces

| Method | Path |
| --- | --- |
| `GET` | `/traces?service=&status=&start=&end=&limit=&offset=` |
| `GET` | `/traces/{trace_id}` |

## Alerts

| Method | Path |
| --- | --- |
| `POST/GET` | `/alert-rules` |
| `GET/PATCH` | `/alert-rules/{id}` |
| `POST` | `/alert-rules/{id}/enable|disable` |
| `GET` | `/alerts?state=&rule_id=` |
| `POST` | `/alerts/{id}/acknowledge|resolve` |
| `GET` | `/alert-notifications` |

## Worker log reporting

`POST /internal/v1/assignments/{assignment_id}/logs` accepts registered task log entries from the owning worker.

## Metrics scraping

`GET /metrics` is unversioned and returns Prometheus text. It is not part of the OpenAPI API surface.