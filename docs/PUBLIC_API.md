# Relay public API

## Surface

| Prefix | Purpose | Authentication |
| --- | --- | --- |
| `/api/v1` | External application and management API | API key (when enabled) |
| `/internal/v1` | Worker registration, claim, heartbeat, report | Worker bearer token |
| `/health/*` | Liveness and readiness | None |
| `/docs`, `/openapi.json` | API reference | None |

Worker credentials are never accepted by `/api/v1`, and API keys are never accepted by `/internal/v1`.

## Conventions

- JSON request and response bodies.
- UUID resource identifiers.
- UTC ISO 8601 timestamps.
- `limit`/`offset` pagination with `items`, `total`, `limit`, `offset`.
- Filters are query parameters; invalid parameters produce `422`.
- `Idempotency-Key` is accepted on `POST /api/v1/jobs`.
- Every response carries `X-Request-ID`.
- Errors are `application/problem+json` with `code`, `detail`, `instance`, and `request_id`.

## Resource map

- Jobs: submit, list, get, cancel, retry policy, attempts.
- Queues: create, list, get, update, activate, deactivate, stats, jobs.
- Workers: list, get, drain, deregister, assignments.
- Schedules: create, list, get, update, enable, disable, archive, preview, history.
- Dependencies: add, prerequisites, dependents, graph.
- Workflows: definitions, versions, activation, execution, graph, pause, resume, cancel.
- Dead letters: list, inspect, requeue, discard.
- Reliability: recovery summary, assignment inspection, scheduled retries.
- API keys: create, list, get, revoke, rotate.
- Webhooks: create, list, get, update, delete, rotate secret, delivery history.

## Status codes

| Code | Meaning |
| --- | --- |
| 200 | Successful read or command |
| 201 | Resource created |
| 204 | No eligible work / no content |
| 400 | Domain request error |
| 401 | Missing, invalid, expired, or revoked credential |
| 403 | Valid credential without the required scope, or wrong assignment owner |
| 404 | Resource not found |
| 409 | State, idempotency, capacity, or ownership conflict |
| 422 | Request validation or invalid schedule/workflow configuration |
| 429 | Rate limit exceeded |
| 503 | Dependency unavailable (readiness) |

The authoritative machine-readable contract is `/openapi.json`.