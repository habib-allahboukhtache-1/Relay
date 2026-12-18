# Retry policies

A `RetryPolicy` is validated JSON stored on a job and as a queue default.

| Field | Default | Meaning |
| --- | --- | --- |
| `max_attempts` | 3 | Total executions, including the first. Range 1-20. |
| `strategy` | `EXPONENTIAL` | `FIXED` or `EXPONENTIAL`. |
| `initial_delay_seconds` | 5 | Delay after the first failure. |
| `max_delay_seconds` | 300 | Upper bound for any delay. |
| `backoff_multiplier` | 2 | Growth factor for exponential retries. |
| `jitter` | 0.2 | Fraction randomly subtracted from the base delay. |

Delay for failed attempt `n`:

```text
FIXED:       base = initial
EXPONENTIAL: base = initial * multiplier^(n - 1)
base = min(base, max_delay)
delay = base - random(0, base * jitter)
```

Jitter is subtractive, so a delay never exceeds the capped base and can reach zero with full jitter. This reduces synchronized retry storms.

Resolution order at submission:

1. Explicit job `retry_policy`.
2. Queue `default_retry_policy`.
3. Built-in default.

The resolved policy is snapshotted on the job. Queue changes do not rewrite existing jobs. An active job's policy can be updated through the retry-policy endpoint while it is `PENDING`, `QUEUED`, or `RETRY_WAIT`; a `RETRY_WAIT` job's next activation is recomputed.

Retryable categories are `RETRYABLE`, `TIMEOUT`, and `WORKER_LOST`. A handler can request retry with `TaskFailed(..., retryable=True)`.
