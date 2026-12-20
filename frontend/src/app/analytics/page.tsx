import { DashboardShell } from '@/components/dashboard-shell'
import { Sparkline } from '@/components/sparkline'
import { EmptyState, ErrorState, PageHeader } from '@/components/ui'
import {
  fetchApiPerformance,
  fetchQueueHealth,
  fetchSeries,
  fetchWorkerHealth,
  fetchWorkflowHealth,
  type ApiPerformance,
  type MetricSeries,
  type QueueHealth,
  type WorkerHealth,
  type WorkflowHealth,
} from '@/lib/observability-api'

export const dynamic = 'force-dynamic'

const METRICS = [
  'jobs_submitted',
  'jobs_completed',
  'jobs_failed',
  'retries',
  'dead_letters',
  'execution_duration_avg_ms',
  'queue_wait_avg_ms',
  'api_requests',
]

async function safe<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise
  } catch {
    return null
  }
}

export default async function AnalyticsPage({
  searchParams,
}: {
  searchParams: Promise<{ window?: string }>
}) {
  const params = await searchParams
  const windowSeconds = [3600, 21600, 86400, 604800].includes(Number(params.window))
    ? Number(params.window)
    : 3600
  const bucket = windowSeconds <= 3600 ? 60 : windowSeconds <= 21600 ? 300 : windowSeconds <= 86400 ? 900 : 3600
  const [series, queues, workers, workflows, api] = await Promise.all([
    Promise.all(METRICS.map((metric) => safe(fetchSeries(metric, windowSeconds, bucket)))),
    safe(fetchQueueHealth()),
    safe(fetchWorkerHealth()),
    safe(fetchWorkflowHealth()),
    safe(fetchApiPerformance()),
  ])
  const loadedSeries = series.filter((item): item is MetricSeries => item !== null)
  const apiDown = loadedSeries.length === 0 && queues === null && workers === null

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <PageHeader eyebrow="OPERATIONS / ANALYTICS" title="Analytics" description="Historical windowed aggregates over jobs, retries, dead letters, execution latency, queue wait, API traffic, queues, workers, and workflows." />
          <form method="get" className="flex items-end gap-2">
            <label className="space-y-1 text-xs text-muted-foreground">
              Range
              <select name="window" defaultValue={windowSeconds} className="block rounded-sm border border-border bg-surface px-2 py-1.5 text-sm text-foreground">
                <option value={3600}>Last hour</option>
                <option value={21600}>Last 6 hours</option>
                <option value={86400}>Last 24 hours</option>
                <option value={604800}>Last 7 days</option>
              </select>
            </label>
            <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Apply</button>
          </form>
        </header>

        {apiDown ? <ErrorState message="The Relay API did not respond. Analytics cannot be computed." /> : null}

        <section className="space-y-3">
          <h2 className="text-base font-semibold">Execution trends</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            {loadedSeries.map((item) => (
              <Sparkline key={item.metric} points={item.points} label={`${item.metric} · ${windowSeconds}s`} />
            ))}
          </div>
          {loadedSeries.length === 0 ? <EmptyState title="No series available" /> : null}
        </section>

        <section className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-2">
            <h2 className="text-base font-semibold">Queue performance</h2>
            {queues === null ? <ErrorState message="Queue analytics unavailable." /> : queues.length === 0 ? <EmptyState title="No queues" /> : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="w-full text-left text-sm">
                  <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Queue', 'Depth', 'Avg wait', 'Failure %', 'Throughput', 'Capacity'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                  <tbody>{queues.map((queue: QueueHealth) => (
                    <tr key={queue.queue_id} className="border-t border-border">
                      <td className="px-3 py-2 font-medium">{queue.name}</td>
                      <td className="px-3 py-2 font-mono">{queue.depth}</td>
                      <td className="px-3 py-2 font-mono">{queue.avg_wait_ms === null ? '--' : `${queue.avg_wait_ms.toFixed(0)} ms`}</td>
                      <td className="px-3 py-2 font-mono">{queue.failure_rate.toFixed(1)}</td>
                      <td className="px-3 py-2 font-mono">{queue.throughput}</td>
                      <td className="px-3 py-2 font-mono">{queue.available_capacity}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </div>
          <div className="space-y-2">
            <h2 className="text-base font-semibold">Worker utilization</h2>
            {workers === null ? <ErrorState message="Worker analytics unavailable." /> : workers.length === 0 ? <EmptyState title="No workers" /> : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="w-full text-left text-sm">
                  <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Worker', 'Status', 'Utilization', 'Completed', 'Failed', 'Avg duration'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                  <tbody>{workers.map((worker: WorkerHealth) => (
                    <tr key={worker.id} className="border-t border-border">
                      <td className="px-3 py-2 font-medium">{worker.name}</td>
                      <td className="px-3 py-2 text-xs">{worker.status}</td>
                      <td className="px-3 py-2 font-mono">{worker.utilization.toFixed(1)}%</td>
                      <td className="px-3 py-2 font-mono">{worker.completed}</td>
                      <td className="px-3 py-2 font-mono">{worker.failed}</td>
                      <td className="px-3 py-2 font-mono">{worker.avg_duration_ms === null ? '--' : `${worker.avg_duration_ms.toFixed(0)} ms`}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </div>
        </section>

        <section className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-2">
            <h2 className="text-base font-semibold">Workflow performance</h2>
            {workflows === null ? <ErrorState message="Workflow analytics unavailable." /> : (
              <div className="rounded-md border border-border bg-surface p-4 text-sm">
                <p className="text-xs text-muted-foreground">Executions in window</p>
                <p className="mt-1 font-mono">{workflows.executions_started} started · {workflows.executions_completed} completed · {workflows.executions_failed} failed · {workflows.executions_cancelled} cancelled</p>
                <p className="mt-2 text-xs text-muted-foreground">Average duration: {workflows.avg_duration_ms === null ? '--' : `${workflows.avg_duration_ms.toFixed(0)} ms`}</p>
                <div className="mt-3 flex flex-wrap gap-2">{Object.entries(workflows.status_counts).map(([status, count]) => <span key={status} className="rounded-full border border-border px-2 py-0.5 text-xs">{status} <span className="font-mono">{count}</span></span>)}</div>
              </div>
            )}
          </div>
          <div className="space-y-2">
            <h2 className="text-base font-semibold">API performance</h2>
            {api === null ? <ErrorState message="API analytics unavailable." /> : (
              <div className="rounded-md border border-border bg-surface p-4 text-sm">
                <p className="font-mono text-lg">{api.requests} requests</p>
                <p className="text-xs text-muted-foreground">{api.error_rate.toFixed(1)}% errors · {api.avg_latency_ms.toFixed(1)} ms average</p>
                <ul className="mt-3 max-h-48 space-y-1 overflow-auto font-mono text-[11px]">{api.paths.map((path: ApiPerformance['paths'][number]) => <li key={path.path_group} className="flex justify-between gap-3"><span className="truncate">{path.path_group}</span><span className="text-muted-foreground">{path.requests} · {path.avg_latency_ms.toFixed(1)} ms</span></li>)}</ul>
              </div>
            )}
          </div>
        </section>
      </div>
    </DashboardShell>
  )
}
