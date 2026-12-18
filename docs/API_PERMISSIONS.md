# API permissions

## Scopes

| Scope | Grants |
| --- | --- |
| `jobs:read` | Jobs, attempts, assignments, recovery summaries, retries, dead-letter reads |
| `jobs:write` | Job submission/cancel, retry policy, dead-letter requeue/discard |
| `queues:read` | Queue listing, details, stats, queue jobs |
| `queues:write` | Queue creation and mutation |
| `workers:read` | Worker listing, details, assignments |
| `workers:write` | Drain and deregister |
| `schedules:read` | Schedule listing, details, previews, history |
| `schedules:write` | Schedule creation, update, enable, disable, archive |
| `workflows:read` | Workflow and execution reads |
| `workflows:write` | Workflow creation, versioning, activation, execution, controls |
| `analytics:read` | Reserved for later analytics endpoints |
| `webhooks:manage` | Webhook endpoints and delivery history |
| `api_keys:manage` | API key lifecycle |

Unknown scopes are rejected when a key is created.

## Enforcement

A single dependency on every public router authenticates the credential and derives the required scope from the request method and path prefix:

- Reads (`GET`, `HEAD`) require the resource's `:read` scope.
- Mutations require `:write`.
- Webhook and API-key routes require their `manage` scopes.

Missing scope returns `403 insufficient_scope` with the required scope in the problem detail. Missing or invalid credentials return `401`.

All public routes are guarded centrally; worker protocol routes use worker authentication instead. Development mode with authentication disabled grants all scopes.