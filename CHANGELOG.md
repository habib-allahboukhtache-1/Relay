# Changelog

## 0.1.0 - unreleased

Initial Relay platform, developed across ten phases.

### Added

- FastAPI control plane with PostgreSQL, Redis, async SQLAlchemy, Alembic, structured errors, and readiness checks.
- Durable queue and job engine with priorities, filtering, cancellation, attempts, leases, retries, timeouts, dead letters, and idempotent submission.
- Distributed worker runtime with one-time bearer tokens, heartbeats, queue subscriptions, fenced assignments, graceful drain, and CLI.
- Interval/cron scheduling with timezone and DST handling, misfire policies, schedule history, and delayed-job activation.
- Job dependencies and versioned workflow orchestration with conditions, output passing, failure strategies, pause/resume/cancel, and reconciliation.
- Prometheus metrics, structured logs, OpenTelemetry tracing, persistent job logs, alert rules, analytics, retention, and observability APIs.
- Complete Next.js operational dashboard with queues, jobs, workers, workflows, schedules, analytics, logs, settings, and React Flow visualization.
- Scoped API keys, webhooks with HMAC signing and retries, rate limiting, OpenAPI documentation, and Python/TypeScript SDKs.
- Reproducible performance benchmarks and documented scalability findings.
- Production configuration validation, hardened container images, production Compose stack, CI for all components, backup/restore validation, and operations documentation.

### Known limitations

- Webhook signing secrets are stored reversibly in PostgreSQL.
- Python async SDK uses a thread-offloaded facade.
- No multi-tenant isolation, billing, or Kubernetes deployment.
- No license has been selected.
- No packages or public services have been published.