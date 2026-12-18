# Error handling

## API problem format

```json
{
  "type": "about:blank",
  "title": "Conflict",
  "status": 409,
  "detail": "Job ... is RUNNING, not CANCELLED.",
  "instance": "/api/v1/jobs/...",
  "code": "invalid_job_transition",
  "request_id": "..."
}
```

Validation problems add `errors` entries with `location`, `message`, and `type`. Internal exception details and stack traces are never returned.

## Common codes

| Code | Status | Recovery |
| --- | --- | --- |
| `invalid_api_key` | 401 | Check the key or create a new one. |
| `api_key_expired` | 401 | Rotate or create a non-expired key. |
| `api_key_revoked` | 401 | Create a replacement key. |
| `insufficient_scope` | 403 | Use a key with the documented scope. |
| `invalid_worker_token` | 401 | Re-register the worker. |
| `worker_offline` | 401 | Re-register the worker. |
| `not_found` | 404 | Verify the resource ID. |
| `idempotency_key_conflict` | 409 | Reuse the key only with the original request. |
| `invalid_job_transition` | 409 | Re-read the job state. |
| `assignment_not_active` | 409 | The attempt is already terminal. |
| `invalid_fencing_token` | 409 | The worker's assignment is stale. |
| `worker_at_capacity` | 409 | Wait for an active job to finish. |
| `rate_limited` | 429 | Honor `Retry-After`. |
| `request_validation_failed` | 422 | Correct the highlighted fields. |
| `invalid_schedule` | 422 | Fix the schedule window or expression. |
| `invalid_webhook_destination` | 422 | Use a public HTTP(S) destination. |
| `internal_error` | 500 | Retry safe reads; report the request ID. |

## SDK errors

Both SDKs distinguish network/timeout failures from HTTP responses:

- Python: `RelayError`, `RelayNetworkError`, `RelayTimeoutError`, `RelayAPIError` and subclasses for authentication, authorization, validation, not-found, conflict, rate limit, and server errors.
- TypeScript: `RelayError`, `RelayNetworkError`, `RelayTimeoutError`, `RelayAPIError` and the equivalent subclasses.

API errors preserve status, code, detail, request ID, and validation information.