# Relay execution model

## Scope

This document describes how a Relay worker executes a claimed job in Phase 3: the handler contract, allow-list resolution, validation, result reporting, failure classification, and the guarantees around execution.

## Execution guarantees

Relay does **not** provide exactly-once execution of arbitrary application code.

Phase 3 provides:

- A durable job record and a single active fenced assignment per job.
- Atomic claiming, so two workers cannot both own the same job at the same time.
- Rejection of late, duplicate, or unrelated reports.
- Worker capacity enforcement.

Phase 3 does not yet provide automatic redelivery or retries. If a worker dies mid-execution, its lease expires and the job becomes terminally `FAILED` with `assignment_expired` until Phase 4 adds retry policy. A handler may also perform an external side effect and die before reporting; Relay cannot infer whether that effect occurred. Handlers must therefore be written to be idempotent.

## Task registry

Only handlers registered in the worker process are executable:

```python
from relay.worker.tasks import TaskContext, TaskRegistry

registry = TaskRegistry()

@registry.register("billing.charge")
async def charge(context: TaskContext) -> dict[str, object]:
    ...
```

Rules:

- Task type names are explicit strings stored on the job.
- Duplicate registration raises `ValueError`.
- Unknown task types are never imported or evaluated dynamically.
- A job payload cannot name a Python module, class, or callable.
- Each worker builds its registry at startup. The same task type can be registered in multiple workers.

Workers without a matching handler claim the job and then report `handler_not_found`. In a future phase, capability-aware claiming can avoid that.

## Handler contract

A handler receives a `TaskContext` and returns either a JSON value directly or an awaitable resolving to one.

```python
async def handler(context: TaskContext) -> dict[str, object]:
    ...
```

The runtime supports both synchronous and asynchronous handlers.

### TaskContext

| Field | Description |
| --- | --- |
| `job_id` | The logical job UUID. |
| `assignment_id` | The execution assignment UUID. |
| `task_type` | Registered task type. |
| `payload` | The JSON payload submitted with the job. |
| `metadata` | Optional JSON metadata submitted with the job. |
| `worker_name` | Executing worker identity. |
| `logger` | Structlog logger bound with job and assignment identifiers. |

`context.parse(Model)` validates the payload through a Pydantic model. A validation failure becomes a `TaskFailed` with code `invalid_payload` and serializable error details.

```python
class ChargeInput(BaseModel):
    customer_id: str
    amount_cents: int

async def charge(context: TaskContext) -> dict[str, object]:
    data = context.parse(ChargeInput)
    ...
```

## Results

- Results must be JSON serializable.
- Results are limited to 256 KiB.
- The assignment and job both persist the result.
- Execution metadata, currently `duration_ms`, is persisted on the assignment.
- The job's `completed_at` and `duration_ms` are computed by the control plane from database time.

A non-serializable or oversized result is reported as a failure with `invalid_result` or `result_too_large`.

## Failures

| Failure | `failure_reason` | Error code |
| --- | --- | --- |
| No registered handler | `task_failed` | `handler_not_found` |
| `TaskFailed` from the handler | `task_failed` | Handler-provided code |
| Payload model validation | `task_failed` | `invalid_payload` |
| Unexpected exception | `handler_exception` | `handler_exception` |
| Invalid or oversized result | `task_failed` | `invalid_result` / `result_too_large` |

Expected application failures should raise `TaskFailed`:

```python
raise TaskFailed(
    "insufficient_funds",
    "The account cannot cover this charge.",
    {"available_cents": 1200},
)
```

Unexpected exceptions are logged with a traceback in the worker and reported with the exception type and message. Full server tracebacks stay out of the API.

## Execution flow

```text
claim assignment
  -> register assignment as active in the worker
  -> resolve handler in the allow-list
  -> build TaskContext
  -> execute handler outside any database transaction
  -> validate result
  -> report success with fencing token
or
  -> classify failure
  -> report failure with fencing token
```

Heartbeats continue during execution and extend the assignment lease. The worker never holds a database transaction while the handler runs; it talks to the API over HTTP.

## Concurrency

`--concurrency` controls how many jobs one worker process executes simultaneously.

- The claim loop does not claim beyond local capacity.
- The server independently enforces capacity under a worker row lock.
- Every claimed assignment runs as its own asyncio task.
- Results are reported independently.

The worker loop is cooperative asyncio, not multiple OS threads. Multiple workers are separate OS processes, which is what makes the system distributed.

## Graceful shutdown

On SIGINT/SIGTERM:

1. Stop claiming new jobs.
2. Keep heartbeating active assignments.
3. Wait up to the shutdown timeout for tasks to finish.
4. Report completed results.
5. Deregister if no active jobs remain.

Forced termination cannot run this path. The lease and reaper handle that case.

## Example tasks

`relay.worker.examples` is loaded only with `--examples`:

| Task type | Behavior |
| --- | --- |
| `examples.echo` | Returns `{"echo": payload}`. |
| `examples.structured` | Validates `{name, count}` and returns structured greeting data. |
| `examples.always_fails` | Raises an expected `TaskFailed`. |
| `examples.sleep` | Sleeps up to 30 seconds; used by distributed tests. |

These examples are development and test fixtures, not production engine behavior.

## Timeouts and cancellation

- `timeout_seconds` is stored on jobs but not enforced in Phase 3.
- Running-job cancellation is not implemented.
- Cancelled asyncio tasks during forced shutdown do not report a result; their assignment expires.

## Security

- A worker executes only code present in its own process.
- Job payloads are untrusted data, not code.
- Worker tokens are not passed to handlers.
- Handlers should avoid logging sensitive payload fields.

## Phase 4 reliability additions

- A failed attempt is classified as retryable, permanent, timeout, worker loss, or cancellation.
- Retryable failures move the job to `RETRY_WAIT` with `next_retry_at`; the retry scheduler returns it to `QUEUED`.
- Permanent failures and exhausted retries create a dead-letter entry.
- `attempt_number` is available in `TaskContext` and increments per claim.
- `timeout_seconds` is enforced by the worker for awaitable handlers with `asyncio.wait_for`, and by the control plane through the assignment execution deadline.
- Cancelling a running job sets `cancel_requested_at`. The heartbeat reports the assignment to the worker, which cancels the local task and reports cancellation.
- Timeout and cancellation are cooperative: Python cannot forcibly stop arbitrary user code, especially synchronous blocking handlers or code that suppresses `CancelledError`. Stale reports are still fenced.

Detailed behavior is in [RETRY_POLICIES.md](RETRY_POLICIES.md), [LEASES_AND_RECOVERY.md](LEASES_AND_RECOVERY.md), [FAILURE_CLASSIFICATION.md](FAILURE_CLASSIFICATION.md), [DEAD_LETTER_QUEUES.md](DEAD_LETTER_QUEUES.md), and [IDEMPOTENCY.md](IDEMPOTENCY.md).
