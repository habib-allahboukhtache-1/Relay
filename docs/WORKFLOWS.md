# Workflows

## Model

A workflow is a versioned definition. Executions reference an immutable `WorkflowVersion`, so editing a workflow never rewrites the definition used by an existing run.

```text
Workflow (definition identity, status)
  ├── WorkflowVersion 1 (immutable JSON definition)
  ├── WorkflowVersion 2
  └── WorkflowExecution ── WorkflowStepExecution ── Job
```

## Statuses

Workflow: `DRAFT`, `ACTIVE`, `RUNNING`, `PAUSED`, `COMPLETED`, `FAILED`, `CANCELLED`.

Execution: `RUNNING`, `PAUSED`, `COMPLETED`, `FAILED`, `CANCELLED`.

Step: `PENDING`, `SCHEDULED`, `RUNNING`, `COMPLETED`, `FAILED`, `SKIPPED`, `CANCELLED`.

## Execution

1. A workflow is created in `DRAFT`.
2. Activate it (`ACTIVE`).
3. Start an execution; one `WorkflowStepExecution` row is created per step.
4. Root steps with satisfied conditions become ordinary Relay jobs.
5. When a step job reaches a terminal state, the orchestrator records the step outcome and evaluates downstream steps.
6. Independent branches run concurrently through normal queue/worker capacity.
7. The execution finishes when every step is terminal.

The workflow engine orchestrates jobs; it does not execute tasks itself. Workers, queues, retries, leases, and fencing are the Phase 3-4 infrastructure.

## Conditions

Conditions are structured data, never `eval`. Supported forms:

```json
{"kind":"step_status","step":"fetch","statuses":["FAILED"]}
{"kind":"step_output","step":"fetch","path":["order","total"],"operator":"equals","value":100}
{"kind":"all","conditions":[...]}
{"kind":"any","conditions":[...]}
{"kind":"not","conditions":[...]}
```

`step_output` supports `equals`, `not_equals`, `exists`, and `in`. Referenced steps must be direct dependencies. A false condition marks the step `SKIPPED`.

Without a condition, a step runs only when every dependency is `COMPLETED`.

## Data passing

`input_from` maps payload keys to prior step outputs:

```json
{
  "id": "charge",
  "depends_on": ["order"],
  "input_from": {
    "order_id": {"step": "order", "path": ["order", "id"]}
  },
  "payload": {"currency": "EUR"}
}
```

The resolved value is merged into the step payload. A missing path fails that step with `missing_dependency_output`. Only direct dependencies are accessible.

## Controls

- **Pause:** stops scheduling new steps. Running jobs continue.
- **Resume:** re-evaluates ready steps without duplicating existing step jobs.
- **Cancel:** marks the execution cancelled, cancels unscheduled steps, and requests cooperative cancellation of active jobs.

## Recovery

`WorkflowOrchestrator.reconcile()` scans running executions, synchronizes step rows with actual job states, schedules eligible steps, and finalizes completed executions. It is safe to repeat and is used by the maintenance loop after restarts.

## API

- `POST /api/v1/workflows`
- `POST /api/v1/workflows/validate`
- `GET /api/v1/workflows`
- `GET/PATCH /api/v1/workflows/{id}`
- `POST /api/v1/workflows/{id}/versions`
- `GET /api/v1/workflows/{id}/versions/{version}`
- `POST /api/v1/workflows/{id}/activate`
- `POST /api/v1/workflows/{id}/executions`
- `GET /api/v1/workflows/{id}/executions`
- `GET /api/v1/workflows/{id}/graph?execution_id=...`
- `POST /api/v1/workflows/{id}/pause|resume|cancel`
- `GET /api/v1/workflow-executions/{execution_id}`
- `GET /api/v1/workflow-executions/{execution_id}/steps`

## Frontend

The Workflows routes render real workflow definitions and, when an execution exists, real step statuses. The graph is a read-only React Flow canvas with node selection, pan, and zoom. No execution data is fabricated.
