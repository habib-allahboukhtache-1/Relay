# Failure classification

Classification lives in `relay.services.failures` and is shared by the worker runtime and control plane.

## Categories

| Category | Retryable | Typical cause |
| --- | --- | --- |
| `RETRYABLE` | Yes | Network reset/refusal, transient OS errors, handler requests retry. |
| `PERMANENT` | No | Invalid payload, unsupported task type, application exception. |
| `TIMEOUT` | Yes | Worker execution timeout or control-plane deadline. |
| `WORKER_LOST` | Yes | Assignment lease expired. |
| `CANCELLED` | No | Explicit cancellation. |

## Handler control

```python
from relay.worker.tasks import TaskFailed

raise TaskFailed(
    "upstream_unavailable",
    "The payment provider refused the connection.",
    {"provider": "payments"},
    retryable=True,
)
```

- `TaskFailed(retryable=True)` -> `RETRYABLE`.
- `TaskFailed` without `retryable` -> `PERMANENT`.
- Connection failures and known transient `OSError` codes -> `RETRYABLE`.
- `TimeoutError` -> `TIMEOUT`.
- Other unexpected exceptions -> `PERMANENT`; they are not blindly retried.

## Structured error record

Persisted on the job and assignment:

```json
{
  "category": "RETRYABLE",
  "code": "upstream_unavailable",
  "message": "The payment provider refused the connection.",
  "type": "TaskFailed",
  "retryable": true,
  "attempt_number": 1,
  "worker_id": "9b7a7c6a-54a6-4a90-923b-663f9f9c67ea",
  "timestamp": "2026-12-18T00:00:00Z",
  "details": {"provider": "payments"}
}
```

Error messages come from exceptions and handler-provided details. Handlers must not include credentials, tokens, or sensitive payload data in failure messages or details.
