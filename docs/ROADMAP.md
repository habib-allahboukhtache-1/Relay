# Relay roadmap

Relay is delivered in ten phases. Each phase has a single responsibility and must pass its own acceptance criteria before the next begins. Later functionality is not to be simulated in earlier phases.

## Phase 1 — Architecture & Foundation

**Status:** implemented.

**Outcome:** a runnable, testable foundation with honest service health and a durable design system.

- Python 3.12 backend package using FastAPI, SQLAlchemy 2, Pydantic, Alembic, PostgreSQL, and Redis.
- Validated configuration, structured logging, request IDs, and RFC 9457-style errors.
- Live and ready health endpoints backed by real dependency checks.
- PostgreSQL migration workflow with no speculative domain tables.
- Next.js application shell, semantic design tokens, dark and light themes, and minimal accessible primitives.
- Docker Compose development stack and GitHub Actions checks.
- Unit, real-infrastructure integration, and Playwright coverage.

**Excluded:** job submission, worker execution, scheduling, retries, queues, analytics, and SDKs.

## Phase 2 — Core Job Engine

**Status:** implemented.

**Outcome:** durable submission and an authoritative job lifecycle.

- Queue and job persistence models with constraints.
- Job state machine and transition service.
- Idempotent job submission and retrieval APIs.
- Priority-aware ready-job selection.
- Atomic PostgreSQL claims and execution attempts.
- Job and attempt event history.
- Queue configuration and administration APIs.

## Phase 3 — Distributed Worker System

**Status:** implemented.

**Outcome:** multiple workers safely claim, execute, and report work.

- Worker registration and capability negotiation.
- Internal worker protocol for claims, heartbeats, completion, and failure.
- Worker runtime and handler registry.
- Concurrency, capacity, and graceful draining.
- Worker lifecycle and health evaluation.
- SDK-neutral handler contract suitable for the Phase 6 SDKs.

## Phase 4 — Reliability & Fault Tolerance

**Status:** implemented.

**Outcome:** controlled recovery from ordinary failures and worker loss.

- Lease heartbeat and expiration handling.
- Retry classification, capped exponential backoff, and full jitter.
- Dead-letter queue storage, inspection, and replay.
- Execution timeouts and cancellation behavior.
- Idempotency and fencing guarantees under crash injection.
- Recovery-focused integration and failure tests.

## Phase 5 — Advanced Scheduling & Workflows

**Status:** implemented.

**Outcome:** time-based and dependency-driven execution.

- Delayed jobs with database-time eligibility.
- Recurring schedules with time zones and misfire policy.
- Duplicate-safe recurring materialization.
- Job dependencies and cycle validation.
- Workflow progress, upstream failure, and cancellation semantics.
- Scheduling accuracy and concurrency tests.

## Phase 6 — Developer SDKs & API

**Status:** implemented.

**Outcome:** stable, ergonomic developer access.

- Versioned public API contracts and generated documentation.
- Python SDK with synchronous and asynchronous clients.
- TypeScript SDK for supported server-side and browser-safe operations.
- Idempotent submission helpers and typed errors.
- Handler registration tooling compatible with worker processes.
- SDK contract, compatibility, and example tests.

## Phase 7 — Monitoring & Observability

**Status:** implemented.

**Outcome:** measurable, diagnosable execution.

- Prometheus metrics derived from real transitions and queue queries.
- OpenTelemetry traces across API, scheduling, claim, and execution.
- Structured execution logs with retention controls.
- Operator views for latency, throughput, errors, retries, leases, and dead letters.
- Alertable health and service-level signals.
- Log and metric privacy controls.

## Phase 8 — Dashboard & User Experience

**Status:** implemented.

**Outcome:** a complete management surface for real Relay data.

- Overview, Queues, Jobs, Workers, Workflows, Schedules, Analytics, Logs, and Settings.
- Efficient filtering, search, pagination, and detail inspection.
- Apache ECharts visualizations with honest empty and unavailable states.
- React Flow workflow views with accessible non-graph alternatives.
- Operational actions with confirmation and audit feedback.
- Responsive, keyboard-accessible workflows across all routes.

## Phase 9 — Performance & Scalability

**Status:** implemented with documented, measured limits.

**Outcome:** measured capacity improvements without changing guarantees.

- Representative load and stress profiles.
- Dispatch, scheduling, and query optimization driven by measurements.
- Rebuildable Redis dispatch acceleration where justified.
- Batch boundaries, adaptive polling, and backpressure tuning.
- Payload offload strategy if required.
- Performance budgets, regression tests, and scaling documentation.

## Phase 10 — Production Readiness

**Status:** implemented with documented residual risks.

**Outcome:** a secure and operable production release.

- Authentication, authorization, and secret management.
- TLS, hardened containers, and controlled infrastructure exposure.
- Database backup, restore, and migration runbooks.
- Deployment, upgrade, rollback, and incident procedures.
- Supply-chain, dependency, and container scanning.
- SLOs, operational alerts, and on-call documentation.
- Release candidate validation against the full acceptance matrix.

## Delivery principles

1. Real infrastructure replaces unavailable dependencies in tests; no mocked service substitutes for PostgreSQL or Redis.
2. Each phase expands a working system rather than creating unrelated scaffolding.
3. Data ownership, state transitions, and failure semantics are documented before implementation.
4. A phase is complete only when its acceptance criteria and automated checks pass.
5. Commit history records cohesive changes. A high commit count is not a substitute for meaningful review boundaries.
