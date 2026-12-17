# Relay

Relay is a distributed task processing platform for applications that need reliable background execution across multiple workers.

The project is being built in ten deliberate phases. **The repository currently targets Phase 1: Architecture & Foundation.** Job submission, distributed execution, retries, schedules, workflows, and analytics are not implemented yet.

## Phase 1 scope

- FastAPI application foundation with structured errors and logging.
- Real PostgreSQL and Redis connectivity and readiness checks.
- SQLAlchemy 2 and Alembic migration infrastructure.
- Next.js application shell with dark and light themes.
- Relay design tokens and a small set of accessible UI primitives.
- Docker Compose development environment.
- Unit, integration, and browser tests with GitHub Actions.

The Overview displays only live service-health information. It does not contain sample jobs, fabricated metrics, or simulated worker activity.

## Architecture

Relay uses PostgreSQL as its source of truth and Redis for disposable acceleration such as wake-up hints and caching. Core scheduling, claiming, execution, state transitions, and recovery belong to Relay—not to either infrastructure dependency.

The backend is organized as one modular Python package that will expose independent API, scheduler, worker, and supervisor processes in their respective phases. Workers will use outbound HTTP to communicate with the control plane.

Execution is **at least once**. Applications must make handlers idempotent; Relay will use idempotent submission, execution attempts, leases, and fenced result writes to protect its own state.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete design and [docs/ROADMAP.md](docs/ROADMAP.md) for delivery boundaries.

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

The migration service runs before the API. PostgreSQL and Redis are available only on the internal Compose network by default.

## Local development

Backend:

```sh
cd backend
uv sync --frozen
uv run pytest
uv run ruff check .
uv run mypy src
```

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
