# Relay

Relay is a distributed task processing platform for applications that need reliable background execution across multiple workers.

The project is being built in ten deliberate phases. **The repository currently targets Phase 2: Core Job Engine.** Distributed execution, retries, schedules, workflows, SDKs, and analytics are not implemented yet.

## Phase 2 scope

- Persistent queue management with activation controls and statistics.
- Durable job submission with JSON payload validation.
- A centralized `PENDING -> QUEUED -> RUNNING -> COMPLETED/FAILED` lifecycle with cancellation.
- Priority ordering with FIFO tie-breaking.
- Job retrieval, filtering, search, and pagination.
- Versioned FastAPI endpoints with problem-details errors.
- PostgreSQL models, constraints, indexes, and Alembic migrations.
- Service, API, persistence, and concurrency tests against real PostgreSQL.
- A real engine snapshot in the Overview UI.

The Overview displays only live service health and real engine counts. It does not contain sample jobs, fabricated metrics, or simulated worker activity.

## Architecture

Relay uses PostgreSQL as its source of truth and Redis for disposable acceleration such as wake-up hints and caching. Core scheduling, claiming, execution, state transitions, and recovery belong to Relay, not either infrastructure dependency.

The backend is organized as one modular Python package that will expose independent API, scheduler, worker, and supervisor processes in their respective phases. Workers will use outbound HTTP to communicate with the control plane.

Execution is **at least once**. Applications must make handlers idempotent; Relay will use idempotent submission, execution attempts, leases, and fenced result writes to protect its own state.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete design, [docs/ENGINE.md](docs/ENGINE.md) for lifecycle and concurrency, [docs/DATA_MODEL.md](docs/DATA_MODEL.md) for the schema, [docs/API.md](docs/API.md) for endpoints, and [docs/ROADMAP.md](docs/ROADMAP.md) for delivery boundaries.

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

Database-backed tests require `RELAY_TEST_DATABASE_URL` pointing at a disposable PostgreSQL database:

```sh
RELAY_TEST_DATABASE_URL=postgresql+asyncpg://relay:relay_secret@localhost:5433/relay uv run pytest
```

On PowerShell, set it with `$env:RELAY_TEST_DATABASE_URL='...'` first. The suite truncates `jobs` and `queues` between tests, so never point it at data you want to keep.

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
