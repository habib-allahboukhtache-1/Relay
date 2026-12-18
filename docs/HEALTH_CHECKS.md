# Health checks

## Liveness

`GET /health/live` returns `200` while the process can serve requests. It does not check PostgreSQL, Redis, workers, or maintenance.

## Readiness

`GET /health/ready` performs a real PostgreSQL `SELECT 1` and Redis `PING` with a configured dependency timeout. It returns `503` with per-dependency details when either required dependency fails. Worker availability is not required for the API to accept submissions and serve reads.

## Component diagnostics

`GET /api/v1/observability/health` returns:

- `database`: required; measured latency or failure.
- `redis`: required for rate limiting/acceleration; measured latency or failure.
- `maintenance`: healthy when the maintenance heartbeat is fresh, degraded when stale or absent.
- `worker_infrastructure`: healthy with online workers, degraded with none.
- `observability_storage`: checks the telemetry tables exist.

Overall status is `unhealthy` if a required component is unhealthy, `degraded` if only advisory components are degraded, otherwise `healthy`.

Maintenance writes its heartbeat to `service_heartbeats` after each pass. A stale heartbeat indicates the scheduler/recovery services are not advancing, not that the HTTP process is dead.

## Configuration

`RELAY_DEPENDENCY_TIMEOUT_SECONDS` bounds dependency checks. `RELAY_WORKER_REAPER_INTERVAL_SECONDS` influences how quickly a stale maintenance heartbeat is reported.