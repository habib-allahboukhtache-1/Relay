# Relay dashboard

## Routes

| Route | Purpose |
| --- | --- |
| `/` | Operational overview: job totals, window activity, charts, recent jobs/failures, queues, workers, workflows, alerts, health |
| `/queues` | Queue search/filter and live counts |
| `/queues/{id}` | Queue configuration, statistics, job listing, activate/deactivate |
| `/jobs` | Job search and URL-persisted filters for status, queue, worker, date, ordering |
| `/jobs/{id}` | Job payload/result/error, lifecycle timestamps, retry policy, attempts, logs, trace and workflow links, cancel/retry actions |
| `/workers` | Worker search/status filters, capacity and heartbeat |
| `/workers/{id}` | Worker metadata, assignments, failures, completions, drain/resume |
| `/workflows` | Workflow definitions |
| `/workflows/{id}` | Graph, latest step states, execution history, controls, JSON definition editor |
| `/schedules` | Recurring schedule list and creation form |
| `/schedules/{id}` | Configuration, edit form, upcoming occurrences, execution history, pause/resume/archive |
| `/analytics` | Windowed metric series, queue/worker/workflow/API analytics |
| `/observability` | Metrics explorer, queues, workers, workflows, API performance, alerts, traces, health |
| `/observability/logs` | Persistent job-log search |
| `/observability/traces/{traceId}` | Span tree and attribute inspection |
| `/settings` | Appearance, API key lifecycle, webhook endpoints/deliveries, links to system surfaces |
| `/login`, `/signup` | Team-console session entry; all signed-in users share one workspace |

## Main workflows

- Inspect system health and throughput on Overview.
- Filter to a queue, open its jobs, then open a job detail.
- Cancel an eligible job or create a linked retry from job detail.
- Drain/resume a worker and inspect its assignments.
- Activate, execute, pause/resume, or cancel a workflow; inspect the graph and step states.
- Create/pause/resume/archive a schedule and inspect its occurrence history.
- Create/revoke API keys and inspect webhook delivery state in Settings.

## API integration

The frontend is a Next.js App Router application using Server Components for reads. Mutations use server actions, revalidate affected routes, and redirect with a success/error notice. All data comes from `/api/v1`; no production view contains sample jobs, metrics, workers, logs, or alerts.

Environment:

- `RELAY_API_URL`: server-side Relay API base URL.
- `RELAY_API_KEY`: optional API key sent as `X-API-Key` when the deployment enforces authentication.
- `FRONTEND_PORT`: host port for the Compose frontend (default 3000).

## Running

```sh
docker compose up -d --build
# UI: http://localhost:3000 (or FRONTEND_PORT)
```

Local frontend:

```sh
cd frontend
npm ci
npm run dev
```

## Testing

```sh
cd frontend
npm run lint
npm run typecheck
npm run build
npx playwright install chromium
npx playwright test
```

Playwright requires the Compose stack for real API data. Set `PLAYWRIGHT_BASE_URL` when using a non-default port.

## Backend extensions in Phase 8

- `POST /api/v1/jobs/{id}/retry` creates a linked queued job from a failed/cancelled job.
- `POST /api/v1/workers/{id}/resume` returns a draining worker to online/busy.
- Queue listing supports name search and active-state filtering.
- Job listing supports worker, created-after, and created-before filters.
- Worker listing supports name/hostname search.

No Phase 8 schema migration was required.

## Known limitations

- Queue and webhook detail pages rely on bounded list fetches; the queue list performs one stats request per displayed queue.
- Workflow editing is a validated JSON definition editor, not a drag-and-drop node editor.
- Webhooks are inspectable in Settings; creation and secret rotation remain API-only.
- No auto-refresh; the Refresh control re-renders server data.
- API authentication is configurable and disabled in development Compose.