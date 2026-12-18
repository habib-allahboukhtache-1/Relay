# Relay distributed architecture

## Scope

Phase 3 turns the Phase 2 job engine into a distributed worker system. It implements worker registration, authenticated worker operations, heartbeats, health states, queue subscriptions, atomic claims, fenced assignments, execution, reporting, and graceful shutdown.

It does not implement retries, backoff, dead-letter queues, full lease recovery, workflows, or recurring schedules.

## Components

| Component | Responsibility |
| --- | --- |
| **FastAPI control plane** | Authoritative coordination: worker registration and authentication, health, queue configuration, atomic claims, assignment validation, job state transitions, and management queries. |
| **PostgreSQL** | Source of truth for queues, jobs, workers, subscriptions, and assignments. Row locks and constraints provide coordination guarantees. |
| **Worker runtime** | Independent process that registers, polls, executes registered handlers, heartbeats, reports, and drains. |
| **Task registry** | In-process allow-list mapping task type names to Python callables. |
| **Redis** | Disposable acceleration only. It is not used for claims, leases, assignment ownership, or worker state in Phase 3. |
| **Next.js UI** | Reads real engine counts and service health. Full worker and job management screens belong to Phase 8. |

## Process topology

```text
+-----------+   +-----------+   +-----------+
| worker-a  |   | worker-b  |   | worker-n  |
| process   |   | process   |   | process   |
+-----+-----+   +-----+-----+   +-----+-----+
      |               |               |
      |  HTTPS + bearer token        |
      +---------------+---------------+ 
                      |
                      v
             +------------------+
             |  FastAPI API     |
             |  + reaper task   |
             +--------+---------+
                      |
                      v
                PostgreSQL
             (authoritative state)
```

Workers initiate every connection. The control plane never dials into a worker, which allows workers behind private networks.

The API process also runs a bounded maintenance loop for stale-worker and expired-assignment detection. It is control-plane maintenance, not job execution. Execution remains in worker processes.

## End-to-end sequence

### Registration

```text
worker -> POST /internal/v1/workers/register
API    -> validate queues and identity
API    -> insert/rotate worker, hash token, persist subscriptions
API    -> STARTING -> ONLINE
worker <- worker_id, token, heartbeat interval, lease duration
```

### Claim

```text
worker -> POST /internal/v1/jobs/claim (Bearer token)
API    -> authenticate token
API    -> lock worker row
API    -> verify status, drain flag, and capacity
API    -> SELECT queued job in subscribed active queue
          FOR UPDATE SKIP LOCKED, priority DESC, FIFO
API    -> QUEUED -> RUNNING
API    -> insert ACTIVE assignment with fencing token and lease
API    -> increment worker active_jobs, maybe ONLINE -> BUSY
API    -> commit
worker <- job, assignment_id, fencing_token, lease_expires_at
```

### Execute and report

```text
worker -> resolve task type in local allow-list registry
worker -> validate payload through handler context
worker -> execute handler outside any database transaction
worker -> POST /internal/v1/assignments/{id}/complete or /fail
API    -> lock worker, assignment, then job
API    -> verify ownership, ACTIVE status, and fencing token
API    -> RUNNING -> COMPLETED or FAILED
API    -> persist result/error/metadata and timestamps
API    -> release worker capacity
API    -> commit
worker <- assignment and job outcome
```

### Disconnection

```text
worker stops heartbeating
API reaper -> UNHEALTHY after threshold
API reaper -> OFFLINE after threshold
API reaper -> assignment lease expires -> EXPIRED
API reaper -> job RUNNING -> FAILED (assignment_expired)
late report -> rejected because assignment is no longer ACTIVE
```

## Queue subscriptions

Subscriptions are a many-to-many relationship between workers and queues. A claim only considers jobs whose queue is:

1. Subscribed by the authenticated worker.
2. Active.

A worker may register for multiple queues. Queue fairness across a single worker is currently the same global ordering used by the engine: priority, then FIFO. Weighted fairness is a later scheduling concern.

## Assignment ownership

A `job_assignments` row is the ownership record for an execution attempt:

- Unique `id` identifies the assignment.
- `worker_id` identifies its owner.
- `job_id` identifies the work.
- `fencing_token` is a per-assignment capability returned only to its worker.
- `lease_expires_at` bounds ownership without a heartbeat.
- A partial unique index permits only one `ACTIVE` assignment per job.

Reports are accepted only when all of these hold:

1. The bearer token resolves to the worker.
2. The assignment exists.
3. `assignment.worker_id` equals the authenticated worker.
4. The assignment is `ACTIVE`.
5. The fencing token matches.
6. The job is still in a state that permits the transition.

A stale or unrelated worker cannot overwrite current job state.

## Concurrency and lock order

To avoid deadlocks, code that mutates coordinated state locks in this order:

1. Worker row.
2. Assignment row.
3. Job row.

Claiming locks the worker first, then one job with `SKIP LOCKED`. Reporting locks the worker, then assignment, then job. The reaper follows the same order when expiring assignments.

PostgreSQL constraints provide a second line of defense:

- Unique worker name and token hash.
- Unique active assignment per job.
- Foreign keys with restrictive deletes.
- Capacity and status check constraints.
- Unique fencing tokens.

`SKIP LOCKED` lets many workers claim different jobs concurrently without waiting for each other. A locked job is skipped rather than claimed twice.

## Consistency guarantees

Relay provides:

- **At most one active assignment per job** at a time.
- **Single worker ownership** per active assignment.
- **Atomic claim transaction**: job state, assignment creation, and worker capacity commit together.
- **Atomic report transaction**: job outcome, assignment outcome, and capacity release commit together.
- **Fenced rejection** of late or duplicate reports.
- **At-least-once intent** for work recovery, with Phase 4 completing redelivery and retry policy.

Relay does not provide exactly-once application side effects. A worker can perform an external effect and then die before reporting. Phase 4 will add retry and recovery; handlers must be idempotent now.

## Redis responsibilities

Phase 3 uses Redis for readiness checking and reserves it for future wake-up hints, caches, and rate limiting. Correctness does not depend on Redis availability or message delivery. Claiming falls back to PostgreSQL polling.

## Scaling characteristics

- Workers scale horizontally as independent processes.
- Claims for different jobs proceed concurrently through `SKIP LOCKED`.
- A single worker's claims serialize on its worker row to enforce capacity.
- PostgreSQL remains the dispatch bottleneck until measured otherwise.
- Polling frequency is configurable; Redis hints or long polling can reduce latency later.
- Deep-offset management queries remain a known Phase 9 concern.

## Security model

- Worker tokens are random bearer credentials stored only as SHA-256 hashes.
- Tokens are never returned after registration or written to logs.
- Worker protocol routes are separated under `/internal/v1`.
- Management worker routes have no user authentication yet because Relay is a trusted single control plane; Phase 10 adds production authorization.
- TLS termination, secret distribution, and network policy are deployment concerns for Phase 10.

## Phase 4 requirements

Phase 4 will extend, not replace, this architecture:

- Retry policy with classification, capped exponential backoff, and jitter.
- Requeue or dead-letter instead of terminal failure on lease expiry.
- Attempt history with per-attempt outcomes.
- Supervisor/worker recovery policy and stale-assignment resolution.
- Cooperative cancellation for running jobs.
- Idempotency at submission and stronger at-least-once redelivery guarantees.
