import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { Sparkline } from '@/components/sparkline'
import {
  fetchAlerts,
  fetchApiPerformance,
  fetchMetricCatalog,
  fetchOverview,
  fetchQueueHealth,
  fetchSeries,
  fetchSystemHealth,
  fetchTraces,
  fetchWorkerHealth,
  fetchWorkflowHealth,
  type AlertInstance,
  type ApiPerformance,
  type MetricCatalogItem,
  type MetricSeries,
  type Overview,
  type QueueHealth,
  type SystemHealth,
  type TraceSummary,
  type WorkerHealth,
  type WorkflowHealth,
} from '@/lib/observability-api'
import { cn } from '@/lib/utils'

export const dynamic = 'force-dynamic'

const WINDOWS = [
  { value: 3600, label: 'Last hour' },
  { value: 21600, label: 'Last 6 hours' },
  { value: 86400, label: 'Last 24 hours' },
  { value: 604800, label: 'Last 7 days' },
]

async function safe<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise
  } catch {
    return null
  }
}

function bucketFor(windowSeconds: number): number {
  if (windowSeconds <= 3600) return 60
  if (windowSeconds <= 21600) return 300
  if (windowSeconds <= 86400) return 900
  return 3600
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-md border border-border bg-surface px-4 py-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 font-mono text-xl tabular-nums">{value}</p>
      {hint ? <p className="text-[11px] text-muted-foreground">{hint}</p> : null}
    </div>
  )
}

function Section({
  id,
  title,
  description,
  children,
}: {
  id: string
  title: string
  description: string
  children: React.ReactNode
}) {
  return (
    <section id={id} aria-labelledby={`${id}-heading`} className="space-y-3">
      <header className="space-y-1">
        <h2 id={`${id}-heading`} className="text-base font-semibold">
          {title}
        </h2>
        <p className="max-w-3xl text-xs leading-relaxed text-muted-foreground">{description}</p>
      </header>
      {children}
    </section>
  )
}

function Unavailable({ what }: { what: string }) {
  return (
    <div className="rounded-md border border-dashed border-border px-4 py-3 text-xs text-muted-foreground">
      {what} is unavailable. Check that the Relay API is running.
    </div>
  )
}

export default async function ObservabilityPage({
  searchParams,
}: {
  searchParams: Promise<{ window?: string; metric?: string }>
}) {
  const query = await searchParams
  const requestedWindow = Number(query.window ?? 3600)
  const windowSeconds = WINDOWS.some((item) => item.value === requestedWindow)
    ? requestedWindow
    : 3600

  const catalog = (await safe(fetchMetricCatalog())) ?? []
  const requestedMetric = query.metric ?? 'jobs_submitted'
  const metric = catalog.some((item) => item.name === requestedMetric)
    ? requestedMetric
    : (catalog[0]?.name ?? 'jobs_submitted')

  const [
    overview,
    series,
    queues,
    workers,
    workflowHealth,
    apiPerformance,
    health,
    alerts,
    traces,
  ] = await Promise.all([
    safe(fetchOverview(windowSeconds)),
    safe(fetchSeries(metric, windowSeconds, bucketFor(windowSeconds))),
    safe(fetchQueueHealth()),
    safe(fetchWorkerHealth()),
    safe(fetchWorkflowHealth()),
    safe(fetchApiPerformance()),
    safe(fetchSystemHealth()),
    safe(fetchAlerts()),
    safe(fetchTraces()),
  ])

  const apiDown =
    overview === null &&
    series === null &&
    queues === null &&
    workers === null &&
    health === null

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-10">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-2">
            <p className="font-mono text-xs text-primary">OPERATIONS / OBSERVABILITY</p>
            <h1 className="text-2xl font-semibold tracking-tight">System observability</h1>
            <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
              Live control-plane metrics from Relay&apos;s PostgreSQL state, structured logs,
              OpenTelemetry spans, and alert rules. Nothing on this page is generated when the
              backend has no data.
            </p>
          </div>
          <form method="get" className="flex items-end gap-2">
            <label className="space-y-1 text-xs text-muted-foreground">
              Window
              <select
                name="window"
                defaultValue={windowSeconds}
                className="block rounded-sm border border-border bg-surface px-2 py-1.5 text-sm text-foreground"
              >
                {WINDOWS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm transition-colors hover:border-primary/50"
            >
              Apply
            </button>
            <Link href="/observability/logs" className="px-2 py-1.5 text-sm text-secondary hover:underline">
              Logs explorer
            </Link>
          </form>
        </header>

        {apiDown ? (
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            The Relay API did not respond. Metrics, logs, traces, alerts, and health cannot be
            shown until the control plane is reachable.
          </div>
        ) : null}

        <Section
          id="overview"
          title="Observability overview"
          description="Current window totals derived from persisted jobs, assignments, workers, and alert state."
        >
          {overview ? (
            <>
              <div className="flex flex-wrap gap-2 text-xs">
                {[
                  ['Jobs submitted', overview.jobs_submitted],
                  ['Completed', overview.jobs_completed],
                  ['Failed', overview.jobs_failed],
                  ['Retrying', overview.jobs_retrying],
                ].map(([label, value]) => (
                  <span key={String(label)} className="rounded-full border border-border px-2.5 py-1">
                    <span className="text-muted-foreground">{label}</span>{' '}
                    <span className="font-mono">{value}</span>
                  </span>
                ))}
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Stat label="Success rate" value={`${overview.success_rate.toFixed(1)}%`} hint={`${overview.jobs_completed} completed`} />
                <Stat label="Failure rate" value={`${overview.failure_rate.toFixed(1)}%`} hint={`${overview.jobs_failed} failed`} />
                <Stat label="Queue backlog" value={String(overview.queue_backlog)} hint="queued jobs" />
                <Stat label="Active workers" value={String(overview.active_workers)} hint={`${overview.worker_utilization.toFixed(1)}% utilized`} />
                <Stat label="Avg execution" value={`${overview.avg_execution_ms.toFixed(0)} ms`} hint="finished attempts in window" />
                <Stat label="Retrying" value={String(overview.jobs_retrying)} hint="RETRY_WAIT" />
                <Stat label="Dead letters" value={String(overview.dead_letter_count)} hint="permanent dispositions" />
                <Stat label="Active alerts" value={String(overview.active_alerts)} hint="FIRING" />
              </div>
            </>
          ) : (
            <Unavailable what="Overview metrics" />
          )}
        </Section>

        <Section
          id="metrics"
          title="Metrics explorer"
          description="Select a supported metric and window. Points are SQL aggregates over Relay's authoritative tables or the API rollup."
        >
          <form method="get" className="flex flex-wrap items-end gap-2">
            <input type="hidden" name="window" value={windowSeconds} />
            <label className="space-y-1 text-xs text-muted-foreground">
              Metric
              <select
                name="metric"
                defaultValue={metric}
                className="block min-w-56 rounded-sm border border-border bg-surface px-2 py-1.5 text-sm text-foreground"
              >
                {catalog.map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.name} · {item.unit}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm transition-colors hover:border-primary/50"
            >
              Load series
            </button>
          </form>
          {series ? (
            <Sparkline points={series.points} label={`${series.metric} · ${windowSeconds}s window · ${series.bucket_seconds}s buckets`} />
          ) : (
            <Unavailable what="Metric series" />
          )}
          <div className="grid gap-2 text-xs text-muted-foreground sm:grid-cols-2 lg:grid-cols-3">
            {catalog.map((item: MetricCatalogItem) => (
              <p key={item.name}>
                <span className="font-mono text-foreground">{item.name}</span> · {item.description}
              </p>
            ))}
          </div>
        </Section>

        <Section
          id="queues"
          title="Queue monitoring"
          description="Queue depth, throughput, waiting time, capacity, and rule-based diagnostics. Depth is current state; completed/failed totals are historical."
        >
          {queues ? (
            queues.length === 0 ? (
              <div className="rounded-md border border-dashed border-border px-4 py-3 text-xs text-muted-foreground">
                No queues exist yet.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="bg-surface-raised text-xs text-muted-foreground">
                    <tr>
                      {['Queue', 'Depth', 'Queued / Running', 'Retry wait', 'Avg wait', 'Failure %', 'Capacity', 'Diagnostics'].map((head) => (
                        <th key={head} className="px-3 py-2 font-medium">{head}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {queues.map((queue: QueueHealth) => (
                      <tr key={queue.queue_id} className="border-t border-border align-top">
                        <td className="px-3 py-2">
                          <p className="font-medium">{queue.name}</p>
                          <p className="text-xs text-muted-foreground">{queue.is_active ? 'active' : 'inactive'}</p>
                        </td>
                        <td className="px-3 py-2 font-mono">{queue.depth}</td>
                        <td className="px-3 py-2 font-mono">{queue.queued} / {queue.running}</td>
                        <td className="px-3 py-2 font-mono">{queue.retry_wait}</td>
                        <td className="px-3 py-2 font-mono">{queue.avg_wait_ms === null ? '--' : `${queue.avg_wait_ms.toFixed(0)} ms`}</td>
                        <td className={cn('px-3 py-2 font-mono', queue.failure_rate > 20 ? 'text-destructive' : '')}>{queue.failure_rate.toFixed(1)}</td>
                        <td className="px-3 py-2 font-mono">{queue.available_capacity}</td>
                        <td className="max-w-72 px-3 py-2 text-xs text-muted-foreground">
                          {queue.diagnostics.length ? queue.diagnostics.join(' · ') : 'No diagnostics.'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          ) : (
            <Unavailable what="Queue health" />
          )}
        </Section>

        <Section
          id="workers"
          title="Worker monitoring"
          description="Heartbeat-backed status, capacity, utilization, and windowed attempt outcomes. Health is never inferred from one number."
        >
          {workers ? (
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground">
                  <tr>
                    {['Worker', 'Status', 'Active / Max', 'Utilization', 'Completed', 'Failed', 'Avg duration', 'Disconnects', 'Last heartbeat'].map((head) => (
                      <th key={head} className="px-3 py-2 font-medium">{head}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {workers.map((worker: WorkerHealth) => (
                    <tr key={worker.id} className="border-t border-border">
                      <td className="px-3 py-2 font-medium">{worker.name}</td>
                      <td className="px-3 py-2 text-xs">{worker.status}</td>
                      <td className="px-3 py-2 font-mono">{worker.active_jobs} / {worker.max_concurrency}</td>
                      <td className="px-3 py-2 font-mono">{worker.utilization.toFixed(1)}%</td>
                      <td className="px-3 py-2 font-mono">{worker.completed}</td>
                      <td className="px-3 py-2 font-mono">{worker.failed}</td>
                      <td className="px-3 py-2 font-mono">{worker.avg_duration_ms === null ? '--' : `${worker.avg_duration_ms.toFixed(0)} ms`}</td>
                      <td className="px-3 py-2 font-mono">{worker.disconnects}</td>
                      <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{worker.last_heartbeat_at ?? '--'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Unavailable what="Worker health" />
          )}
        </Section>

        <div className="grid gap-6 lg:grid-cols-2">
          <Section id="workflows" title="Workflow analytics" description="Definition states and execution outcomes in the selected window.">
            {workflowHealth ? <WorkflowStats data={workflowHealth} /> : <Unavailable what="Workflow analytics" />}
          </Section>
          <Section id="api" title="API performance" description="Rolled-up API request counts, errors, and average latency by route template.">
            {apiPerformance ? <ApiStats data={apiPerformance} /> : <Unavailable what="API performance" />}
          </Section>
        </div>

        <Section id="alerts" title="Alerts & incidents" description="Active and historical alert instances. FIRING requires a sustained breach across the configured evaluation window.">
          {alerts ? (
            alerts.items.length === 0 ? (
              <div className="rounded-md border border-dashed border-border px-4 py-3 text-xs text-muted-foreground">
                No alert instances have been recorded.
              </div>
            ) : (
              <ul className="rounded-md border border-border bg-surface">
                {alerts.items.map((alert: AlertInstance) => (
                  <li key={alert.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-2 first:border-t-0">
                    <span className={cn('text-sm font-medium', alert.state === 'FIRING' ? 'text-destructive' : alert.state === 'RESOLVED' ? 'text-muted-foreground' : 'text-warning')}>
                      {alert.state}
                    </span>
                    <span className="font-mono text-xs text-muted-foreground">value {alert.value ?? '--'}</span>
                    <span className="font-mono text-xs text-muted-foreground">started {alert.started_at}</span>
                  </li>
                ))}
              </ul>
            )
          ) : (
            <Unavailable what="Alerts" />
          )}
        </Section>

        <Section id="traces" title="Distributed traces" description="Recent OpenTelemetry traces persisted by the API. Open a trace to inspect its span tree.">
          {traces ? (
            traces.items.length === 0 ? (
              <div className="rounded-md border border-dashed border-border px-4 py-3 text-xs text-muted-foreground">
                No traces have been recorded yet.
              </div>
            ) : (
              <ul className="rounded-md border border-border bg-surface">
                {traces.items.map((trace: TraceSummary) => (
                  <li key={trace.trace_id} className="border-t border-border first:border-t-0">
                    <Link href={`/observability/traces/${trace.trace_id}`} className="flex flex-wrap items-center justify-between gap-3 px-4 py-2 text-sm hover:bg-surface-raised">
                      <span className="font-mono text-xs">{trace.trace_id.slice(0, 16)}…</span>
                      <span className="text-xs text-muted-foreground">{trace.root_name}</span>
                      <span className="font-mono text-xs">{trace.duration_ms} ms</span>
                      <span className="text-xs">{trace.span_count} spans</span>
                      <span className={cn('text-xs', trace.error_count ? 'text-destructive' : 'text-muted-foreground')}>{trace.error_count} errors</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )
          ) : (
            <Unavailable what="Traces" />
          )}
        </Section>

        <Section id="health" title="System health" description="Database and Redis are required dependencies. Maintenance and worker infrastructure degrade without blocking API readiness.">
          {health ? <HealthPanel data={health} /> : <Unavailable what="System health" />}
        </Section>
      </div>
    </DashboardShell>
  )
}

function WorkflowStats({ data }: { data: WorkflowHealth }) {
  return (
    <dl className="grid grid-cols-2 gap-3 text-sm">
      {Object.entries(data.status_counts).map(([status, count]) => (
        <div key={status} className="rounded-md border border-border px-3 py-2">
          <dt className="text-xs text-muted-foreground">{status}</dt>
          <dd className="font-mono text-lg">{count}</dd>
        </div>
      ))}
      <div className="col-span-2 text-xs text-muted-foreground">
        Window: {data.executions_started} started · {data.executions_completed} completed · {data.executions_failed} failed · {data.executions_cancelled} cancelled · avg {data.avg_duration_ms?.toFixed(0) ?? '--'} ms
      </div>
    </dl>
  )
}

function ApiStats({ data }: { data: ApiPerformance }) {
  return (
    <div className="space-y-3 text-sm">
      <p className="text-xs text-muted-foreground">
        {data.requests} requests · {data.errors} errors · {data.error_rate.toFixed(1)}% error rate · {data.avg_latency_ms.toFixed(1)} ms average
      </p>
      <ul className="max-h-64 space-y-1 overflow-auto rounded-md border border-border p-2 font-mono text-xs">
        {data.paths.map((path) => (
          <li key={path.path_group} className="flex items-center justify-between gap-2">
            <span className="truncate">{path.path_group}</span>
            <span className="shrink-0 text-muted-foreground">{path.requests} req · {path.avg_latency_ms.toFixed(1)} ms · {path.error_rate.toFixed(1)}% err</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function HealthPanel({ data }: { data: SystemHealth }) {
  return (
    <div className="space-y-2">
      <p className="text-xs">
        Overall: <span className={cn('font-medium', data.status === 'healthy' ? 'text-primary' : data.status === 'degraded' ? 'text-warning' : 'text-destructive')}>{data.status}</span>
      </p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {data.components.map((component) => (
          <li key={component.name} className="flex items-start justify-between gap-3 rounded-md border border-border px-3 py-2 text-sm">
            <div>
              <p className="font-medium">{component.name}</p>
              {component.detail ? <p className="text-xs text-muted-foreground">{component.detail}</p> : null}
            </div>
            <span className={cn('text-xs font-medium', component.status === 'healthy' ? 'text-primary' : component.status === 'degraded' ? 'text-warning' : 'text-destructive')}>
              {component.status}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
