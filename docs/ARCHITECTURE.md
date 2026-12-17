# Relay architecture

## Status

This document describes the target architecture and identifies which parts belong to Phase 1. Later-phase components are design commitments, not claims that functionality already exists.

## System model

Relay is a distributed execution control plane. Applications submit durable jobs, Relay decides when those jobs are eligible, workers claim and execute them, and Relay records every authoritative transition.

The backend begins as one modular Python package with independently runnable processes:

| Process | Ownership |
| --- | --- |
| `relay-api` | Public commands and queries, operator actions, and the internal worker protocol. |
| `relay-scheduler` | Delayed activation and, later, recurring materialization and dependency resolution. |
| `relay-worker` | Handler registration, execution, heartbeats, cooperative cancellation, and result reporting. |
| `relay-supervisor` | Worker health, expired leases, retry recovery, and dead-letter handling. |

Only `relay-api` is introduced in Phase 1. Separate entry points will be added with the relevant implementation rather than as empty placeholders.

This modular-process approach keeps domain transactions coherent while allowing execution and API capacity to scale independently. It avoids premature network boundaries between scheduler, lease management, and persistence.

```text
 Applications / SDKs          Management UI
          |                         |
          +------------+------------+
                       | HTTPS
                       v
                FastAPI control plane
                       |
              authoritative transactions
                       v
                  PostgreSQL <---------- Scheduler
                       ^  ^
                       |  +------------ Supervisor
                       |
                       +--------------- Workers through internal HTTPS
                       |
                       v
                     Redis
             disposable hints and caches
```

The browser never accesses PostgreSQL or Redis directly. Next.js Server Components call the control plane through a server-only API client. The frontend does not contain execution policy.

## Ownership boundaries

### Job service

The job service will be the only layer allowed to change logical job state. It owns transition validation, submission idempotency, cancellation policy, terminal-job immutability, and execution history.

API handlers validate transport concerns and invoke application services. ORM models enforce persistence invariants; neither routers nor models contain the complete state machine.

### Queue manager and dispatcher

The queue manager owns pause state, queue concurrency, retry defaults, priority policy, fairness, and backpressure. The dispatcher selects eligible jobs and performs atomic claims in short PostgreSQL transactions.

Priority is ordered within eligible work. Weighted scheduling across queues prevents starvation. Strict global FIFO is not promised when workers claim concurrently.

### Worker runtime

Workers initiate all communication. They register supported handlers and queues, request work, heartbeat active attempts, and report results. Outbound communication avoids requiring control-plane access into worker networks.

The worker receives an attempt ID, lease deadline, and fencing token with each claim. User code runs outside database transactions.

### Scheduler

Delayed jobs become eligible according to `available_at` evaluated using database time. Indexed, bounded batches and conditional transitions make multiple scheduler replicas safe.

Phase 5 adds recurring schedules with unique materialization keys based on schedule identity and scheduled instant. Dependencies use explicit records and cycle validation. Scheduling is deadline-oriented, not hard real-time.

### Reliability supervisor

The supervisor resolves expired leases and stale workers. Recovery applies the same retry and dead-letter policy as an ordinary execution failure. A worker that loses a lease cannot overwrite a newer attempt because result writes are fenced.

## Job and attempt lifecycle

A logical job has one current state and many execution attempts over its lifetime.

| State | Meaning |
| --- | --- |
| `pending` | Waiting for a future eligibility time or unresolved dependencies. |
| `ready` | Eligible for an atomic claim. |
| `running` | Owned by a current attempt and lease. |
| `retry_wait` | Waiting for a retry deadline after a failed or expired attempt. |
| `succeeded` | Terminal success. |
| `failed` | Terminal failure. |
| `cancelled` | Terminal cancellation. |

```text
create ----------------> ready
   |
   +------------------> pending ----------> ready
                                               |
ready -- atomic claim ----------------------> running
                                               |
                         +---------------------+---------------------+
                         |                     |                     |
                         v                     v                     v
                     succeeded             retry_wait              failed
                                               |                     |
                                               +---- due --> ready    +--> optional DLQ record
```

Every nonterminal state can be cancelled. Cancelling an active attempt first records a cancellation request; cooperative cancellation and lease resolution are distinct operations.

Terminal jobs are immutable. Manual retries and DLQ replays create linked jobs, preserving the original history and avoiding ambiguous idempotency reuse.

Attempts have independent identities and terminal outcomes. A completion, failure, or heartbeat must match the current attempt and fencing token. This protects Relay state, but cannot revoke an external side effect already performed by a stale worker.

## Execution guarantee

Relay provides **at-least-once execution**, not fictional exactly-once execution for arbitrary application code.

- Submission idempotency prevents duplicate logical jobs from repeated client requests.
- Attempt IDs and fencing tokens prevent stale workers from changing current Relay state.
- Leases recover work after worker failure.
- Idempotency keys and safe handler design protect application side effects.

A worker may crash after charging a card or sending an email but before acknowledging the attempt. Relay cannot know whether that external effect happened. The SDK and examples must make this limitation explicit.

## Communication sequences

### Submit a job

1. The API validates a request and `Idempotency-Key`.
2. One PostgreSQL transaction inserts the job and initial event.
3. A unique constraint resolves duplicate submissions.
4. Reusing the key with a different canonical payload returns a conflict.
5. After commit, Relay may publish a Redis wake-up hint.
6. A database fallback scan finds the job if the hint is lost.

### Claim and execute

1. A worker requests work and declares remaining capacity.
2. Relay selects eligible rows with `FOR UPDATE SKIP LOCKED` or equivalent atomic SQL.
3. One transaction changes job state and inserts the attempt and event.
4. The transaction commits before handler invocation.
5. Heartbeats conditionally extend the current lease.
6. Completion or failure updates attempt, job, history, and retry or DLQ data atomically.

### Recover an expired lease

1. The supervisor selects expired attempts using database time.
2. It conditionally expires the attempt and resolves the logical job.
3. Retry policy produces either a jittered retry deadline or terminal failure.
4. A late result from the old worker fails its fencing check.

## API structure

Public resources will use `/api/v1`; worker transport will use `/internal/v1` with separate authentication. Liveness and readiness remain unversioned operational endpoints.

Phase 1 exposes:

- `GET /health/live` — process liveness without dependency checks.
- `GET /health/ready` — real PostgreSQL and Redis checks.

Errors use `application/problem+json`, stable machine-readable codes, safe details, and request IDs. Validation failures, state conflicts, and idempotency-payload mismatches must remain distinguishable.

Public SDKs will wrap these contracts in Phase 6. Transient request retries are automatic only when idempotency makes them safe.

## Persistence responsibilities

### PostgreSQL

PostgreSQL is authoritative for queues, jobs, attempts, events, workers, dead-letter records, schedules, dependencies, and audit history. Constraints and transactions are part of Relay's correctness design.

Expected indexes include partial indexes for ready eligibility and expiring leases. Tests use PostgreSQL because SQLite cannot validate its concurrency behavior.

### Redis

Redis may contain work-available hints, caches, rate-limit counters, and rebuildable acceleration data. It must never be the only record of a job, lease, retry count, result acknowledgement, or DLQ entry.

Redis notification loss increases fallback polling latency; it must not change correctness. Redis distributed locks are not a substitute for fenced database transitions.

## Observability

Phase 1 establishes request IDs, structured JSON logs, and honest health endpoints.

Phase 7 adds Prometheus measurements, OpenTelemetry traces, and execution-log retention. API submission, scheduling delay, claim, and handler execution form useful trace boundaries. Metrics come from real transitions and database queries. The UI never manufactures missing values.

## Security and deployment

Phase 1 targets a single trusted control plane in a local development environment. Infrastructure ports are private to Compose by default.

Authentication, authorization, and transport security are required before untrusted-network exposure. Database roles use least privilege, configuration secrets are excluded from Git, and sensitive payloads are not logged.

Multi-tenant authorization is intentionally outside the initial scope. Surrogate resource identifiers and explicit API boundaries avoid unnecessary obstacles to later workspace scoping, but do not claim tenant isolation.

## Scalability path

The first scalability lever is efficient PostgreSQL access: selective indexes, short transactions, bounded batches, adaptive polling, queue limits, and payload limits.

If measurements later show dispatch contention, Phase 9 may introduce a rebuildable Redis dispatch index, partitioning, or payload offload. These are optimizations with correctness fallback, not new sources of truth.
