# Relay reliability

## Delivery model

Relay provides **at-least-once execution intent**, not exactly-once effects.

- Submission can be made idempotent with `Idempotency-Key`.
- One active fenced assignment exists per job.
- Stale, duplicate, and unrelated reports are rejected.
- A worker can perform an external effect and die before reporting; Relay cannot know whether it happened. Handlers must be idempotent.

## Failure handling path

```text
execution failure / timeout / lost worker
        |
        v
classify failure
        |
        v
attempt_count < max_attempts and retryable?
   yes  |                         no
        v                         v
  RETRY_WAIT                  FAILED + dead letter
  next_retry_at
        |
  retry scheduler (due)
        |
        v
     QUEUED -> claimed as next attempt
```

Cancellation suppresses retries. A cancelled running job is reported through the worker protocol.

## Maintenance services

The API maintenance loop runs three independent services:

1. **Worker reaper** marks workers `UNHEALTHY`, then `OFFLINE`.
2. **Recovery service** expires leases, detects execution deadlines, retries or dead-letters jobs, and releases worker capacity.
3. **Retry scheduler** activates `RETRY_WAIT` jobs whose `next_retry_at` is due.

All state is persisted in PostgreSQL. Each service uses row locks and is safe to repeat or run concurrently. A PostgreSQL outage pauses maintenance; work resumes from persisted state when connectivity returns.

## What is guaranteed

Tested: retry scheduling, max-attempt enforcement, non-retryable dead-lettering, timeout recovery, lease expiry recovery, fencing, repeated recovery, concurrent retry activation, concurrent idempotent submission, and multi-process recovery after worker loss.

Not guaranteed: exactly-once application effects, forced termination of arbitrary user code, or execution under database outage.
