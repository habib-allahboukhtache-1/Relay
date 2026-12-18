# Workflow definitions

## Shape

```json
{
  "schema_version": 1,
  "name": "order-fulfillment",
  "description": "Fetch, charge, and notify.",
  "failure_strategy": "FAIL_FAST",
  "steps": [
    {
      "id": "fetch",
      "name": "Fetch order",
      "task_type": "orders.fetch",
      "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
      "payload": {"order_id": "order-123"},
      "timeout_seconds": 30,
      "retry_policy": {"max_attempts": 3}
    },
    {
      "id": "charge",
      "name": "Charge card",
      "task_type": "billing.charge",
      "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
      "depends_on": ["fetch"],
      "input_from": {
        "order_id": {"step": "fetch", "path": ["order", "id"]}
      }
    }
  ]
}
```

Schema version 1 is the only accepted version. Unknown fields are rejected.

## Step fields

| Field | Required | Notes |
| --- | --- | --- |
| `id` | Yes | Unique lowercase identifier, `[a-z][a-z0-9_-]*`, max 100. |
| `name` | Yes | Display name. |
| `task_type` | Yes | Valid Relay task type syntax. |
| `queue_id` | Yes | Existing queue. |
| `payload` | No | Static JSON payload. |
| `input_from` | No | Map of payload key to `{step, path}` output reference. |
| `depends_on` | No | Step IDs that must reach a terminal state first. |
| `condition` | No | Structured condition. Referenced steps must be direct dependencies. |
| `timeout_seconds` | No | 1-86400. |
| `retry_policy` | No | Phase 4 retry policy for the generated job. |
| `optional` | No | Optional step failures do not fail the workflow. |

## Validation rules

- At least one step and at most 200.
- Step IDs are unique.
- Dependencies exist, are not self-references, and contain no duplicates.
- The graph is acyclic.
- Condition and `input_from` references are direct dependencies.
- Queue IDs exist when the workflow is created, versioned, or activated.
- Conditions use only supported kinds and operators.

`POST /api/v1/workflows/validate` validates the structure and queue references without persisting anything.
