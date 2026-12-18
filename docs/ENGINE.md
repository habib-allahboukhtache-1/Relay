# Relay job engine

## Scope

Phase 2 implements the durable core of Relay's job engine:

- Queue management.
- Job submission and validation.
- Durable PostgreSQL persistence.
- A centralized lifecycle state machine.
- Job retrieval, filtering, search, and pagination.
- Priority and FIFO ordering.
- Cancellation of eligible jobs.
- Internal transition primitives for future worker integration.

It does not implement workers, claiming, leases, retries, dead letters, recurring schedules, workflows, or automatic execution. A `PENDING` job with a future `scheduled_at` stays pending until scheduling is added in Phase 5.

## Lifecycle

| State | Meaning | Terminal |
| --- | --- | --- |
| `PENDING` | Accepted but not eligible. Currently used for jobs scheduled in the future. | No |
| `QUEUED` | Eligible for a future worker claim. | No |
| `RUNNING` | Owned by an execution. Phase 2 exposes no claim API. | No |
| `COMPLETED` | Finished successfully. | Yes |
| `FAILED` | Finished unsuccessfully. | Yes |
| `CANCELLED` | Cancelled before or instead of execution. | Yes |

### Transition matrix

| From | Allowed to |
| --- | --- |
| `PENDING` | `QUEUED`, `CANCELLED` |
| `QUEUED` | `RUNNING`, `CANCELLED` |
| `RUNNING` | `COMPLETED`, `FAILED` |
| `COMPLETED` | none |
| `FAILED` | none |
| `CANCELLED` | none |

`RUNNING -> CANCELLED` is deliberately absent. Cancelling active work requires worker cooperation, which Phase 3 introduces. Terminal jobs are immutable; a future manual retry must create a linked new job rather than rewriting history.

All transitions are validated by `relay.services.state`. The API cannot set a status directly. Internal services expose `start`, `complete`, and `fail` for the future worker runtime, but Phase 2 exposes no HTTP route for them.

### Recorded timestamps

- `created_at`, `updated_at`: maintained by the database.
- `started_at`: set on `RUNNING`.
- `completed_at`: set on `COMPLETED` or `FAILED`.
- `cancelled_at`: set on `CANCELLED`.
- `duration_ms`: derived when an execution finishes, using the job start time.

## Submission behavior

1. The queue row is read with `FOR SHARE`, so concurrent submissions proceed while deactivation waits for them.
2. A missing queue returns `404`; an inactive queue returns `409 queue_inactive`.
3. Priority defaults to the queue's `default_priority` when the submission omits it.
4. The job is inserted as `PENDING`.
5. Database time decides whether it is immediately eligible.
6. A job with no schedule, or a schedule in the past, transitions `PENDING -> QUEUED` in the same transaction.
7. A job with a future schedule remains `PENDING` with its schedule preserved.

Payloads are JSON only and limited to 256 KiB of encoded JSON. Arbitrary Python objects are never accepted.

## Queue behavior

Queues have a lowercase slug name, optional description, active flag, and default priority. New jobs cannot be submitted to an inactive queue. Existing queued jobs are not automatically cancelled by deactivation; Phase 3 must decide whether inactive queues are skipped during claiming.

Queue configuration changes and activation changes lock the queue row for update. Duplicate names are rejected by a unique database constraint, including under concurrent creation.

Queues are never deleted in Phase 2. The foreign key uses `ON DELETE RESTRICT`, so jobs cannot be orphaned.

## Priority convention

- Priority is an integer from `0` to `100`.
- **Higher numbers execute first.**
- Jobs with equal priority are ordered FIFO by `created_at`, then by UUID for a deterministic tie-break.
- Dispatch order is `priority DESC, created_at ASC, id ASC`.
- General job listing defaults to newest-first; callers request dispatch order with `order_by=priority`.
- Queue-scoped job listing defaults to dispatch order.

The `ix_jobs_dispatch_order` index covers queue, status, descending priority, creation time, and ID.

## Concurrency model

Phase 2 establishes safe primitives without implementing distributed claiming:

| Operation | Locking |
| --- | --- |
| Job submission | Queue row `FOR SHARE` |
| Queue update / activate / deactivate | Queue row `FOR UPDATE` |
| Cancel / start / complete / fail | Job row `FOR UPDATE` |

Write services own exactly one database transaction and commit it themselves. No transaction is held while user code executes, because user code execution does not exist yet.

Concrete race outcomes covered by tests:

- Two simultaneous cancels produce one success and one conflict.
- Concurrent queue creation with the same name produces one success and one conflict.
- A queue cannot be deactivated in the middle of a submission that already observed it as active.

## Phase 3 integration

Phase 3 built on this engine without changing the meaning of existing job states:

- `JobAssignment` records now carry lease expiry, fencing tokens, worker ownership, and per-assignment outcomes.
- Workers claim queued jobs with `FOR UPDATE SKIP LOCKED` in dispatch order.
- Claims and reports reuse the same centralized transition rules for `QUEUED -> RUNNING` and `RUNNING -> COMPLETED/FAILED`.
- Heartbeats extend active assignment leases.
- Expired assignments fail the job terminally with `assignment_expired`.
- `retry_wait`, cooperative running-job cancellation, and attempt-derived duration remain future work.

See [DISTRIBUTED_ARCHITECTURE.md](DISTRIBUTED_ARCHITECTURE.md) for the worker system.

## Known limitations

- Scheduled jobs are not automatically activated.
- No retries, backoff, or dead-letter handling; an expired assignment fails the job terminally.
- Running jobs cannot yet be cooperatively cancelled.
- No submission idempotency key yet.
- Offset pagination is used; deep pages will need cursor pagination at scale.
- Request bodies are validated after parsing; a reverse proxy body limit is still required for production.
- Management endpoints have no user authentication or authorization yet; worker protocol endpoints use bearer tokens.
- Queue deletion and job deletion are not supported.
- No job event history table yet; assignments and status timestamps provide the current audit surface.
