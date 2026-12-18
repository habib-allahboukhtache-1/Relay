# Leases and recovery

## Assignment ownership

Each active execution has one `job_assignments` row containing:

- Assignment ID and attempt number.
- Owning worker.
- `ACTIVE` status and a unique fencing token.
- Claim time and lease expiry.
- Execution deadline when the job has a timeout.
- Terminal outcome, duration, error category, and metadata.

A partial unique index enforces one `ACTIVE` assignment per job.

## Lease renewal

Workers heartbeat at a server-provided interval. Each heartbeat extends the lease of the worker's active assignments by `RELAY_ASSIGNMENT_LEASE_SECONDS`. If assignment IDs are supplied, the server validates that each one exists, belongs to the worker, and is active.

Leases are bounded by database time. Worker clocks are not trusted.

## Recovery

`RecoveryService` locks in worker -> assignment -> job order, re-checks that the assignment is still active and expired, and then:

- If it is past its execution deadline: assignment `TIMED_OUT`, failure category `TIMEOUT`.
- Otherwise: assignment `EXPIRED`, failure category `WORKER_LOST`.
- If cancellation was requested: assignment `CANCELLED`, job `CANCELLED`.
- Otherwise it applies retry or dead-letter policy.
- Worker capacity is released.

`SKIP LOCKED` and re-checks make repeated or concurrent recovery safe. The old worker's fencing token is no longer active, so its late report is rejected.

A worker may still be executing after recovery. Relay protects its own state; it cannot stop external side effects. Handlers must be idempotent.

## Timeout distinction

| Condition | Detection | Outcome |
| --- | --- | --- |
| Task execution timeout | Worker `wait_for` or server deadline | `TIMEOUT`, retryable |
| Heartbeat/lease expiry | Lease timestamp | `WORKER_LOST`, retryable |
| Worker disconnection | Worker health thresholds | Offline worker; lease recovery follows |
| Backend communication timeout | Client request failure | Worker logs and retries the protocol request where safe |

## Operational notes

- Defaults: 10-second heartbeat, 60-second lease, 30-second unhealthy threshold, 90-second offline threshold.
- The maintenance loop runs every 15 seconds by default.
- Recovery after a worker crash may take up to the lease plus one maintenance interval.
- PostgreSQL connectivity is required for recovery; there is no Redis-only fallback.
