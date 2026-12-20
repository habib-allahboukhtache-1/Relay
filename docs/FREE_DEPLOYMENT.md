# Fully free Relay deployment guide

This guide prepares a zero-cost demonstration deployment with **no paid services and no paid add-ons**. It never selects a paid plan.

> **Card-policy honesty:** Neon publicly documents that its Free plan requires no credit card. Upstash publicly documents a free tier and a no-card instant database. Vercel and Render publicly document free Hobby/Free plans, but provider signup verification requirements are controlled by the providers and can change. This repository cannot guarantee what a signup page asks for. If any provider asks for a card, **stop** and do not enter it.

## 1. Exact architecture

```text
Browser
  |
  v
Vercel Hobby: relay-frontend (Next.js)
  server-side API key, never shipped to the browser
  |
  | HTTPS
  v
Render Free Web Service: relay-api
  One Docker container, 512 MB, supervisord runs:
    - uvicorn FastAPI API on Render's $PORT
    - relay-worker (2 concurrent jobs)
    - resource monitor (RSS every 60 s)
  The API process also runs the maintenance loop:
    scheduler, retry activation, recovery, workflow reconciliation,
    webhook delivery, alert evaluation, retention, metrics gauges
  |
  +--> Neon Free PostgreSQL (authoritative state)
  +--> Upstash Free Redis (rate limiting / acceleration)
```

- **Frontend:** Vercel Hobby, free `*.vercel.app` subdomain.
- **Backend:** Render Free Web Service running the all-in-one Docker image.
- **PostgreSQL:** Neon Free.
- **Redis:** Upstash Free.
- **CI:** GitHub Actions.
- **No separate worker service:** Render has no free background workers. The worker is supervised inside the API container for this demonstration.

## 2. Accounts and software

| Account | Link | Plan |
| --- | --- | --- |
| GitHub | https://github.com/signup | Free |
| Vercel | https://vercel.com/signup | Hobby |
| Render | https://dashboard.render.com/register | Hobby workspace, Free web service |
| Neon | https://neon.com/signup | Free |
| Upstash | https://console.upstash.com/login | Free |

| Software | Link | Needed for |
| --- | --- | --- |
| Git | https://git-scm.com/downloads | Push code |
| Python 3.12+ | https://www.python.org/downloads/ | Generate secrets, run smoke test |
| Docker Desktop | https://www.docker.com/products/docker-desktop/ | Optional local container testing |
| Node.js 24 | https://nodejs.org/ | Optional frontend development |

No Cloudflare account is needed for this plan.

## 3. Free-tier limits you must accept

- **Vercel Hobby:** free for personal/non-commercial projects, with usage and serverless function-duration limits. Cold-start waits may hit the function timeout.
- **Render Free Web Service:** 512 MB RAM, shared CPU, spins down after 15 minutes without inbound HTTP, ~1 minute cold start, 750 instance hours per workspace per month, ephemeral filesystem, no shell, no pre-deploy command, no free background workers.
- **Neon Free:** 1 GB storage/project, 100 CU-hours/project/month, scale-to-zero after 5 minutes, 6-hour restore history, 5 GB egress.
- **Upstash Free:** 250 MB, 500K commands/month, 10 GB bandwidth, one database, no encryption at rest or SLA.
- API and worker share 512 MB. This is a demonstration arrangement, not a production capacity plan.

## 4. Why Vercel, and why not Cloudflare Pages

The frontend cannot be statically exported without breaking it:

- 17 route files use `force-dynamic` for live data.
- Mutations use Next.js Server Actions.
- Detail routes use runtime IDs without `generateStaticParams`.
- The Relay API key is deliberately server-side; a static SPA would expose it in the browser or require an auth proxy.

Cloudflare Pages supports static Next.js exports, not this app. Cloudflare's current Next.js path is Cloudflare Workers with the beta `vinext` adapter, which is a framework migration and has not been compatibility-tested here.

Vercel natively supports the app's server rendering, server actions, and dynamic routes, so it is the least disruptive free frontend host. The trade-off is that a Vercel serverless function may time out while the Render API cold-starts; `RELAY_API_TIMEOUT_MS=90000` is prepared, but Vercel's current Hobby duration cap still applies. If the first request times out, reload after the Render service wakes.

No Cloudflare configuration is committed because the app does not support that path as-is.

## 5. Repository files for this deployment

| File | Purpose |
| --- | --- |
| `render.yaml` | Render Blueprint with one Free API web service |
| `backend/Dockerfile.render` | API + worker + monitor image |
| `backend/deploy/render/*` | Supervisor, entrypoint, start scripts, monitor |
| `frontend/.vercelignore` | Excludes local/build artifacts from Vercel uploads |
| `frontend/next.config.ts` | Standalone for self-hosting, Vercel default output, security headers |
| `scripts/healthcheck.sh` | Live/ready/frontend HTTP checks |
| `scripts/smoke_test.py` | Queue/job/cancel/overview smoke test |
| `.github/workflows/deploy-smoke.yml` | Manual deployed-URL smoke test |

## 6. Generate secrets locally

In PowerShell:

```powershell
python -c "import secrets; print('rk_' + secrets.token_urlsafe(32))"
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Save them:

- First: `RELAY_BOOTSTRAP_API_KEY` (must start with `rk_`).
- Second: `RELAY_METRICS_TOKEN`.

Never commit them. The API stores only the bootstrap key hash. The same `rk_...` value is the frontend's `RELAY_API_KEY`.

## 7. Neon PostgreSQL

1. Open https://console.neon.tech.
2. Click **New Project**.
3. Name it `relay`.
4. Choose PostgreSQL 16 or 17 and the AWS US West 2 region.
5. Create it.
6. Open **Connect** / **Connection string**.
7. Choose the **direct** connection, not pooled/PgBouncer.
8. Copy the URI:

```text
postgresql://USER:PASSWORD@ep-xxxx.us-west-2.aws.neon.tech/neondb?sslmode=require
```

9. Change only the scheme:

```text
postgresql+asyncpg://USER:PASSWORD@ep-xxxx.us-west-2.aws.neon.tech/neondb?sslmode=require
```

That is `RELAY_DATABASE_URL`. Relay normalizes Neon's `sslmode=` to asyncpg's `ssl=` and removes `channel_binding=require`, so you may paste the Neon URL after changing only the scheme. Ensure the host does not contain `-pooler` (that is the pooled endpoint; use the direct one). Keep the Free plan; never upgrade.

## 8. Upstash Redis

1. Open https://console.upstash.com/redis.
2. Click **Create Database**.
3. Name `relay`, choose **Free**, choose US-West, keep TLS.
4. Create it.
5. Open **Details** / **Connect**.
6. Copy the `rediss://` URL:

```text
rediss://default:PASSWORD@endpoint.upstash.io:6379
```

That is `RELAY_REDIS_URL`. PostgreSQL remains authoritative for durable job state.

## 9. Vercel frontend

Deploy this after the Render API exists so you can set its URL.

1. Push the repository to GitHub.
2. Open https://vercel.com/signup and create an account.
3. Keep the **Hobby** plan. Do not add a card or upgrade.
4. Open https://vercel.com/new.
5. Import the Relay GitHub repository.
6. Project name: `relay-frontend` (the exact name determines your `*.vercel.app` URL).
7. Framework preset: **Next.js** (auto-detected).
8. Root directory: `frontend`.
9. Do not set a custom build or output directory; Vercel detects them.
10. Open **Environment Variables** and add for Production:
    - `RELAY_API_URL` = `https://<your-api>.onrender.com`
    - `RELAY_API_KEY` = your `rk_...` secret
    - `RELAY_API_TIMEOUT_MS` = `90000`
11. Click **Deploy**.
12. Open the generated `https://<project>.vercel.app` URL.

The API key is server-side because it is not prefixed with `NEXT_PUBLIC_`; it is not included in the browser bundle.

## 10. Render backend

### Blueprint (recommended)

1. Open https://dashboard.render.com.
2. Choose the **Hobby ($0)** workspace if prompted.
3. Click **New +** → **Blueprint**.
4. Connect GitHub and select the Relay repository.
5. Render reads `render.yaml` and shows `relay-api`.
6. Enter the prompted values:
   - `RELAY_DATABASE_URL`: Neon async URL.
   - `RELAY_REDIS_URL`: Upstash `rediss://` URL.
   - `RELAY_BOOTSTRAP_API_KEY`: your `rk_...` secret.
7. Click **Apply** / **Create Service**.
8. Confirm the service shows **Free**.

If prompted for `RELAY_CORS_ORIGINS`, use your actual Vercel URL, for example `["https://relay-frontend.vercel.app"]`.

### Manual fallback

1. **New +** → **Web Service**.
2. Connect the repository.
3. Name `relay-api`, region Oregon.
4. Runtime **Docker**, root directory `backend`, Dockerfile `Dockerfile.render`.
5. Instance type **Free**.
6. Health check path `/health/live`.
7. Add the API environment variables below.
8. Create the service.

Do not add a disk, paid instance, add-on, or custom domain.

## 11. Exact environment variables

### Render: relay-api

```dotenv
RELAY_ENV=production
RELAY_DATABASE_URL=postgresql+asyncpg://...?ssl=require
RELAY_REDIS_URL=rediss://default:...@...upstash.io:6379
RELAY_REQUIRE_API_AUTH=true
RELAY_ALLOWED_HOSTS=["*.onrender.com", "localhost", "127.0.0.1"]
RELAY_CORS_ORIGINS=["https://<your-frontend>.vercel.app"]
RELAY_METRICS_TOKEN=<generated>
RELAY_BOOTSTRAP_API_KEY=rk_...
RELAY_SIGNUP_CODE=choose-a-strong-invite-code
RELAY_WORKER_TASK_MODULES=relay.worker.examples
RELAY_WORKER_QUEUES=email
RELAY_WORKER_CONCURRENCY=2
RELAY_WORKER_POLL_INTERVAL=1
RELAY_API_RATE_LIMIT_PER_MINUTE=120
RELAY_DB_POOL_SIZE=3
RELAY_DB_MAX_OVERFLOW=5
RELAY_LOG_FORMAT=json
RELAY_WEBHOOK_ALLOW_PRIVATE_NETWORKS=false
```

Render supplies `PORT`; do not set it. `relay.worker.examples` is a demonstration handler set; replace it with your module exposing `register_tasks(registry)`.

### Vercel: relay-frontend

```dotenv
RELAY_API_URL=https://<your-api>.onrender.com
RELAY_API_KEY=rk_...
RELAY_API_TIMEOUT_MS=90000
```

## 12. First deployment sequence

1. Deploy the Render API first.
2. Watch its logs for migrations and `Relay all-in-one container starting`.
3. Wait for the service to become live.
4. Verify:

```powershell
$api = "https://<your-api>.onrender.com"
curl.exe -fsS "$api/health/live"
curl.exe -fsS "$api/health/ready"
```

5. Create the demo queue with the bootstrap key:

```powershell
$key = "rk_..."
Invoke-RestMethod -Method Post -Uri "$api/api/v1/queues" `
  -Headers @{ "X-API-Key" = $key } `
  -ContentType "application/json" `
  -Body '{"name":"email","default_priority":10}'
```

The supervised worker retries registration until the queue exists. Check:

```powershell
Invoke-RestMethod -Uri "$api/api/v1/workers" -Headers @{ "X-API-Key" = $key }
```

6. Deploy or redeploy Vercel with the API URL.
7. Open the Vercel dashboard URL.
8. Open `/signup` and create the first account. The first account needs no invite code. After that, additional accounts need `RELAY_SIGNUP_CODE` (set on Render) entered in the signup form.

## 13. Health and smoke tests

```powershell
$env:RELAY_API_URL = "https://<your-api>.onrender.com"
$env:RELAY_API_KEY = "rk_..."
$env:RELAY_FRONTEND_URL = "https://<your-frontend>.vercel.app"
python scripts\smoke_test.py
```

Health only:

```sh
RELAY_API_URL=https://... RELAY_FRONTEND_URL=https://... ./scripts/healthcheck.sh
```

GitHub Actions smoke test:

1. GitHub repository → **Settings** → **Secrets and variables** → **Actions**.
2. Add secret `RELAY_API_KEY`.
3. **Actions** → **Deployment smoke test** → **Run workflow**.
4. Enter the API and Vercel URLs.

Metrics: `GET /metrics` with `Authorization: Bearer <RELAY_METRICS_TOKEN>`.

## 14. GitHub Actions

- `ci.yml`: backend, frontend, both SDKs, and Compose validation.
- `deploy-smoke.yml`: manual health/API smoke test after deployment.

Vercel's Git integration deploys the frontend; Render deploys the API from GitHub. No workflow publishes packages, pushes images, or deploys to a paid service.

## 15. Demonstration worker module

`render.yaml` sets `RELAY_WORKER_TASK_MODULES=relay.worker.examples` so the demo can execute the example tasks. This is not production application code. Replace it with a module exposing:

```python
def register_tasks(registry):
    registry.register("my.task")(my_handler)
```

## 16. Updating and redeploying

1. Back up Neon if you have meaningful data.
2. Push to GitHub.
3. Vercel redeploys the frontend; Render redeploys the API.
4. The API container runs `alembic upgrade head` before starting.
5. Verify `/health/ready` and rerun the smoke test.

If a migration fails, the container does not start. Restore the backup before retrying.

## 17. Operational risks

- Render spin-down stops workers and scheduler maintenance; jobs wait in PostgreSQL.
- 512 MB shared by API and worker is the biggest demo risk. Watch `render_resource_sample` log lines.
- Vercel function-duration limits can cut off a cold-start API request. Reload after the API wakes if necessary.
- Neon scale-to-zero and Upstash command limits can slow the first request.
- No horizontal scaling exists on the free tiers.
- The demo worker uses example tasks until you provide your own module.

## 18. If a provider asks for a card

Do not enter card details. Stop and report it. This plan selects only $0 resources, but the repository cannot override provider signup policy. Neon's Free plan is explicitly card-free; Upstash documents a free tier; Vercel and Render free-plan signup requirements are provider-controlled.

## 19. Final checklist

- [ ] GitHub repository connected
- [ ] Neon project on Free plan
- [ ] Upstash database on Free plan
- [ ] `rk_...` bootstrap key generated and stored
- [ ] Metrics token generated
- [ ] Render API service on **Free**
- [ ] Vercel project on **Hobby**
- [ ] API environment variables set
- [ ] Vercel environment variables set
- [ ] API logs show migrations
- [ ] `/health/live` and `/health/ready` return 200
- [ ] `email` queue created
- [ ] Worker online
- [ ] Vercel frontend loads
- [ ] `scripts/smoke_test.py` passes
- [ ] No card, paid plan, add-on, or custom domain used
