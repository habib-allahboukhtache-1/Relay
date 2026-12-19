# Fully free Relay deployment guide

This guide prepares a zero-cost demonstration deployment with **no paid services and no paid add-ons**. It never selects a paid plan.

> **Card-policy honesty:** Neon publicly documents that its Free plan requires no credit card. Upstash publicly documents a free tier and a no-card instant database. Render publicly documents a $0 Hobby workspace and $0 Free web-service compute, but provider signup/verification requirements are controlled by Render and can change. This repository cannot guarantee what a provider's signup page asks for. If any provider asks for a card, **stop** and do not enter it. Render is the only component whose card-free signup could not be proven from public documentation.

## 1. Exact architecture

```text
Browser
  |
  v
Render Free Web Service: relay-frontend
  Next.js standalone server, Docker, 512 MB
  server-side API key, never sent to the browser
  |
  | HTTPS
  v
Render Free Web Service: relay-api
  One Docker container, 512 MB, supervisord runs:
    - uvicorn FastAPI API (PORT from Render)
    - relay-worker (2 concurrent jobs)
    - resource monitor (RSS sample every 60 s)
  The API process also runs the maintenance loop:
    scheduler, retry activation, recovery, workflow reconciliation,
    webhook delivery, alert evaluation, retention, metrics gauges
  |
  +--> Neon Free PostgreSQL (authoritative state)
  +--> Upstash Free Redis (rate limiting / acceleration)
```

- **Frontend:** Render Free Web Service, not Cloudflare Pages. Static export is incompatible with this application (see section 5).
- **Backend:** Render Free Web Service running a Docker image.
- **PostgreSQL:** Neon Free.
- **Redis:** Upstash Free.
- **CI:** GitHub Actions.
- **No separate worker service:** Render does not offer free background workers. A supervisor runs the worker inside the API container for demonstration only.

## 2. Accounts and software you need

Create these accounts:

| Account | Link | Cost |
| --- | --- | --- |
| GitHub | https://github.com/signup | Free |
| Render | https://dashboard.render.com/register | Hobby workspace, Free services |
| Neon | https://neon.com/signup | Free plan, no card documented |
| Upstash | https://console.upstash.com/login | Free plan |

Optional Cloudflare account only if you later attempt the Workers/vinext path: https://dash.cloudflare.com/sign-up

Install locally:

| Software | Link | Needed for |
| --- | --- | --- |
| Git | https://git-scm.com/downloads | Push the repository |
| Python 3.12+ | https://www.python.org/downloads/ | Generate secrets, run smoke tests |
| Docker Desktop | https://www.docker.com/products/docker-desktop/ | Optional local image testing |
| Node.js 24 | https://nodejs.org/ | Optional local frontend development |

## 3. Understand the free-tier limits first

- **Render Free Web Service:** 512 MB RAM, shared CPU, spins down after 15 minutes without inbound HTTP, cold start around one minute, 750 free instance hours per workspace per month, ephemeral filesystem, no shell access, no pre-deploy commands, no free background workers. Two services can exhaust 750 hours if kept continuously awake.
- **Render Hobby workspace:** $0. Do not select a paid workspace or compute plan.
- **Neon Free:** 1 GB storage per project, 100 CU-hours per project per month, scale-to-zero after 5 minutes, 6-hour restore history, 5 GB egress. No credit card is documented for the Free plan.
- **Upstash Free:** 250 MB data, 500K commands per month (per Upstash FAQ), 10 GB bandwidth, one database. Free plan does not include encryption at rest or an SLA.
- **This deployment:** the API and worker share 512 MB. A real workload can exhaust it. The monitor logs RSS but cannot increase memory.
- **Spin-down:** when the API sleeps, workers and scheduler maintenance stop. Jobs stay in PostgreSQL and resume when the service wakes. Scheduled occurrences may be processed as misfires.

## 4. Why the frontend is not on Cloudflare Pages

The frontend cannot be statically exported without breaking it:

- 17 route files use `force-dynamic` because they fetch live data at request time.
- Mutations use Next.js **Server Actions** (`app/actions.ts`).
- Detail routes use runtime IDs (`/jobs/[jobId]`, `/queues/[queueId]`, `/workers/[workerId]`, `/schedules/[scheduleId]`, `/workflows/[workflowId]`, `/observability/traces/[traceId]`) with no `generateStaticParams`.
- The dashboard deliberately keeps the Relay API key server-side. A static SPA would either expose the key in the browser or need a separate auth proxy.

Cloudflare Pages supports static Next.js exports, but this app is not static. The least disruptive free option is to run the existing Next.js standalone server as a second Render Free Web Service. It preserves every feature.

A Cloudflare Workers alternative exists through Cloudflare's beta `vinext` adapter (Cloudflare recommends it for Next.js on Workers). It is not configured here because it is a framework migration, not a deployment setting, and has not been compatibility-tested for this Next.js 16 application. If you insist on Cloudflare, run `npx vinext check` in `frontend/` and review the compatibility report before changing anything. Do not commit a Cloudflare Pages config that implies unsupported static export.

## 5. Repository files that implement this deployment

| File | Purpose |
| --- | --- |
| `render.yaml` | Render Blueprint: two free web services |
| `backend/Dockerfile.render` | All-in-one API + worker + monitor image |
| `backend/deploy/render/supervisord.conf` | Process supervisor |
| `backend/deploy/render/entrypoint.sh` | Migrations then supervisor |
| `backend/deploy/render/start-api.sh` | Binds uvicorn to Render's `$PORT` |
| `backend/deploy/render/start-worker.sh` | Starts the worker against `127.0.0.1:$PORT` |
| `backend/deploy/render/monitor.py` | Logs container process RSS |
| `frontend/Dockerfile` | Existing multi-stage non-root Next.js standalone image |
| `scripts/healthcheck.sh` | Live/ready/frontend HTTP checks |
| `scripts/smoke_test.py` | Queue/job/cancel/overview smoke test |
| `.github/workflows/deploy-smoke.yml` | Manual deployed-URL smoke test |

## 6. Generate your secrets locally

Open PowerShell in the repository and run:

```powershell
python -c "import secrets; print('rk_' + secrets.token_urlsafe(32))"
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Save them in a password manager:

- First value: `RELAY_BOOTSTRAP_API_KEY`. It must begin with `rk_`.
- Second value: `RELAY_METRICS_TOKEN`.

Never commit them. The API creates the bootstrap key on first startup from the environment value and stores only its SHA-256 hash. Set the same `rk_...` value as `RELAY_API_KEY` on the frontend service.

## 7. Neon PostgreSQL setup

1. Open https://neon.com/signup.
2. Create an account with GitHub, Google, or email. Do not enter payment information; the Free plan is documented as card-free.
3. Open the console: https://console.neon.tech.
4. Click **New Project**.
5. Name it `relay`.
6. Choose PostgreSQL 16 or 17.
7. Choose the region closest to Render Oregon, preferably AWS US West 2 (`us-west-2`).
8. Create the project.
9. On the project dashboard open **Connect** / **Connection string**.
10. Choose the **direct** connection (not the pooled/PgBouncer string) to avoid transaction-pooling surprises with asyncpg.
11. Copy the URI. It looks like:

```text
postgresql://USER:PASSWORD@ep-xxxx.us-west-2.aws.neon.tech/neondb?sslmode=require
```

12. Convert it to Relay's SQLAlchemy async URL by changing only the scheme:

```text
postgresql+asyncpg://USER:PASSWORD@ep-xxxx.us-west-2.aws.neon.tech/neondb?sslmode=require
```

Use that exact value as `RELAY_DATABASE_URL`. asyncpg parses `sslmode` directly.

13. Keep the Neon database on the Free plan. Never click an upgrade.

Migrations run automatically in the Render container entrypoint (`alembic upgrade head`).

## 8. Upstash Redis setup

1. Open https://console.upstash.com/login.
2. Create an account. Do not add billing information.
3. Open https://console.upstash.com/redis.
4. Click **Create Database**.
5. Name it `relay`.
6. Choose the Free plan and the region closest to Render (US-West).
7. Enable TLS (default).
8. Create it.
9. Open the database **Details** / **Connect** section.
10. Copy the Redis URL. It looks like:

```text
rediss://default:PASSWORD@endpoint.upstash.io:6379
```

11. Use it as `RELAY_REDIS_URL`. The `rediss://` scheme enables TLS.

Relay uses Redis for rate limiting and disposable acceleration. PostgreSQL remains authoritative for jobs, so Upstash data loss does not destroy durable work.

## 9. Render setup

### Option A: Blueprint (recommended)

1. Push your changes to GitHub first.
2. Open https://dashboard.render.com/register and create an account.
3. If asked to choose a workspace plan, choose **Hobby ($0)**. Do not enter a card; if Render requires one, stop.
4. In the dashboard click **New +**.
5. Click **Blueprint**.
6. Connect your GitHub account and grant access to the Relay repository.
7. Select the repository and the `main` branch.
8. Render reads `render.yaml` and shows `relay-api` and `relay-frontend`.
9. Enter the prompted environment variables:
   - `RELAY_DATABASE_URL`: Neon async URL from section 7.
   - `RELAY_REDIS_URL`: Upstash `rediss://` URL.
   - `RELAY_BOOTSTRAP_API_KEY`: your `rk_...` secret.
   - `RELAY_API_URL` on the frontend: leave for now if not known; set it after the API is deployed.
   - `RELAY_API_KEY` on the frontend: the same `rk_...` secret.
10. Click **Apply** / **Create Services**.
11. Confirm both services show the **Free** instance type.
12. Do not add a disk, paid instance, custom domain, or paid add-on.

### Option B: Manual dashboard services

If Blueprint setup is unavailable:

1. Dashboard → **New +** → **Web Service**.
2. Connect the repository.
3. Name: `relay-api`.
4. Region: Oregon (or closest).
5. Runtime: **Docker**.
6. Root directory: `backend`.
7. Dockerfile path: `Dockerfile.render`.
8. Instance type: **Free**.
9. Health check path: `/health/live`.
10. Add every environment variable from section 10.
11. Create the service.
12. Repeat for `relay-frontend`: root `frontend`, Dockerfile `Dockerfile`, health check `/`, Free instance, frontend variables.

### Important Render limitations

- Only free **web services** are available. The API container supervises the worker; there is no free separate worker.
- Free services have no shell, so the bootstrap API key is created from `RELAY_BOOTSTRAP_API_KEY` at startup.
- Free services have no pre-deploy command, so migrations run inside the container entrypoint before the API starts.
- The service may restart at any time. Durable state is in Neon.

## 10. Exact environment variables

### Render: relay-api

| Variable | Value |
| --- | --- |
| `RELAY_ENV` | `production` |
| `RELAY_DATABASE_URL` | `postgresql+asyncpg://...?sslmode=require` (Neon) |
| `RELAY_REDIS_URL` | `rediss://default:...@...upstash.io:6379` |
| `RELAY_REQUIRE_API_AUTH` | `true` |
| `RELAY_ALLOWED_HOSTS` | `["*.onrender.com", "localhost", "127.0.0.1"]` |
| `RELAY_CORS_ORIGINS` | `["https://relay-frontend.onrender.com"]` (adjust to actual frontend URL) |
| `RELAY_METRICS_TOKEN` | generated secret |
| `RELAY_BOOTSTRAP_API_KEY` | your `rk_...` secret |
| `RELAY_WORKER_TASK_MODULES` | `relay.worker.examples` for the demo, or your task module |
| `RELAY_WORKER_QUEUES` | `email` |
| `RELAY_WORKER_CONCURRENCY` | `2` |
| `RELAY_WORKER_POLL_INTERVAL` | `1` |
| `RELAY_API_RATE_LIMIT_PER_MINUTE` | `120` |
| `RELAY_DB_POOL_SIZE` | `3` |
| `RELAY_DB_MAX_OVERFLOW` | `5` |
| `RELAY_LOG_FORMAT` | `json` |
| `RELAY_WEBHOOK_ALLOW_PRIVATE_NETWORKS` | `false` |

Render supplies `PORT`; do not set it.

### Render: relay-frontend

| Variable | Value |
| --- | --- |
| `RELAY_API_URL` | `https://<your-api-service>.onrender.com` |
| `RELAY_API_KEY` | the same `rk_...` secret |
| `RELAY_API_TIMEOUT_MS` | `90000` |

### Neon provides

- Host, database, user, password, and `sslmode=require`.

### Upstash provides

- `rediss://` URL with username/password and TLS endpoint.

Keep `RELAY_REQUIRE_API_AUTH=true`. The production settings validator rejects unsafe production values, including dev credentials, missing metrics token, wildcard hosts, localhost CORS, and private webhook delivery.

## 11. First deployment sequence

1. Deploy the API service first.
2. Open the API logs in Render. Look for successful migrations and `Relay all-in-one container starting`.
3. Wait for the service to become live (cold start can take a minute).
4. Open in a browser or PowerShell:

```powershell
$api = "https://<your-api>.onrender.com"
curl.exe -fsS "$api/health/live"
curl.exe -fsS "$api/health/ready"
```

5. Create the demo queue. The API key was bootstrapped from your secret:

```powershell
$key = "rk_..."
Invoke-RestMethod -Method Post -Uri "$api/api/v1/queues" `
  -Headers @{ "X-API-Key" = $key } `
  -ContentType "application/json" `
  -Body '{"name":"email","default_priority":10}'
```

6. Render's supervised worker retries registration and should become online. Check:

```powershell
Invoke-RestMethod -Uri "$api/api/v1/workers" -Headers @{ "X-API-Key" = $key }
```

7. Set the frontend `RELAY_API_URL` to the API URL and redeploy the frontend.
8. Open the frontend `onrender.com` URL.

## 12. Metrics and health checks

- Liveness: `GET /health/live` → 200 while the process is alive.
- Readiness: `GET /health/ready` → 200 when Neon and Upstash respond, 503 otherwise.
- Component health: `GET /api/v1/observability/health` with an API key.
- Prometheus: `GET /metrics` with `Authorization: Bearer <RELAY_METRICS_TOKEN>`.

Run the local checks:

```powershell
$env:RELAY_API_URL = "https://<your-api>.onrender.com"
$env:RELAY_API_KEY = "rk_..."
$env:RELAY_FRONTEND_URL = "https://<your-frontend>.onrender.com"
python scripts\smoke_test.py
```

Or health only:

```sh
RELAY_API_URL=https://... RELAY_FRONTEND_URL=https://... ./scripts/healthcheck.sh
```

GitHub Actions smoke test:

1. Repository → **Settings** → **Secrets and variables** → **Actions**.
2. Add repository secret `RELAY_API_KEY`.
3. Open **Actions** → **Deployment smoke test** → **Run workflow**.
4. Enter the API and frontend URLs.

## 13. GitHub Actions

`.github/workflows/ci.yml` validates backend, frontend, both SDKs and Compose configuration on push/PR.

`.github/workflows/deploy-smoke.yml` is manual and does not deploy anything. Render deploys from GitHub commits according to each service's auto-deploy setting.

No GitHub Actions workflow in this repository publishes packages, pushes container images, or deploys to a paid service.

## 14. Demo worker task module

The Render template sets `RELAY_WORKER_TASK_MODULES=relay.worker.examples` so the demonstration can execute `examples.echo`, `examples.structured`, `examples.always_fails`, `examples.flaky_once`, `examples.recoverable`, and `examples.sleep`.

This is a demonstration handler set, not production application code. Replace it with your own module exposing:

```python
def register_tasks(registry):
    registry.register("my.task")(my_handler)
```

The module must be importable inside the container.

## 15. Updating and redeploying

1. Take a Neon logical backup if you have meaningful data (see `docs/BACKUP_AND_RESTORE.md`).
2. Push to GitHub.
3. Render rebuilds according to the service's auto-deploy setting.
4. The container runs `alembic upgrade head` before starting.
5. Verify `/health/ready` and run the smoke test.

If a migration fails, the container does not start. Restore the backup before retrying a schema rollback.

## 16. Free-tier limitations and operational risks

- Render services spin down after 15 minutes without inbound traffic; first request is slow, and workers/schedulers stop while asleep.
- 512 MB shared between API and worker is the biggest demo risk. Watch the `render_resource_sample` log lines and Render metrics.
- Render Free may restart or suspend services.
- Two services plus Neon plus Upstash fit within the advertised free plans, but provider limits can change.
- Neon scales to zero after 5 minutes; the first query is slower.
- Upstash's 500K monthly command limit is consumed by API rate limiting, heartbeats, and dashboard traffic.
- Upstash Free has no encryption at rest, SLA, or high availability.
- No custom domain is required; provider subdomains are used.
- No horizontal scaling is available on Render Free.
- The worker runs examples only until you supply a real task module.
- No warranty is made for production uptime.

## 17. If a provider asks for a card

Do not enter card details. Stop and report it. This deployment plan selects only $0 resources, but no repository can override a provider's signup policy. Neon's free plan explicitly requires no card. Upstash documents a free no-card tier. Render's free compute is documented, but its signup verification policy could not be proven from public docs.

## 18. Final checklist

- [ ] GitHub repository connected
- [ ] Neon project created on Free plan, direct connection string copied
- [ ] Upstash database created on Free plan, `rediss://` URL copied
- [ ] `rk_...` bootstrap key generated and stored safely
- [ ] Metrics token generated or Render-generated
- [ ] Render API service created on **Free**
- [ ] Render frontend service created on **Free**
- [ ] All environment variables set
- [ ] API deploy logs show successful migrations
- [ ] `/health/live` returns 200
- [ ] `/health/ready` returns 200
- [ ] `email` queue created
- [ ] Worker appears in `/api/v1/workers`
- [ ] Frontend loads and shows the dashboard
- [ ] `python scripts/smoke_test.py` passes
- [ ] No paid plan, add-on, card, or custom domain used
- [ ] Render/Neon/Upstash dashboards confirm Free plans
