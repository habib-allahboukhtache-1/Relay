# Idempotency

## Four different concepts

| Concept | Relay behavior |
| --- | --- |
| Exactly-once submission | Supported through `Idempotency-Key`: one job per key and request fingerprint. |
| At-least-once execution | A recovered job may execute again. |
| Idempotent task effects | The handler's responsibility, using job/attempt IDs and stable business keys. |
| Duplicate report prevention | Fenced by assignment ID, bearer worker, active status, and fencing token. |

Relay does not claim exactly-once execution of arbitrary task code.

## Submission idempotency

Send `Idempotency-Key` with `POST /api/v1/jobs`.

- The first successful submission returns `201`.
- Repeating the same key and same canonical request returns the original job with `200` and `Idempotent-Replayed: true`.
- Reusing the key with different request content returns `409 idempotency_key_conflict`.
- A unique PostgreSQL constraint resolves concurrent submissions; one creates the job and the rest resolve to a replay.

**Retention:** the key is retained for the lifetime of the job. Relay has no automatic key-expiry cleanup in Phase 4; an operator archive/pruning phase can add it later. Keys are not exposed on the job response.

## Handler idempotency

Handlers receive stable `job_id`, `assignment_id`, and `attempt_number` values in `TaskContext`.

Recommended pattern:

1. Choose a business idempotency key, such as `order-123:charge`.
2. Record the effect and key atomically in the external system or application database.
3. On a duplicate attempt, detect the existing effect and return it rather than repeating it.

A handler that sends an email or charges a card without such a guard can perform the action twice after a worker crash.

## Duplicate reports

- A completed assignment cannot be reported again: `409 assignment_not_active`.
- A worker that no longer owns an assignment is rejected: `403 assignment_owned_by_other_worker`.
- An old fencing token is rejected: `409 invalid_fencing_token`.
- An expired assignment's late result is rejected.

Relay protects its own state. It cannot undo an effect that a stale worker already performed.
