# Workflow execution

## Start

`POST /api/v1/workflows/{id}/executions` requires an `ACTIVE` workflow. The request may select a version and pass parameters.

Starting creates:

- One `WorkflowExecution` in `RUNNING`.
- One `WorkflowStepExecution` per definition step.
- Jobs for root steps whose conditions permit execution.
- Workflow status `RUNNING`.

## Scheduling ready steps

For each `PENDING` step:

1. Every dependency must be terminal.
2. If a condition exists, evaluate it against dependency step statuses and outputs.
3. If it is false, mark `SKIPPED`.
4. Without a condition, every dependency must be `COMPLETED`; otherwise mark `SKIPPED`.
5. Resolve `input_from` references from dependency outputs.
6. Create a normal Relay job and mark the step `SCHEDULED`.

The loop repeats because skipping or scheduling a step can unlock another.

## Job synchronization

When a workflow job becomes terminal, the orchestrator updates the step:

| Job outcome | Step outcome |
| --- | --- |
| `COMPLETED` | `COMPLETED`, output stored |
| `FAILED` | `FAILED`, error stored |
| `CANCELLED` | `CANCELLED` |

A job in `RETRY_WAIT` remains `SCHEDULED`; the workflow does not treat a retry as a terminal step failure.

## Completion

The execution finalizes when every step is terminal. It becomes `COMPLETED` if there are no fatal failed steps and `FAILED` otherwise. The workflow status mirrors the outcome.

## Pause and resume

Pausing prevents new steps from being scheduled. Already running jobs continue. Resuming re-evaluates the graph without creating duplicate jobs because a step execution stores at most one job.

## Cancellation

Cancellation marks unscheduled steps cancelled, then requests cancellation of active jobs in separate transactions. Queued jobs cancel immediately; running jobs receive a cooperative cancellation request. The execution is `CANCELLED` even if handler code has not yet stopped.

## Recovery

The maintenance loop calls `WorkflowOrchestrator.reconcile()`. It locks one running execution at a time with `SKIP LOCKED`, synchronizes step rows from job state, schedules ready steps, and finalizes when appropriate. This recovers from API restarts or missed in-transaction notifications.

## Locking

- Assignment reporting locks worker -> assignment -> job, then the workflow execution and step.
- Reconciliation locks execution -> step.
- Orchestration does not lock other running jobs; it reads their committed state and inserts new jobs.
- Step uniqueness and one job per step prevent duplicate scheduling.
