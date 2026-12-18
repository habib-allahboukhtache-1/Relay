# Workflow failure handling

## Strategies

### FAIL_FAST

A required step failure stops new scheduling. Remaining `PENDING` steps become `SKIPPED` with `workflow_fail_fast`. Already running jobs finish (or are cooperatively cancelled by an explicit cancellation request). The execution becomes `FAILED` when all steps are terminal.

### CONTINUE

Independent steps continue to be scheduled. The execution is `FAILED` at the end if any required step failed.

### IGNORE_OPTIONAL_FAILURES

Optional step failures never fail the workflow. Required failures still produce a failed execution.

## Optional steps

`optional: true` means a failed step does not make the execution fail. Downstream steps still need a condition to run after a failure; the default gate requires `COMPLETED` dependencies.

A fallback step can explicitly run on failure:

```json
{
  "id": "fallback",
  "depends_on": ["primary"],
  "condition": {
    "kind": "step_status",
    "step": "primary",
    "statuses": ["FAILED"]
  }
}
```

## Integration with retries

A workflow job's `RETRY_WAIT` is not a step failure. Phase 4 retry policy runs first. Only a terminal job outcome (`FAILED`, `CANCELLED`) updates the step.

## Failure records

Failed step executions store the job's structured error on the step. Failed executions store `failure_reason = step_failed` and the failing step IDs. All attempts remain in `job_assignments`.

## Cancellation versus failure

Cancel is an operator action: execution status is `CANCELLED`, not `FAILED`. A cancelled underlying job is recorded as `CANCELLED` on its step.
