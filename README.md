<div align="center">

# Relay

### Enqueue the work. Relay runs it.

A distributed task processing platform for application teams — queues, jobs, workers,
schedules, workflows, retries, and webhooks behind one control plane, one console, and
official Python + TypeScript SDKs.

[![PyPI](https://img.shields.io/pypi/v/relay-queue?label=PyPI)](https://pypi.org/project/relay-queue/)
[![npm](https://img.shields.io/npm/v/relay-queue?label=npm)](https://www.npmjs.com/package/relay-queue)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![Node](https://img.shields.io/badge/node-20%2B-brightgreen)](https://nodejs.org/)

```sh
pip install relay-queue
npm install relay-queue
```

**Live demo:** [relay-habib-try.vercel.app](https://relay-habib-try.vercel.app/)

</div>

<p align="center">
  <img src="docs/assets/landing.png" alt="Relay landing page" width="100%">
</p>

---

## Why Relay

Background work is where reliable products quietly break: emails that never send, reports
that run twice, webhooks lost between deploys. Relay gives that work a home with **durable
queues, explicit execution attempts, and full observability** — so when something runs, you can
prove what ran, when, how many times it tried, and what it said on the way.

- **Multi-user by design.** Anyone can sign up. Every account gets an isolated workspace —
  your queues, jobs, workers, schedules, workflows, and API keys are never visible to anyone else.
- **Honest execution semantics.** Relay is **at-least-once**: handlers must be idempotent, and
  the platform protects you with idempotent submission, execution attempts, leases, and fenced
  result writes. No exactly-once marketing, no silent duplicates.
- **Real infrastructure, real tests.** PostgreSQL is the source of truth, Redis is disposable
  acceleration, and the test suites run against real services — never mocked shortcuts.

## Features

| Capability | What it does |
| --- | --- |
| **Queues & jobs** | Group work into named queues, submit jobs with priorities, payloads, and idempotency keys |
| **Workers** | Independent worker processes claim jobs over HTTP, with concurrency control, drain/resume, and heartbeat tracking |
| **Schedules** | Trigger jobs on a timetable with named, pausable schedules |
| **Workflows** | Compose multi-step workflows and inspect every step execution |
| **Retries & dead letters** | Failed jobs retry with complete attempt history; exhausted jobs land in dead letters for inspection and replay |
| **Webhooks** | React to job events from your own systems, with recorded deliveries |
| **Scoped API keys** | Authenticate applications with revocable, least-privilege keys |
| **Observability** | Live overview, queue health, analytics, execution logs, traces, and alerting — all from real API data |

<p align="center">
  <img src="docs/assets/dashboard.png" alt="Relay operations dashboard" width="100%">
</p>
<p align="center"><em>Operations overview — live metrics from the API, never sample data.</em></p>

## Quickstart

### 1. Get a workspace and an API key

Sign up on the [live demo](https://relay-habib-try.vercel.app/signup) (or self-host below), then follow the onboarding checklist:
create your first queue, then an API key. The key secret is shown **once** — store it in an
environment variable, never in source.

### 2. Install the SDK

```sh
pip install relay-queue     # Python 3.12+
npm install relay-queue     # TypeScript / Node 20+
```

### 3. Enqueue your first job

```python
from relay_queue import Relay

with Relay(api_key="rk_...", base_url="https://your-relay-instance") as relay:
    queue = relay.queues.create("email")
    job = relay.jobs.create(
        task_type="send_receipt",
        queue_id=queue.id,
        payload={"to": "user@example.com"},
        idempotency_key="order-123",   # safe to retry this submission
    )
    print(job.id, job.status)
```

```ts
import { Relay } from 'relay-queue'

const relay = new Relay({ apiKey: 'rk_...', baseUrl: 'https://your-relay-instance' })
const queue = await relay.queues.create('email')
const job = await relay.jobs.create({
  task_type: 'send_receipt',
  queue_id: queue.id,
  payload: { to: 'user@example.com' },
  idempotencyKey: 'order-123',
})
console.log(job.id, job.status)
```

### 4. Run workers and follow the work

Workers pull jobs from the queues you name and report progress back to Relay. From a backend
checkout, with the built-in example tasks:

```sh
cd backend
uv run relay-worker --name worker-a --url http://localhost:8000 --queues email --concurrency 2 --examples
```

Then open the console's **Jobs** page: watch the job move queued → running → completed, and
open it to see every attempt and log line. Full walkthroughs live in the web docs
(Quickstart, Python SDK, TypeScript SDK) and in [`docs/DEVELOPER_GUIDE.md`](docs/DEVELOPER_GUIDE.md).

<p align="center">
  <img src="docs/assets/docs.png" alt="Relay documentation" width="100%">
</p>
<p align="center"><em>Documentation — quickstart first, SDK references alongside.</em></p>

## Self-host with Docker

Docker is the only prerequisite for the full stack:

```sh
cp .env.example .env        # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

| Service | URL |
| --- | --- |
| Management UI | http://localhost:3000 (`FRONTEND_PORT=3001` if 3000 is busy) |
| API documentation (OpenAPI) | http://localhost:8000/docs |
| API liveness / readiness | http://localhost:8000/health/live · /health/ready |

The migration service runs before the API. PostgreSQL and Redis are bound to loopback for
local development. Production deployment is covered in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) and [`docs/FREE_DEPLOYMENT.md`](docs/FREE_DEPLOYMENT.md).

Prefer raw HTTP? Create a queue and submit a job directly:

```sh
curl -X POST http://localhost:8000/api/v1/queues \
  -H "Content-Type: application/json" \
  -d '{"name":"email","default_priority":10}'

curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: order-123" \
  -d '{"name":"Send receipt","task_type":"email.send","queue_id":"<queue-id>","payload":{"to":"person@example.com"}}'
```

## Architecture

```mermaid
flowchart LR
    subgraph clients [Your applications]
        py[relay-queue · PyPI]
        ts[relay-queue · npm]
        ui[Next.js console]
    end
    py --> api[FastAPI control plane]
    ts --> api
    ui --> api
    api --> db[(PostgreSQL<br/>source of truth)]
    api -. wake-up hints .-> redis[(Redis<br/>disposable)]
    api --> workers[relay-worker processes]
    workers --> tasks[Your task handlers]
    api --> hooks[Webhooks]
```

- **PostgreSQL** holds all authoritative state: queues, jobs, attempts, assignments, schedules,
  workflows, keys, and deliveries.
- **Redis** only accelerates — wake-up hints and caching. Lose it and Relay keeps working,
  just less instantly.
- **Workers** are independent processes that talk to the control plane over outbound HTTP.
  A worker never imports code named by a payload: unregistered handlers fail loudly with
  `handler_not_found` instead of executing arbitrary strings.
- **The console** (Next.js) reads everything from the same API your applications use —
  the overview shows live counts only, with no simulated activity anywhere.

Deeper dives: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ·
[`docs/ENGINE.md`](docs/ENGINE.md) · [`docs/DISTRIBUTED_ARCHITECTURE.md`](docs/DISTRIBUTED_ARCHITECTURE.md) ·
[`docs/EXECUTION_MODEL.md`](docs/EXECUTION_MODEL.md) · [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md)

## SDKs

| | Python | TypeScript |
| --- | --- | --- |
| Package | [`relay-queue` on PyPI](https://pypi.org/project/relay-queue/) | [`relay-queue` on npm](https://www.npmjs.com/package/relay-queue) |
| Import | `from relay_queue import Relay, AsyncRelay` | `import { Relay } from 'relay-queue'` |
| Requirements | Python 3.12+ | Node 20+ / modern browsers with `fetch` |
| Reference | [`docs/PYTHON_SDK.md`](docs/PYTHON_SDK.md) | [`docs/TYPESCRIPT_SDK.md`](docs/TYPESCRIPT_SDK.md) |

Both SDKs offer typed models, resource clients (`jobs`, `queues`, `workers`, `schedules`,
`workflows`, `webhooks`, `api_keys`, …), pagination iterators, and a dedicated error class per
failure mode. They retry only safe operations — reads and idempotency-keyed writes — and
target the `/api/v1` contract. Release status: [`docs/SDK_RELEASES.md`](docs/SDK_RELEASES.md).

## Development

Prerequisites: Docker + Docker Compose, Python 3.12 with
[`uv`](https://docs.astral.sh/uv/), and Node (see `.nvmrc`) with npm.

```sh
# Backend
cd backend
uv sync --frozen --group dev
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run mypy src

# Frontend
cd frontend
npm ci
npm run lint
npm run typecheck
npm run build

# SDKs
cd relay-python && uv run pytest
cd relay-js && npm install && npm run build && npm test
```

> **Database tests need their own database.** Point `RELAY_TEST_DATABASE_URL` at a disposable
> PostgreSQL database (e.g. create `relay_test` next to your dev database). Never run the suite
> against data you care about — it truncates between tests, and the dev API's background loops
> will contend with it. Multi-process worker tests additionally require
> `RELAY_DISTRIBUTED_TESTS=1`. On PowerShell, set variables with `$env:NAME='...'` first.

Browser tests (Playwright, real stack) run against the composed frontend/API:

```sh
docker compose up -d --build
cd frontend
$env:PLAYWRIGHT_BASE_URL='http://localhost:3001'   # if FRONTEND_PORT=3001
$env:RELAY_API_URL='http://localhost:8000'
npx playwright test
```

## Project layout

```text
backend/      FastAPI control plane, SQLAlchemy models, Alembic migrations, workers, tests
frontend/     Next.js console, landing page, web documentation, Playwright tests
relay-python/ relay-queue Python SDK (PyPI)
relay-js/     relay-queue TypeScript SDK (npm)
docs/         Architecture, deployment, operations, and design documentation
compose.yaml  Local multi-service environment
```

## Engineering principles

- **Postgres is truth; Redis is a hint.** Authoritative execution state never lives only in Redis.
- **No transaction stays open while user code runs.** Claiming, leasing, and fencing keep
  execution safe across worker crashes.
- **At-least-once, said out loud.** Handlers should be idempotent; submission is idempotent
  when you bring a key.
- **Real infrastructure in tests.** Integration and browser suites use real PostgreSQL and
  Redis — the guarantees we claim are the ones we measured.
- **Decisions are written down.** Significant choices live in
  [`docs/ENGINEERING_DECISIONS.md`](docs/ENGINEERING_DECISIONS.md); every interface follows
  [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md).

## Documentation

| Guide | Covers |
| --- | --- |
| [`docs/DEVELOPER_GUIDE.md`](docs/DEVELOPER_GUIDE.md) | End-to-end quickstart: queues, jobs, workers, SDKs |
| [`docs/API.md`](docs/API.md) · [`docs/PUBLIC_API.md`](docs/PUBLIC_API.md) | HTTP endpoints and request/response contracts |
| [`docs/AUTHENTICATION.md`](docs/AUTHENTICATION.md) | Sessions, API keys, and scopes |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) · [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Running Relay in production |
| [`docs/SECURITY.md`](docs/SECURITY.md) · [`docs/PRODUCTION_READINESS.md`](docs/PRODUCTION_READINESS.md) | Security posture and readiness audit |

## Status

`relay-queue` **0.1.0** is published on [PyPI](https://pypi.org/project/relay-queue/) and
[npm](https://www.npmjs.com/package/relay-queue), and both installs are verified from clean
environments. The hosted product — live at
[relay-habib-try.vercel.app](https://relay-habib-try.vercel.app/) — supports open signup with
per-user isolated workspaces, onboarding, a public landing page, and web documentation.

## License

No license has been selected yet. All rights remain with the repository owner until one is added.
