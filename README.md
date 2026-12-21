# Relay

Relay is a distributed task processing platform for applications that need reliable background execution across multiple workers.

The project has completed its ten planned development phases. **The repository is currently at Phase 10: Production Readiness & Deployment.** It is prepared for deployment with the documented residual risks; no public release has been published.

## Phase 10 scope

- Production-readiness audit with severity-classified findings.
- Strict production configuration validation and a complete environment template.
- Security headers, trusted-host enforcement, request-size limits, and hardened authentication boundaries.
- Multi-stage non-root backend container with health checks.
- Production Compose stack with required secrets, internal data services, migration gating, and worker profile.
- `relay-admin` bootstrap CLI and pluggable worker task modules.
- CI for backend, frontend, both SDKs, and Compose configuration.
- Dependency audits across Python and npm ecosystems.
- Verified PostgreSQL logical backup/restore and Redis outage behavior.
- Deployment, operations, security, backup, and release documentation.

See [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/FREE_DEPLOYMENT.md](docs/FREE_DEPLOYMENT.md), [docs/OPERATIONS.md](docs/OPERATIONS.md), and [docs/SECURITY.md](docs/SECURITY.md).

The Overview displays only live service health and real engine counts. It does not contain sample jobs, fabricated metrics, or simulated worker activity.

## Architecture

Relay uses PostgreSQL as its source of truth and Redis for disposable acceleration such as wake-up hints and caching. Core scheduling, claiming, execution, state transitions, and recovery belong to Relay, not either infrastructure dependency.

The backend is organized as one modular Python package. The Phase 3 API runs as a FastAPI service and workers run as independent `relay-worker` processes using outbound HTTP to communicate with the control plane. Scheduler and supervisor processes arrive in later phases.

Execution is **at least once**. Applications must make handlers idempotent; Relay will use idempotent submission, execution attempts, leases, and fenced result writes to protect its own state.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete design, [docs/ENGINE.md](docs/ENGINE.md) for job lifecycle, [docs/WORKERS.md](docs/WORKERS.md) for worker operations, [docs/DISTRIBUTED_ARCHITECTURE.md](docs/DISTRIBUTED_ARCHITECTURE.md) for coordination guarantees, [docs/EXECUTION_MODEL.md](docs/EXECUTION_MODEL.md) for handler semantics, [docs/WORKER_PROTOCOL.md](docs/WORKER_PROTOCOL.md) for the internal protocol, [docs/DATA_MODEL.md](docs/DATA_MODEL.md) for the schema, [docs/API.md](docs/API.md) for endpoints, and [docs/ROADMAP.md](docs/ROADMAP.md) for delivery boundaries.

## Prerequisites

- Docker with Docker Compose
- Python 3.12 and [uv](https://docs.astral.sh/uv/) for local backend development
- A supported Node.js LTS release (see `.nvmrc`) and npm for local frontend development

Docker is the only prerequisite for running the complete Compose stack.

## Run with Docker

Copy the development environment file and start the stack:

```sh
cp .env.example .env
docker compose up --build
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

Services:

- Management UI: <http://localhost:3000>
- API documentation: <http://localhost:8000/docs>
- API liveness: <http://localhost:8000/health/live>
- API readiness: <http://localhost:8000/health/ready>

The migration service runs before the API. PostgreSQL and Redis are bound to loopback addresses for local development, not exposed broadly.

Set `FRONTEND_PORT` if port 3000 is already in use, for example `FRONTEND_PORT=3001 docker compose up --build`.

## Try the engine

With the stack running:

```sh
curl -X POST http://localhost:8000/api/v1/queues \
  -H "Content-Type: application/json" \
  -d '{"name":"email","default_priority":10}'
```

Use the returned queue ID to submit a job:

```sh
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Content-Type: application/json" \
  -d '{"name":"Send receipt","task_type":"email.send","queue_id":"<queue-id>","payload":{"to":"person@example.com"},"priority":40}'
```

Then inspect it:

```sh
curl http://localhost:8000/api/v1/jobs
curl http://localhost:8000/api/v1/queues/<queue-id>/stats
```

The full endpoint reference is in [docs/API.md](docs/API.md).

## Run workers

After creating at least one queue, start two independent worker processes:

```sh
cd backend
uv run relay-worker --name worker-a --url http://localhost:8000 --queues email --concurrency 2 --examples
```

```sh
cd backend
uv run relay-worker --name worker-b --url http://localhost:8000 --queues email --concurrency 2 --examples
```

`--examples` loads the development task handlers. A worker without registered handlers claims jobs and reports `handler_not_found`; it never imports code named by a payload.

Worker names must be unique. Registration returns a bearer token once; only its hash is stored. See [docs/WORKERS.md](docs/WORKERS.md) for statuses, timing settings, Docker commands, and limitations.

## Local development

Backend:

```sh
cd backend
uv sync --frozen --group dev
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run mypy src
```

Database-backed tests require `RELAY_TEST_DATABASE_URL` pointing at a disposable PostgreSQL database. Use a database dedicated to tests (never the dev one — the dev API's background loops will contend with the suite's `TRUNCATE` and cause deadlocks):

```sh
docker exec relay-postgres psql -U relay -d postgres -c "CREATE DATABASE relay_test OWNER relay;"
cd backend
RELAY_DATABASE_URL=postgresql+asyncpg://relay:relay_secret@localhost:5433/relay_test uv run alembic upgrade head
RELAY_TEST_DATABASE_URL=postgresql+asyncpg://relay:relay_secret@localhost:5433/relay_test uv run pytest
```

Multi-process worker tests additionally require `RELAY_DISTRIBUTED_TESTS=1`; they start a real uvicorn server and independent worker processes:

```sh
RELAY_DISTRIBUTED_TESTS=1 RELAY_TEST_DATABASE_URL=postgresql+asyncpg://relay:relay_secret@localhost:5433/relay_test uv run pytest
```

On PowerShell, set the variables with `$env:NAME='...'` first. The suite truncates jobs, queues, workers, subscriptions, and assignments between tests, so never point it at data you want to keep.

Frontend:

```sh
cd frontend
npm ci
npm run lint
npm run typecheck
npm run build
```

Integration and browser tests require Docker. The test suites use real PostgreSQL and Redis rather than SQLite or simulated infrastructure.

## Project layout

```text
backend/     FastAPI, SQLAlchemy, Alembic, and Python tests
frontend/    Next.js, design system, and Playwright tests
docs/        Architecture, decisions, roadmap, and design standards
.github/     Continuous integration
compose.yaml Local multi-service environment
```

## Engineering standards

- Keep each phase within its documented boundary.
- Use real infrastructure for integration and browser tests.
- Never hold a database transaction open while user code executes.
- Do not store authoritative execution state only in Redis.
- Use structured logs and protect sensitive job payloads.
- Record significant choices in [docs/ENGINEERING_DECISIONS.md](docs/ENGINEERING_DECISIONS.md).
- Follow [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) for every interface.

## License

No license has been selected yet. All rights remain with the repository owner until one is added.
