# Deployment

## Architecture

```text
TLS reverse proxy
   |-- / ------------> frontend (Next.js, port 3000)
   |-- /api, /docs ----> api (FastAPI, port 8000, maintenance loop)
                              |-- PostgreSQL (authoritative state)
                              |-- Redis (rate limit/acceleration)
                              |-- workers (relay-worker processes)
```

The scheduler, recovery, retry, workflow reconciliation, webhook dispatch, alert evaluation, and retention services run in the API process's maintenance loop. Running multiple API replicas is safe because maintenance uses row locks and `SKIP LOCKED`; it is not a leader-elected design.

## Prerequisites

- Docker Engine with Compose v2
- A TLS-terminating reverse proxy or load balancer
- A DNS name for the dashboard and API
- Persistent storage for PostgreSQL and Redis volumes
- Secrets supplied outside the repository

## 1. Configure

Create `.env.production` (never commit it) from `.env.example` and set at least:

```dotenv
POSTGRES_PASSWORD=<strong-random>
REDIS_PASSWORD=<strong-random>
RELAY_ALLOWED_HOSTS=["relay.example.com"]
RELAY_CORS_ORIGINS=["https://relay.example.com"]
RELAY_METRICS_TOKEN=<strong-random>
RELAY_DASHBOARD_API_KEY=<created in step 4>
API_PORT=8000
FRONTEND_PORT=3000
```

`RELAY_ENV=production` is set by `compose.production.yaml`. Startup fails if production requirements are unsafe.

## 2. Start stateful services and migrate

```sh
docker compose --env-file .env.production -f compose.production.yaml up -d postgres redis
docker compose --env-file .env.production -f compose.production.yaml up migrations
docker compose --env-file .env.production -f compose.production.yaml up -d api
```

The migration service must exit successfully before the API starts.

## 3. Verify the API

```sh
curl -fsS http://127.0.0.1:8000/health/live
curl -fsS http://127.0.0.1:8000/health/ready
curl -fsS -H "Authorization: Bearer $RELAY_METRICS_TOKEN" http://127.0.0.1:8000/metrics
```

## 4. Bootstrap an API key

```sh
docker compose --env-file .env.production -f compose.production.yaml run --rm api \
  relay-admin create-api-key --name bootstrap
```

Store the printed secret immediately. Put a dashboard-capable key in `RELAY_DASHBOARD_API_KEY`, then start the frontend:

```sh
docker compose --env-file .env.production -f compose.production.yaml up -d frontend
```

## 5. Workers

Workers are application-specific because they must register real task handlers. Build an image containing your task module, or mount it into the backend image, then run:

```sh
RELAY_WORKER_TASK_MODULES=myapp.relay_tasks \
RELAY_WORKER_QUEUES=email \
docker compose --env-file .env.production -f compose.production.yaml --profile worker up -d worker
```

Each module must expose `register_tasks(registry)`. The base image includes only `relay.worker.examples`, which is for development and must not be used as a production handler set.

## 6. Reverse proxy

Terminate TLS and forward to `127.0.0.1:3000` (dashboard) and `127.0.0.1:8000` (API). Do not expose PostgreSQL or Redis. HSTS is emitted by the API only when `RELAY_ENV=production`.

## Upgrade

1. Take and verify a database backup.
2. Build/pull the new application images.
3. Apply migrations: `docker compose ... up migrations`.
4. Restart API, frontend, and workers.
5. Verify `/health/ready`, metrics, and a smoke job.
6. Roll back the application image if needed; database downgrades are only safe when a tested Alembic downgrade path exists, otherwise restore the backup.

## Rollback notes

Migrations are forward-oriented. The Alembic downgrade path exists and was tested on an empty database, but a rollback after new production data may lose columns or statuses. Prefer restoring a verified backup when schema rollback is required.

## Validation status

The production Compose file passes `docker compose config`. The development stack built from the same Dockerfiles and ran successfully. A full production stack launch was not performed because it requires real domain, TLS, and secret inputs.