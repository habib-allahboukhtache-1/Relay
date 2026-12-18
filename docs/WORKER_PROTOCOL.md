# Relay worker protocol

## Overview

The worker protocol is versioned separately from the public management API.

- Base path: `/internal/v1`
- Authentication: `Authorization: Bearer <worker-token>`
- Content type: `application/json`
- Errors: `application/problem+json`

Only registration is unauthenticated; it issues the token. Every other worker operation requires it.

The protocol is implemented by the Relay API and consumed by `relay.worker.client.WorkerAPIClient`.

## Registration

`POST /internal/v1/workers/register`

```json
{
  "name": "worker-a",
  "hostname": "build-host-04",
  "version": "0.1.0",
  "supported_queues": ["email", "reports"],
  "max_concurrency": 2,
  "metadata": {"region": "local"}
}
```

Rules:

- `name`: lowercase slug, 1-100 characters.
- `hostname`: 1-255 characters.
- `version`: 1-50 characters.
- `supported_queues`: 1-32 unique existing queue names.
- `max_concurrency`: 1-64.
- Unknown fields are rejected.

`201 Created`:

```json
{
  "worker_id": "9b7a7c6a-54a6-4a90-923b-663f9f9c67ea",
  "name": "worker-a",
  "token": "one-time-bearer-token",
  "status": "ONLINE",
  "heartbeat_interval_seconds": 10,
  "lease_seconds": 60,
  "max_concurrency": 2,
  "supported_queues": ["email", "reports"]
}
```

The token appears only in this response. Relay stores a SHA-256 hash.

Errors:

- `404 not_found`: one or more queues do not exist.
- `409 worker_name_conflict`: the name belongs to a worker that is not offline, or an offline worker still owns assignments.
- `422 request_validation_failed`: invalid registration fields.

A name belonging to an `OFFLINE` worker with no active assignments is a deliberate takeover: the worker returns to `ONLINE` with a newly rotated token.

## Worker self-information

`GET /internal/v1/workers/me`

Requires bearer authentication. Returns a `WorkerRead`:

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
  "supported_queues": ["email", "reports"],
  "metadata": {"region": "local"},
  "draining_requested": false,
  "registered_at": "2026-12-18T00:00:00Z",
  "last_heartbeat_at": "2026-12-18T00:00:10Z",
  "last_activity_at": "2026-12-18T00:00:10Z",
  "deregistered_at": null,
  "created_at": "2026-12-18T00:00:00Z",
  "updated_at": "2026-12-18T00:00:10Z"
}
```

The response never includes the token or token hash.

## Heartbeat

`POST /internal/v1/workers/heartbeat`

```json
{
  "active_assignment_ids": null
}
```

`active_assignment_ids` is optional. `null` or omission extends every `ACTIVE` assignment owned by the worker. If provided, every ID must belong to the worker and be `ACTIVE`; otherwise the request fails with `403 assignment_owned_by_other_worker`, `404 assignment_not_found`, or `409 assignment_not_active`.

`200 OK`:

```json
{
  "worker_id": "9b7a7c6a-54a6-4a90-923b-663f9f9c67ea",
  "status": "BUSY",
  "active_jobs": 2,
  "available_capacity": 0,
  "drain_requested": false,
  "lease_seconds": 60,
  "lease_expires_at": "2026-12-18T00:01:10Z",
  "server_time": "2026-12-18T00:00:10Z"
}
```

When `drain_requested` is true, the worker should stop claiming and finish active work.

Duplicate heartbeats are safe: they update the same timestamps and extend the same leases.

## Claim

`POST /internal/v1/jobs/claim`

No request body. Requires bearer authentication.

`200 OK`:

```json
{
  "assignment_id": "f19e8f28-4a2a-4c9e-a442-d04e6f4e83b2",
  "fencing_token": "d41d8cd9-8f00-4a44-a5a6-61d64e8f6c13",
  "claimed_at": "2026-12-18T00:00:12Z",
  "lease_expires_at": "2026-12-18T00:01:12Z",
  "job": {
    "id": "b3a6c5e0-3d84-4d2e-9a5c-5f7f1c8b2d40",
    "name": "Send receipt",
    "task_type": "email.send",
    "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
    "priority": 40,
    "status": "RUNNING",
    "payload": {"to": "person@example.com"},
    "metadata": {"source": "checkout"}
  }
}
```

The job object is the full `JobRead` contract from the public API. Abbreviated fields are shown above.

`204 No Content`: no eligible job is currently available.

Errors:

- `401`: invalid, missing, or offline worker token.
- `409 worker_not_eligible`: worker is draining or not in an available state.
- `409 worker_at_capacity`: worker already has `max_concurrency` active jobs.

## Report success

`POST /internal/v1/assignments/{assignment_id}/complete`

```json
{
  "fencing_token": "d41d8cd9-8f00-4a44-a5a6-61d64e8f6c13",
  "result": {"delivered": true},
  "execution_metadata": {"duration_ms": 84}
}
```

`result` is any JSON value. `execution_metadata` is an optional JSON object.

`200 OK` returns `ReportedExecution`:

```json
{
  "assignment": {"id": "...", "status": "COMPLETED", "finished_at": "..."},
  "job": {"id": "...", "status": "COMPLETED", "result": {"delivered": true}}
}
```

## Report failure

`POST /internal/v1/assignments/{assignment_id}/fail`

```json
{
  "fencing_token": "d41d8cd9-8f00-4a44-a5a6-61d64e8f6c13",
  "error": {
    "code": "handler_exception",
    "message": "connection refused",
    "details": {"exception_type": "ConnectionError"}
  },
  "failure_reason": "handler_exception",
  "execution_metadata": {"duration_ms": 20}
}
```

`failure_reason` is 1-64 characters. The job becomes `FAILED`.

## Report errors

| Status | Code | Cause |
| --- | --- | --- |
| `401` | `invalid_worker_token` | Missing, malformed, or unknown bearer token. |
| `401` | `worker_offline` | The worker is offline and must re-register. |
| `403` | `assignment_owned_by_other_worker` | The assignment belongs to another worker. |
| `404` | `assignment_not_found` | The assignment ID does not exist. |
| `409` | `assignment_not_active` | The assignment already completed, failed, or expired. |
| `409` | `invalid_fencing_token` | The token does not match the current assignment. |
| `409` | `invalid_job_transition` | The job is not in a state that permits the report. |

A late report after a lease expiry is rejected with `assignment_not_active`. This is expected, not a successful late write.

## Drain and deregistration

- `POST /internal/v1/workers/drain` puts the worker in `DRAINING` and returns `WorkerRead`.
- `POST /internal/v1/workers/deregister` returns `WorkerRead` in `OFFLINE` when no active jobs remain.
- Deregistration with active jobs returns `409 worker_has_active_jobs` and keeps the worker draining.

## Versioning and compatibility

`/internal/v1` is a protocol namespace for Relay's own worker runtime. Additive request fields are optional and ignored only where the schema allows it; the current schemas reject unknown fields to make breaks visible. Incompatible changes require a new protocol version and a coordinated worker release.

The public management API remains under `/api/v1` and is documented in [API.md](API.md).
