# Relay API

## Conventions

- Public base path: `/api/v1`.
- Operational endpoints: `/health/live`, `/health/ready`.
- Interactive schema: `/docs`; OpenAPI document: `/openapi.json`.
- Request and response bodies are JSON unless stated otherwise.
- All timestamps are ISO 8601 UTC values.
- Every response includes `X-Request-ID`. A caller-supplied ID is retained only if it is at most 128 characters of `[A-Za-z0-9._-]`.
- Public routes accept `X-API-Key: rk_...` or `Authorization: Bearer rk_...` when API authentication is enabled. Worker routes use separate bearer tokens under `/internal/v1`. See [AUTHENTICATION.md](AUTHENTICATION.md) and [API_PERMISSIONS.md](API_PERMISSIONS.md).

## Errors

Errors use `application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Not Found",
  "status": 404,
  "detail": "Job 6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11 was not found.",
  "instance": "/api/v1/jobs/6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
  "code": "not_found",
  "request_id": "2d80b0e4-2c04-4d8d-8f03-0a4f6b6f4b6e"
}
```

Validation failures add an `errors` array:

```json
{
  "type": "about:blank",
  "title": "Unprocessable Content",
  "status": 422,
  "detail": "The request did not match the expected schema.",
  "instance": "/api/v1/jobs",
  "code": "request_validation_failed",
  "request_id": "8aa6c4bd-6e8c-41d3-a86b-17efb9b1b4c2",
  "errors": [
    {
      "location": ["body", "priority"],
      "message": "Input should be less than or equal to 100",
      "type": "less_than_equal"
    }
  ]
}
```

Stable domain codes include `not_found`, `queue_name_conflict`, `queue_inactive`, `invalid_job_transition`, and `running_job_not_cancellable`.

## Pagination

List endpoints accept:

- `limit`: 1–100, default 20.
- `offset`: 0 or greater, default 0.

They return:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

Offset pagination is deterministic for a fixed ordering but is not a snapshot across concurrent writes.

## Authentication (team console)

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/auth/signup` | Create the first account or an invited account |
| `POST` | `/api/v1/auth/login` | Create a session token |
| `POST` | `/api/v1/auth/logout` | Revoke the current session |
| `GET` | `/api/v1/auth/me` | Current user from a session cookie or bearer session token |

The first account needs no invite code. Later accounts need the deployment's `RELAY_SIGNUP_CODE` when configured. These endpoints are separate from API-key-protected management routes. The dashboard stores the session in an HttpOnly cookie. All team-console users share one workspace; there is no tenant isolation yet. See [TEAM_CONSOLE.md](TEAM_CONSOLE.md).

## Queues

### Create a queue

`POST /api/v1/queues` → `201`

```json
{
  "name": "email",
  "description": "Outbound email delivery",
  "default_priority": 10
}
```

`name` must be a lowercase slug, unique within the deployment. Duplicate names return `409 queue_name_conflict`.

Response:

```json
{
  "id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
  "name": "email",
  "description": "Outbound email delivery",
  "is_active": true,
  "default_priority": 10,
  "created_at": "2026-12-18T00:00:00Z",
  "updated_at": "2026-12-18T00:00:00Z"
}
```

### List queues

`GET /api/v1/queues?limit=20&offset=0` → `200`

Supports `q` (name search) and `is_active` filters.

Ordered by name ascending. Returns a `QueuePage`.

`GET /api/v1/queues/statistics` returns status counts for every queue in one response, for dashboards that would otherwise issue one request per queue.

### Get a queue

`GET /api/v1/queues/{queue_id}` → `200` or `404`.

### Update a queue

`PATCH /api/v1/queues/{queue_id}` → `200`

Accepts any subset of `name`, `description`, `default_priority`. `description: null` clears the description. `name` and `default_priority` cannot be explicitly null.

### Activate or deactivate

- `POST /api/v1/queues/{queue_id}/activate` → `200`
- `POST /api/v1/queues/{queue_id}/deactivate` → `200`

Inactive queues reject new job submissions with `409 queue_inactive`.

### Queue statistics

`GET /api/v1/queues/{queue_id}/stats` → `200`

```json
{
  "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
  "name": "email",
  "is_active": true,
  "total_jobs": 3,
  "counts": {
    "PENDING": 0,
    "QUEUED": 2,
    "RUNNING": 0,
    "COMPLETED": 1,
    "FAILED": 0,
    "CANCELLED": 0
  }
}
```

Every status is present, including zero counts.

### List jobs in a queue

`GET /api/v1/queues/{queue_id}/jobs` → `200`

Supports `status`, `priority`, `q`, `order_by`, `limit`, and `offset`. Default order is dispatch order (`priority`).

## Jobs

### Submit a job

`POST /api/v1/jobs` → `201`

```json
{
  "name": "Send receipt",
  "task_type": "email.send",
  "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
  "payload": {"to": "person@example.com"},
  "metadata": {"source": "checkout"},
  "priority": 40,
  "scheduled_at": null,
  "timeout_seconds": 30,
  "external_reference_id": "order-123"
}
```

Rules:

- `name`: 1–255 characters.
- `task_type`: 1–128 characters matching `[A-Za-z0-9][A-Za-z0-9._-]*`.
- `queue_id`: must reference an active queue.
- `payload`: any JSON value, default `{}`, at most 256 KiB encoded.
- `metadata`: optional JSON object.
- `priority`: optional `0..100`; falls back to the queue default.
- `scheduled_at`: optional timezone-aware timestamp. Future values remain `PENDING`; past values queue immediately.
- `timeout_seconds`: optional `1..86400`.
- `external_reference_id`: optional, at most 255 characters.

Response fields:

```json
{
  "id": "b3a6c5e0-3d84-4d2e-9a5c-5f7f1c8b2d40",
  "name": "Send receipt",
  "task_type": "email.send",
  "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
  "external_reference_id": "order-123",
  "payload": {"to": "person@example.com"},
  "metadata": {"source": "checkout"},
  "priority": 40,
  "status": "QUEUED",
  "scheduled_at": null,
  "timeout_seconds": 30,
  "created_at": "2026-12-18T00:00:00Z",
  "updated_at": "2026-12-18T00:00:00Z",
  "started_at": null,
  "completed_at": null,
  "cancelled_at": null,
  "duration_ms": null,
  "result": null,
  "error": null,
  "failure_reason": null
}
```

### List and filter jobs

`GET /api/v1/jobs` → `200`

| Parameter | Meaning |
| --- | --- |
| `status` | One lifecycle state. |
| `queue_id` | Jobs in a queue. |
| `priority` | Exact priority. |
| `worker_id` | Jobs with an assignment owned by this worker. |
| `created_after`, `created_before` | Creation-time bounds (timezone-aware ISO timestamps). |
| `q` | Case-insensitive search over name, task type, and external reference. |
| `order_by` | `created_desc` (default) or `priority`. |
| `limit`, `offset` | Pagination. |

Dispatch ordering is `priority DESC, created_at ASC, id ASC`. Search wildcards in `q` are escaped.

### Get a job

`GET /api/v1/jobs/{job_id}` → `200` or `404`.

### Cancel a job

`POST /api/v1/jobs/{job_id}/cancel` → `200`

### Retry a failed job

`POST /api/v1/jobs/{job_id}/retry` → `200`

Creates a new linked queued job for a `FAILED` or `CANCELLED` job. The original job remains immutable. The new job carries `replayed_from_job_id`.

Allowed from `PENDING` or `QUEUED`. Returns the updated job with `cancelled_at`.

- `RUNNING` returns `409 running_job_not_cancellable`.
- Terminal states return `409 invalid_job_transition`.
- Unknown IDs return `404`.

## Reliability

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/recovery/summary` | Counts of retry-wait jobs, active/expired/overdue assignments, dead letters, unhealthy and offline workers. |
| `GET` | `/api/v1/assignments` | Inspect assignments; filter by `status`, `worker_id`, `job_id`, or repeated `job_ids`. |
| `GET` | `/api/v1/retries` | List `RETRY_WAIT` jobs ordered by next activation. |
| `GET` | `/api/v1/jobs/{job_id}/attempts` | Paginated attempt history. |
| `GET` | `/api/v1/jobs/{job_id}/attempts/{attempt_id}` | Specific attempt with result, error, and metadata. |
| `PATCH` | `/api/v1/jobs/{job_id}/retry-policy` | Replace retry policy while `PENDING`, `QUEUED`, or `RETRY_WAIT`. |
| `GET` | `/api/v1/dead-letters` | Paginated dead letters; filter by `reason`. |
| `GET` | `/api/v1/dead-letters/{id}` | Entry, original job, and attempts. |
| `POST` | `/api/v1/dead-letters/{id}/requeue` | Create a linked new job. |
| `POST` | `/api/v1/dead-letters/{id}/discard` | Permanently discard; requires `confirm: true`. |

Submission accepts `Idempotency-Key`. A replay returns `200` with `Idempotent-Replayed: true`; a reused key with a different request returns `409 idempotency_key_conflict`.

Cancelling a `PENDING`, `QUEUED`, or `RETRY_WAIT` job completes immediately. Cancelling a `RUNNING` job records `cancel_requested_at` and returns the still-running job; the worker is asked to stop cooperatively. See [IDEMPOTENCY.md](IDEMPOTENCY.md) and [RELIABILITY.md](RELIABILITY.md).

## Workers

Worker protocol endpoints live under `/internal/v1` and are documented in [WORKER_PROTOCOL.md](WORKER_PROTOCOL.md). The following trusted-control-plane management endpoints are under `/api/v1/workers`.

### List workers

`GET /api/v1/workers?status=ONLINE&limit=20&offset=0` → `200`

Supports `status` and `q` (worker name or hostname) filters.

Returns a `WorkerPage`. The optional `status` filter accepts `STARTING`, `ONLINE`, `BUSY`, `DRAINING`, `OFFLINE`, or `UNHEALTHY`.

### Get a worker

`GET /api/v1/workers/{worker_id}` → `200` or `404`

```json
{
  "id": "9b7a7c6a-54a6-4a90-923b-663f9f9c67ea",
  "name": "worker-a",
  "hostname": "build-host-04",
  "version": "0.1.0",
  "status": "ONLINE",
  "max_concurrency": 2,
  "active_jobs": 0,
  "available_capacity": 2,
  "supported_queues": ["email"],
  "metadata": null,
  "draining_requested": false,
  "registered_at": "2026-12-18T00:00:00Z",
  "last_heartbeat_at": "2026-12-18T00:00:10Z",
  "last_activity_at": "2026-12-18T00:00:10Z",
  "deregistered_at": null,
  "created_at": "2026-12-18T00:00:00Z",
  "updated_at": "2026-12-18T00:00:10Z"
}
```

Worker tokens and token hashes are never returned.

### Drain a worker

`POST /api/v1/workers/{worker_id}/drain` → `200`

Marks the worker `DRAINING`. It finishes active work but cannot claim more.

### Deregister a worker

`POST /api/v1/workers/{worker_id}/deregister` → `200`

Returns `409 worker_has_active_jobs` while assignments are active, leaving the worker draining. With no active work it becomes `OFFLINE`.

### Resume a draining worker

`POST /api/v1/workers/{worker_id}/resume` → `200`

Returns a `DRAINING` worker to `ONLINE` (or `BUSY` at capacity) and clears the drain request.

### Inspect worker assignments

`GET /api/v1/workers/{worker_id}/assignments?status=ACTIVE&limit=20&offset=0` → `200`

Returns an `AssignmentPage` ordered by claim time descending. Assignment records expose the job, worker, attempt number, status, claim time, lease expiry, finish time, and execution metadata. Fencing tokens are not exposed here.

## Schedules

| Method | Endpoint |
| --- | --- |
| `POST` | `/api/v1/schedules` |
| `GET` | `/api/v1/schedules` |
| `GET` | `/api/v1/schedules/{id}` |
| `PATCH` | `/api/v1/schedules/{id}` |
| `POST` | `/api/v1/schedules/{id}/enable` |
| `POST` | `/api/v1/schedules/{id}/disable` |
| `DELETE` | `/api/v1/schedules/{id}` (archive) |
| `GET` | `/api/v1/schedules/{id}/next-occurrences?count=5` |
| `GET` | `/api/v1/schedules/{id}/executions` |

See [SCHEDULING.md](SCHEDULING.md) and [RECURRING_JOBS.md](RECURRING_JOBS.md).

## Dependencies

| Method | Endpoint |
| --- | --- |
| `POST` | `/api/v1/jobs/{job_id}/dependencies` |
| `GET` | `/api/v1/jobs/{job_id}/dependencies` |
| `GET` | `/api/v1/jobs/{job_id}/dependents` |
| `GET` | `/api/v1/jobs/{job_id}/dependency-graph?depth=3` |

Adding dependencies requires a job that has not been claimed. A `QUEUED` job is moved back to `PENDING` and will not activate until the condition is satisfied. Conditions are `ALL_SUCCESS`, `ALL_COMPLETED`, or `ANY_SUCCESS`. A permanently unsatisfiable dependency fails the dependent job and creates a dead-letter entry.

## Workflows

| Method | Endpoint |
| --- | --- |
| `POST` | `/api/v1/workflows` |
| `POST` | `/api/v1/workflows/validate` |
| `GET` | `/api/v1/workflows` |
| `GET/PATCH` | `/api/v1/workflows/{id}` |
| `POST` | `/api/v1/workflows/{id}/versions` |
| `GET` | `/api/v1/workflows/{id}/versions/{version}` |
| `POST` | `/api/v1/workflows/{id}/activate` |
| `POST` | `/api/v1/workflows/{id}/executions` |
| `GET` | `/api/v1/workflows/{id}/executions` |
| `GET` | `/api/v1/workflows/{id}/graph?execution_id=...` |
| `POST` | `/api/v1/workflows/{id}/pause` |
| `POST` | `/api/v1/workflows/{id}/resume` |
| `POST` | `/api/v1/workflows/{id}/cancel` |
| `GET` | `/api/v1/workflow-executions/{execution_id}` |
| `GET` | `/api/v1/workflow-executions/{execution_id}/steps` |

Definitions are immutable per version. Executions reference the version they started with. See [WORKFLOWS.md](WORKFLOWS.md).

## Health

- `GET /health/live` → `200` while the process serves requests.
- `GET /health/ready` → `200` when PostgreSQL and Redis respond; `503` with per-dependency details otherwise.
