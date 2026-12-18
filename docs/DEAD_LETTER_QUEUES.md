# Dead-letter queues

A dead-letter entry is a permanent-failure disposition attached to a job. The job remains `FAILED`; its payload, attempts, errors, and timestamps are preserved. Relay never deletes the original job to make a replay work.

## Entry reasons

| Reason | Cause |
| --- | --- |
| `max_attempts_exceeded` | Retryable failure with no attempts left. |
| `non_retryable_failure` | Permanent application, payload, configuration, or handler failure. |

Each entry also records the final failure code, error category, and dead-letter timestamp.

## Lifecycle

```text
FAILED job -> dead-letter entry
                   |
        +----------+-----------+
        |                      |
     requeue                discard
        |                      |
 new linked job         terminal, no replay
 (QUEUED, attempt 0)
```

- Requeue creates a new job with the original payload, queue, priority, timeout, and retry policy. It links `replayed_from_job_id`, resets attempts and timestamps, and does not reuse the idempotency key.
- Requeue is idempotent: repeating it returns the same new job.
- Discard requires `confirm=true` and a running job cannot be discarded after requeue.
- History remains on the original job and its assignments.

## API

- `GET /api/v1/dead-letters` with pagination and optional `reason`.
- `GET /api/v1/dead-letters/{id}` returns the entry, original job, and attempts.
- `POST /api/v1/dead-letters/{id}/requeue`.
- `POST /api/v1/dead-letters/{id}/discard` with `{"confirm": true, "reason": "..."}`.

No user authorization exists yet; Phase 10 adds it. The explicit confirmation flag is the current destructive-action boundary.
