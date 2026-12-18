# Engineering decisions

This document is the decision log for Relay. Each entry records the context, decision, and practical consequences. Later entries may supersede earlier ones; superseded decisions remain in the history.

## ADR-001 — Modular backend with independent processes

**Status:** Accepted

**Context.** Relay needs separate API, scheduling, worker, and recovery workloads. Separating them into unrelated microservices would duplicate policy and make transaction boundaries harder to reason about.

**Decision.** Use one modular Python package with independently runnable processes. Domain services own policy; adapters own FastAPI, SQLAlchemy, PostgreSQL, Redis, and worker transport details.

**Consequences.**

- Cross-process behavior requires explicit contracts and integration tests.
- Development and deployment remain simpler than independent services.
- Domain code can be reused without importing a web framework.

## ADR-002 — PostgreSQL is authoritative

**Status:** Accepted

**Context.** Correct job delivery depends on durable state, atomic claims, constraints, and recovery after process failure.

**Decision.** PostgreSQL owns jobs, attempts, queues, leases, retry state, dead-letter records, and execution history.

**Consequences.**

- Dispatch has a measurable PostgreSQL cost.
- Recovery and correctness can be tested against the actual database.
- State transitions use short transactions and conditional writes.

## ADR-003 — Redis is disposable acceleration

**Status:** Accepted

**Context.** Redis is useful for fast hints, caches, and rate limiting, but dual-writing authoritative state creates consistency ambiguity.

**Decision.** Redis may accelerate or notify but never exclusively own execution truth. Redis loss must degrade latency rather than correctness.

**Consequences.**

- Dispatch retains a PostgreSQL polling fallback.
- Caches require bounded staleness and invalidation rules.
- Redis locks are not used as correctness fencing.

## ADR-004 — At-least-once execution

**Status:** Accepted

**Context.** A worker can fail after performing an external side effect but before acknowledging it. No generic coordinator can infer whether that side effect occurred.

**Decision.** Promise at-least-once execution. Use submission idempotency, attempt identity, leases, and fencing to protect Relay state. Require idempotent application handlers.

**Consequences.**

- Duplicate application effects remain possible and must be documented.
- SDKs will make idempotency straightforward.
- Fault-injection tests must cover the ambiguous outcome window.

## ADR-005 — Workers use outbound HTTP

**Status:** Accepted

**Context.** Workers may run in private networks and should not require inbound control-plane connectivity.

**Decision.** Workers initiate registration, claim, heartbeat, completion, and failure requests through a separately authenticated internal API.

**Consequences.**

- The protocol needs explicit versioning and service authentication.
- Claim behavior can be tested without a separate broker.
- Long-lived connections and request overhead require measurement in Phase 9.

## ADR-006 — Terminal jobs are immutable

**Status:** Accepted

**Context.** Retrying a terminal job in place complicates idempotency, audit history, and stale-worker fencing.

**Decision.** Manual retry and dead-letter replay create a new linked job. The original job and attempts remain immutable.

**Consequences.**

- Job lineage needs an explicit relationship.
- Queries must expose both original and replacement jobs.
- Audit history remains straightforward to interpret.

## ADR-007 — Database time for eligibility and leases

**Status:** Accepted

**Context.** Worker and scheduler clocks can drift, causing premature expiry or delayed activation.

**Decision.** Use database time for authoritative scheduling and lease decisions. Worker clocks may be used only for display and local diagnostics.

**Consequences.**

- Database availability becomes part of correctness.
- Tests should inject controlled database times where practical.
- Client timestamps are informational unless explicitly accepted as user intent.

## ADR-008 — One trusted control plane initially

**Status:** Accepted

**Context.** Relay is initially a single deployment for one trusted organization or environment. Premature tenant isolation would expand Phase 1 without product evidence.

**Decision.** Do not add tenant identifiers or tenant authorization in the initial schema. Use surrogate resource identifiers and keep authorization outside domain models.

**Consequences.**

- The deployment is not safe for public untrusted access without authentication.
- Multi-tenant adoption later requires a deliberate schema and authorization phase.
- The interface must not imply isolation that does not exist.

## ADR-009 — FastAPI versioned API, separate internal protocol

**Status:** Accepted

**Context.** Public resource contracts and worker transport evolve at different rates and require different protection.

**Decision.** Public APIs use `/api/v1`; worker APIs use `/internal/v1`; operational health endpoints remain unversioned.

**Consequences.**

- OpenAPI can expose public routes separately from internal worker routes.
- Authentication policy can differ by route namespace.
- SDK generation targets only the supported public contract.

## ADR-010 — Error responses use problem details

**Status:** Accepted

**Context.** Clients need stable, actionable errors without implementation details.

**Decision.** Use RFC 9457-style `application/problem+json` responses with stable error codes, safe details, and request IDs.

**Consequences.**

- Domain and transport errors require explicit mappings.
- Internal exceptions remain in server logs.
- SDKs can parse one consistent error shape.

## ADR-011 — Migrations are explicit and expand-contract

**Status:** Accepted

**Context.** Destructive schema changes can make rolling deployments and rollback unsafe.

**Decision.** Use reviewed Alembic migrations, deterministic naming conventions, and expand-and-contract changes. A dedicated migration process runs before the API.

**Consequences.**

- Releases may require multiple compatible schema steps.
- Migration application is tested against an empty PostgreSQL database.
- The application never silently mutates production schema on startup.

## ADR-012 — Real infrastructure in integration and browser tests

**Status:** Accepted

**Context.** SQLite and mocked Redis do not reproduce PostgreSQL constraints, concurrency, or network failure behavior.

**Decision.** Integration and Playwright tests run against real PostgreSQL and Redis instances. Unit tests may isolate pure logic, but infrastructure behavior is never replaced with an unqualified mock.

**Consequences.**

- Tests require Docker.
- CI runs longer but validates operational assumptions.
- Failure injection can use real connection and container boundaries.

## ADR-013 — npm and uv for reproducible dependency management

**Status:** Accepted

**Context.** The host has npm but not uv or pnpm. The project benefits from locked Python dependencies without adding a second JavaScript package manager.

**Decision.** Use npm with a committed lockfile for the frontend and uv with a committed lockfile for the backend. Pin production container runtimes separately.

**Consequences.**

- Local backend setup requires uv or the supplied container.
- npm and uv versions should be pinned in CI where practical.
- Dependency upgrades occur explicitly through lockfile updates.

## ADR-014 — Frontend is a server-client application

**Status:** Accepted

**Context.** The dashboard needs real backend data and must never connect directly to infrastructure.

**Decision.** Use Next.js App Router Server Components for initial reads and small Client Components for interaction. Keep API access in a server-only client.

**Consequences.**

- Initial views can render authoritative data without exposing internal credentials.
- Real-time behavior later needs an explicit refresh or event strategy.
- Client bundles contain interaction, not orchestration policy.

## ADR-015 - Lifecycle states are explicit and terminal states immutable

**Status:** Accepted

**Context.** The engine needs states that workers, schedulers, and operators can share without ambiguous meanings.

**Decision.** Phase 2 uses `PENDING`, `QUEUED`, `RUNNING`, `COMPLETED`, `FAILED`, and `CANCELLED`. Transitions are centralized in `relay.services.state`. A retry-wait state is deliberately deferred to Phase 4.

**Consequences.**

- `PENDING` currently means "accepted but not eligible", primarily future-scheduled work.
- `RUNNING -> CANCELLED` waits for worker cooperation rather than pretending cancellation is immediate.
- Terminal jobs are never reopened; future retries create linked jobs.

## ADR-016 - Higher numeric priority runs first

**Status:** Accepted

**Context.** Queue ordering must be unambiguous and efficient to query.

**Decision.** Priority is an integer from 0 to 100. Higher values run first. Equal priorities are FIFO by creation time, then UUID. Dispatch order is `priority DESC, created_at ASC, id ASC`.

**Consequences.**

- Jobs inherit a queue default when priority is omitted.
- A descending-priority composite index supports dispatch queries.
- Strict global FIFO is not promised across concurrent workers.

## ADR-017 - Write services own short row-locked transactions

**Status:** Accepted

**Context.** Concurrent submissions, queue changes, and cancellations can otherwise observe stale state.

**Decision.** Submission holds a shared queue lock; queue mutation and job transitions hold exclusive row locks. Each write service commits exactly one unit of work. No lock is held while user code executes.

**Consequences.**

- Concurrent cancellation has a single winner.
- Queue deactivation cannot race a submission that already observed an active queue.
- Distributed claiming in Phase 3 must use `SKIP LOCKED` rather than these single-row patterns.

## ADR-018 - Deactivation blocks new work without cancelling existing work

**Status:** Accepted

**Context.** Operators need a reversible way to stop intake without silently destroying queued jobs.

**Decision.** An inactive queue rejects new submissions. Its existing jobs keep their state. Phase 3 decides how claiming treats inactive queues.

**Consequences.**

- Deactivation is safe and reversible.
- Queue semantics remain explicit as workers are introduced.

## ADR-019 - Offset pagination for the core engine

**Status:** Accepted

**Context.** Phase 2 needs deterministic pagination without building the final high-volume query layer.

**Decision.** List endpoints use `limit` and `offset` with stable ordering and a total count.

**Consequences.**

- Pages are simple and inspectable.
- Deep offsets and concurrent writes can shift results.
- Phase 9 may add cursor pagination for the dispatch hot path.

## ADR-020 - Worker authentication uses one-time hashed bearer tokens

**Status:** Accepted

**Context.** Workers need a credential that does not expose a shared global secret and does not leave raw secrets at rest.

**Decision.** Registration issues a random per-worker token. Only its SHA-256 hash is stored. Every protocol request except registration presents it as a bearer credential. Re-registration of an eligible offline worker rotates the token.

**Consequences.**

- Tokens are shown once and never logged.
- A restarted worker must register again.
- Token revocation is implicit in going offline or being replaced.
- TLS remains a deployment requirement before untrusted-network exposure.

## ADR-021 - Assignments are fenced and unique while active

**Status:** Accepted

**Context.** A worker can stall, lose connectivity, or continue running after its lease expires. Application checks alone cannot prevent a late worker from overwriting newer state.

**Decision.** Every claim creates an assignment with a UUID fencing token and lease. A partial unique index permits one ACTIVE assignment per job. Reports must match worker, assignment, ACTIVE status, and fencing token.

**Consequences.**

- Late and duplicate reports are rejected.
- Relay state is protected even when a stale worker keeps executing.
- External side effects still require idempotent handlers.
- Attempt history is preserved instead of overwriting a single ownership field.

## ADR-022 - Claiming uses row locks with SKIP LOCKED

**Status:** Accepted

**Context.** Multiple workers must claim concurrently without taking the same job or blocking each other on unrelated jobs.

**Decision.** Lock the worker row for capacity, then select one queued job ordered by priority and FIFO with `FOR UPDATE SKIP LOCKED`. Create the assignment and transition the job in the same transaction.

**Consequences.**

- Different workers claim different jobs concurrently.
- A worker's claims serialize on its own capacity row.
- PostgreSQL remains the dispatch bottleneck until measurements justify acceleration.
- Strict global FIFO is not promised.

## ADR-023 - Worker statuses and heartbeat thresholds are distinct

**Status:** Accepted

**Context.** A single timeout conflates temporary network delay with a dead worker.

**Decision.** Use STARTING, ONLINE, BUSY, DRAINING, UNHEALTHY, and OFFLINE. UNHEALTHY means heartbeats are late but the worker may recover. OFFLINE means the token is no longer accepted. Defaults are 10-second heartbeats, 30-second unhealthy threshold, and 90-second offline threshold. Assignments carry a 60-second lease renewed by heartbeat.

**Consequences.**

- Recovering a delayed worker does not require re-registration.
- Offline workers require a new registration.
- Configuration validation prevents inverted thresholds.

## ADR-024 - Expired assignments fail terminally in Phase 3

**Status:** Accepted

**Context.** Stale workers must not retain jobs indefinitely, but retry policy and reassignment belong to Phase 4.

**Decision.** When a lease expires, the maintenance loop marks the assignment EXPIRED, fails the RUNNING job with `assignment_expired`, and releases capacity. It does not requeue the job.

**Consequences.**

- The system never reports a stale job as running forever.
- A worker crash currently loses the job until Phase 4 adds retry or redelivery.
- Phase 4 can replace the terminal outcome without changing ownership or fencing rules.

## ADR-025 - Task execution is an explicit allow-list

**Status:** Accepted

**Context.** Task payloads are untrusted input and must never select arbitrary code.

**Decision.** Workers build a TaskRegistry at startup. Only registered task type strings can execute. The context offers Pydantic payload validation, and results are checked for JSON compatibility and size before reporting.

**Consequences.**

- Payloads cannot import modules or invoke arbitrary callables.
- Workers must be deployed with the handlers they intend to run.
- Unknown task types produce an observable `handler_not_found` failure.

## ADR-026 - Polling is the Phase 3 dispatch transport

**Status:** Accepted

**Context.** Redis hints could reduce claim latency but add failure modes before dispatch throughput is a measured problem.

**Decision.** Workers poll the claim endpoint with a configurable interval. Redis remains disposable acceleration and is not part of claim correctness.

**Consequences.**

- No notification loss can cause a missed claim.
- Idle workers create predictable polling load.
- Redis push or long polling can be evaluated in Phase 9 with measurements.

## ADR-027 - Recurring schedules materialize ordinary jobs

**Status:** Accepted

**Decision.** Schedules are persistent definitions processed by a bounded runner. Each occurrence creates a normal Relay job and a unique history row; the scheduler never executes task code.

**Consequences.** Scheduling inherits queue, worker, retry, lease, and dead-letter behavior. Occurrence uniqueness and schedule row locks prevent duplicates across scheduler instances.

## ADR-028 - Cron uses wall-clock evaluation with explicit DST policy

**Status:** Accepted

**Decision.** Use `croniter` on naive local wall time, localize with `zoneinfo`, move forward out of spring-forward gaps, and use `fold=0` for ambiguous fall-back times so they execute once.

**Consequences.** Behavior is deterministic and duplicate-resistant. A repeated hour is not executed twice.

## ADR-029 - Dependencies gate activation before claiming

**Status:** Accepted

**Decision.** A dependent job is held in `PENDING` with `dependency_state=WAITING`; the scheduler only activates `NONE` or `SATISFIED` jobs. Terminal prerequisite jobs trigger condition evaluation in the same transaction.

**Consequences.** Jobs cannot be claimed before dependencies resolve. Unsatisfiable conditions fail the dependent job and dead-letter it instead of leaving it stuck.

## ADR-030 - Workflows orchestrate existing jobs

**Status:** Accepted

**Decision.** Workflow versions are immutable JSON definitions. Executions create step execution rows and only create ordinary Relay jobs when steps are eligible. A reconciler synchronizes step state from job outcomes.

**Consequences.** There is no second execution engine. Step uniqueness and one job per step prevent duplicate downstream creation. Pausing stops orchestration, not already-running worker tasks.

## ADR-031 - API keys are hashed and scoped through one guard

**Status:** Accepted

**Decision.** External API keys use an `rk_` prefix, SHA-256 hashed storage, a display prefix, scopes, optional expiry, revocation, and rotation. One dependency on every public router derives the required scope from method and resource prefix.

**Consequences.** Raw keys exist only at creation/rotation. Worker bearer tokens remain a separate namespace. Development mode can bypass authentication explicitly; invalid supplied keys are still rejected.

## ADR-032 - Webhooks use a transactional outbox

**Status:** Accepted

**Decision.** Event emission inserts delivery rows in the same transaction as the domain change. A maintenance dispatcher claims deliveries with conditional updates, sends signed HTTP outside the transaction, and records success or retry state.

**Consequences.** Webhook outages cannot block job execution. Stable event IDs support receiver deduplication. Destinations are SSRF-validated at registration and delivery, redirects are disabled, and secret rotation keeps the previous signature valid for 24 hours.

## ADR-033 - Rate limiting is Redis-backed and fails open

**Status:** Accepted

**Decision.** Apply a fixed one-minute window per API key (or IP in development) only to `/api/v1`. Return standard headers and `Retry-After` on `429`.

**Consequences.** Worker traffic is isolated from developer limits. Redis failure allows traffic rather than taking down the control plane; this trade-off is documented.

## ADR-034 - SDKs are local typed packages

**Status:** Accepted

**Decision.** Ship `relay-sdk` (Python) and `@relay/sdk` (TypeScript) with typed models, resource clients, pagination helpers, error hierarchies, and retry rules limited to safe requests. The Python async facade currently delegates network I/O to worker threads.

**Consequences.** Both packages build and test locally but are not published. No registry ownership or release credentials are claimed.

## ADR-035 - Metrics are bounded Prometheus instrumentation

**Status:** Accepted

**Decision.** Use `prometheus-client` with a dedicated registry. Labels are limited to queues, task types, route templates, statuses, and categories. Gauges are refreshed from PostgreSQL by maintenance; counters and histograms are updated at domain events.

**Consequences.** `/metrics` is scrapeable without a vendor dependency. Identifiers and search terms never enter labels. Histograms provide averages and percentiles through Prometheus rather than fabricated stored values.

## ADR-036 - Tracing is OpenTelemetry with a bounded PostgreSQL exporter

**Status:** Accepted

**Decision.** Use the OpenTelemetry API/SDK and W3C trace-context propagation. A custom span exporter serializes spans into a bounded queue; a background writer persists them to `trace_spans`. Dropping spans is preferred over blocking requests.

**Consequences.** Trace storage is queryable in the existing database. Worker reports join worker-created trace context through injected `traceparent` headers. Worker execution spans are not yet persisted by the worker process.

## ADR-037 - API rollups are buffered minute aggregates

**Status:** Accepted

**Decision.** The API middleware buffers minute-level request aggregates in memory; maintenance upserts them into `api_request_rollups`.

**Consequences.** Request handling avoids a database write per request. At most the current minute is lost on abrupt exit. Historical API latency and error rates come from these real aggregates.

## ADR-038 - Alerting is stateful and notification is an outbox

**Status:** Accepted

**Decision.** Alert rules are evaluated against bounded real metrics. Active instances transition through PENDING, FIRING, and RESOLVED with a partial unique active constraint. Notifications are persisted and dispatched asynchronously.

**Consequences.** Alert storms are limited by one active instance per rule and cooldown. Notification failure cannot block job processing.

## ADR-039 - Telemetry retention is explicit and bounded

**Status:** Accepted

**Decision.** Job logs, spans, API rollups, webhook deliveries, and alert history have independent retention periods and bounded batch cleanup. Prometheus owns high-frequency metric storage.

**Consequences.** PostgreSQL growth is controlled without deleting job or workflow history. Observability data loss under overload is a deliberate availability trade-off.
