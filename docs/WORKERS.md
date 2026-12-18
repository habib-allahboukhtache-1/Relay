# Relay workers

## What a worker is

A Relay worker is an independent process that:

1. Authenticates itself to the Relay control plane.
2. Declares the queues it can serve and its concurrency capacity.
3. Claims one eligible job at a time.
4. Executes only an explicitly registered task handler.
5. Heartbeats so its assignment leases remain valid.
6. Reports the result or failure.
7. Drains and deregisters during graceful shutdown.

A worker never writes job state directly to PostgreSQL. It reports through the control plane, which validates ownership, fencing, and lifecycle rules.

Multiple workers can run on one machine or across machines. They are separate operating-system processes, not threads inside the API.

## Worker identity

- `name` is a unique, lowercase slug chosen by the operator or generated from hostname and process ID.
- The server assigns a UUID `worker_id`.
- Registration returns a high-entropy bearer token **once**.
- Only a SHA-256 hash of that token is stored. The raw token is never logged or returned again.
- A worker uses `Authorization: Bearer <token>` for heartbeat, claim, report, drain, and deregister operations.
- Tokens are process-local. A restarted worker registers again.
- If a worker with the same name is `OFFLINE` and owns no active assignments, re-registration rotates its token and returns it to `ONLINE`.
- Registering a name that is already `ONLINE`, `BUSY`, `DRAINING`, or `UNHEALTHY` returns `409 worker_name_conflict`.

## Worker status

| Status | Meaning |
| --- | --- |
| `STARTING` | Row created during registration, before the worker becomes available. |
| `ONLINE` | Authenticated and below its concurrency limit. |
| `BUSY` | Authenticated and at its concurrency limit. |
| `DRAINING` | Must not claim new jobs; finishing current work before deregistration. |
| `UNHEALTHY` | Heartbeat has exceeded the unhealthy threshold. It may recover with a fresh heartbeat. |
| `OFFLINE` | No longer accepting protocol requests. Re-registration is required. |

Allowed transitions:

```text
STARTING -> ONLINE | OFFLINE
ONLINE   -> BUSY | DRAINING | UNHEALTHY | OFFLINE
BUSY     -> ONLINE | DRAINING | UNHEALTHY | OFFLINE
DRAINING -> OFFLINE | UNHEALTHY
UNHEALTHY-> ONLINE | BUSY | OFFLINE
OFFLINE  -> ONLINE
```

A heartbeat revives `UNHEALTHY` to `ONLINE` or `BUSY` if the worker has not crossed the offline threshold. Once `OFFLINE`, the old token is rejected and re-registration is required.

## Timing policy

Defaults, configurable with `RELAY_*` environment variables:

| Setting | Default | Purpose |
| --- | --- | --- |
| `RELAY_WORKER_HEARTBEAT_INTERVAL_SECONDS` | 10 | Interval returned to workers. |
| `RELAY_WORKER_UNHEALTHY_AFTER_SECONDS` | 30 | Silence before `UNHEALTHY`. |
| `RELAY_WORKER_OFFLINE_AFTER_SECONDS` | 90 | Silence before `OFFLINE`. |
| `RELAY_ASSIGNMENT_LEASE_SECONDS` | 60 | Active assignment lease; renewed on heartbeat. |
| `RELAY_WORKER_REAPER_INTERVAL_SECONDS` | 15 | Maintenance scan interval in the API process. |

The heartbeat interval must be less than the unhealthy threshold, which must be less than the offline threshold. The lease must be at least twice the heartbeat interval. Invalid combinations fail at startup.

## Registration

Workers register with:

- Unique name.
- Hostname.
- Worker version.
- Supported queue names. Every queue must already exist.
- Maximum concurrency (`1..64`).
- Optional JSON metadata.

Successful registration returns the worker ID, status, token, heartbeat interval, lease duration, concurrency, and queue list.

Queue subscriptions are persisted in `worker_queue_subscriptions`. Workers may subscribe to an inactive queue, but inactive queues are never claimed from.

## Heartbeats

The worker heartbeat loop:

- Extends the lease of the worker's active assignments.
- Updates `last_heartbeat_at` and `last_activity_at`.
- Recomputes `ONLINE`/`BUSY` from active jobs and capacity.
- Returns whether draining was requested by an operator.

Heartbeats are idempotent. Duplicate requests simply extend the same leases. A heartbeat can optionally include active assignment IDs; the runtime sends none, which extends every active assignment the server knows about.

## Health detection

The API's maintenance loop:

1. Marks workers `UNHEALTHY` after the unhealthy threshold.
2. Marks them `OFFLINE` after the offline threshold.
3. Expires `ACTIVE` assignments whose lease has elapsed.
4. Marks the expired assignment `EXPIRED`.
5. Transitions its `RUNNING` job to `FAILED` with `failure_reason = assignment_expired`.
6. Releases the worker's capacity counter.

Phase 3 deliberately does **not** requeue or retry an expired assignment. Phase 4 owns retry policy, backoff, dead-lettering, and full recovery.

## Capacity

`active_jobs` counts `ACTIVE` assignments owned by the worker. Claiming locks the worker row, so two simultaneous claims cannot exceed `max_concurrency`. At capacity the worker moves to `BUSY`; reporting a result moves it back to `ONLINE` when below capacity.

The database also enforces `active_jobs >= 0` and `active_jobs <= max_concurrency`.

## Draining and deregistration

- An operator can request drain through the management API or the worker can request it itself.
- A draining worker gets `409 worker_not_eligible` when claiming.
- Deregistration with active jobs returns `409 worker_has_active_jobs` and leaves the worker `DRAINING`.
- Deregistration without active jobs moves the worker `OFFLINE`.
- A graceful worker stops claiming, finishes active tasks, reports them, and then deregisters.

## Running workers

Local backend process:

```sh
cd backend
uv run relay-worker \
  --name worker-a \
  --url http://localhost:8000 \
  --queues email \
  --concurrency 2 \
  --examples
```

Second worker:

```sh
uv run relay-worker \
  --name worker-b \
  --url http://localhost:8000 \
  --queues email,reports \
  --concurrency 2 \
  --examples
```

Inside Docker Compose:

```sh
docker compose exec api relay-worker \
  --name worker-a \
  --url http://api:8000 \
  --queues email \
  --concurrency 2 \
  --examples
```

Or as a one-off container:

```sh
docker compose run --rm api relay-worker \
  --name worker-b --url http://api:8000 --queues email --examples
```

The queue must exist first:

```sh
curl -X POST http://localhost:8000/api/v1/queues \
  -H "Content-Type: application/json" \
  -d '{"name":"email"}'
```

`--examples` registers the development handlers in `relay.worker.examples`. Without it, a worker has no executable handlers and reports `handler_not_found` for any job it claims.

Worker configuration can also come from `RELAY_WORKER_NAME`, `RELAY_WORKER_URL`, `RELAY_WORKER_QUEUES`, `RELAY_WORKER_CONCURRENCY`, `RELAY_WORKER_POLL_INTERVAL`, `RELAY_WORKER_SHUTDOWN_TIMEOUT`, and `RELAY_WORKER_LOG_LEVEL`.

## Known limitations

- No automatic retry or reassignment after an expired assignment.
- No authenticated user management for the worker administration endpoints; they remain trusted-control-plane routes until later security phases.
- Worker tokens are in memory only; there is no durable worker credential store on the worker side.
- Polling is used rather than Redis-driven push notifications.
- Running-job cooperative cancellation is not implemented.
