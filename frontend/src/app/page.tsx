import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { LandingPage } from '@/components/landing-page'
import { Sparkline } from '@/components/sparkline'
import {
  EmptyState,
  ErrorState,
  MetricCard,
  PageHeader,
  SectionHeader,
  StatusBadge,
} from '@/components/ui'
import { fetchCurrentUser } from '@/lib/auth'
import { fetchJobs, type Job } from '@/lib/control-plane-api'
import {
  fetchAlerts,
  fetchQueueHealth,
  fetchSeries,
  fetchSystemHealth,
  fetchWorkerHealth,
  fetchWorkflowHealth,
  fetchOverview,
  type AlertInstance,
  type MetricSeries,
  type Overview,
  type QueueHealth,
  type SystemHealth,
  type WorkerHealth,
  type WorkflowHealth,
} from '@/lib/observability-api'
import { fetchWorkflows, type Workflow } from '@/lib/workflows-api'

export const dynamic = 'force-dynamic'

const WINDOWS = [
  { value: 3600, label: 'Last hour' },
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

async function countJobs(status?: string): Promise<number | null> {
  try {
    const page = await fetchJobs({ status, limit: 1 })
    return page.total
  } catch {
    return null
  }
}

export default async function OverviewPage({
  searchParams,
}: {
  searchParams: Promise<{ window?: string }>
}) {
  // Logged-out visitors get the public landing page; signed-in users get
  // the operations dashboard this route has always rendered.
  const user = await fetchCurrentUser()
  if (!user) return <LandingPage />

  const params = await searchParams
  const windowSeconds = WINDOWS.some((item) => item.value === Number(params.window))
    ? Number(params.window)
    : 3600

  const [
    overview,
    queues,
    workers,
    workflowHealth,
    health,
    alerts,
    recentJobs,
    recentFailures,
    workflows,
    submitted,
    completed,
    failed,
    duration,
    totalJobs,
    pendingJobs,
    runningJobs,
    completedJobs,
    failedJobs,
  ] = await Promise.all([
    safe(fetchOverview(windowSeconds)),
    safe(fetchQueueHealth()),
    safe(fetchWorkerHealth()),
    safe(fetchWorkflowHealth()),
    safe(fetchSystemHealth()),
    safe(fetchAlerts()),
    safe(fetchJobs({ limit: 6 })),
    safe(fetchJobs({ status: 'FAILED', limit: 5 })),
    safe(fetchWorkflows()),
    safe(fetchSeries('jobs_submitted', windowSeconds, 60)),
    safe(fetchSeries('jobs_completed', windowSeconds, 60)),
    safe(fetchSeries('jobs_failed', windowSeconds, 60)),
    safe(fetchSeries('execution_duration_avg_ms', windowSeconds, 60)),
    countJobs(),
    countJobs('PENDING'),
    countJobs('RUNNING'),
    countJobs('COMPLETED'),
    countJobs('FAILED'),
  ])

  const apiDown = overview === null && queues === null && health === null
  const activeWorkflows = workflowHealth?.status_counts.RUNNING ?? 0

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <PageHeader
            eyebrow="CONTROL PLANE / OVERVIEW"
            title="Operations overview"
            description="Live operational state from the Relay API: jobs, queues, workers, workflows, alerts, and system health. No demonstration data is used."
          />
          <form method="get" className="flex items-end gap-2">
            <label className="space-y-1 text-xs text-muted-foreground">
              Window
              <select name="window" defaultValue={windowSeconds} className="block rounded-sm border border-border bg-surface px-2 py-1.5 text-sm text-foreground">
                {WINDOWS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Apply</button>
          </form>
        </header>

        {apiDown ? <ErrorState message="The Relay API did not respond. Start the control plane to see live operational data." /> : null}

        <section className="space-y-3">
          <SectionHeader title="Key metrics" description={`Current state plus activity in the last ${windowSeconds / 3600 >= 1 ? `${windowSeconds / 3600}h` : `${windowSeconds}s`}.`} />
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <MetricCard label="Total jobs" value={totalJobs === null ? '--' : String(totalJobs)} />
            <MetricCard label="Pending" value={pendingJobs === null ? '--' : String(pendingJobs)} tone="warning" />
            <MetricCard label="Running" value={runningJobs === null ? '--' : String(runningJobs)} />
            <MetricCard label="Completed" value={completedJobs === null ? '--' : String(completedJobs)} tone="primary" />
            <MetricCard label="Failed" value={failedJobs === null ? '--' : String(failedJobs)} tone="danger" />
            <MetricCard label="Active workers" value={overview ? String(overview.active_workers) : '--'} hint={overview ? `${overview.worker_utilization.toFixed(1)}% utilized` : undefined} />
            <MetricCard label="Queues" value={queues ? String(queues.length) : '--'} />
            <MetricCard label="Active workflows" value={String(activeWorkflows)} />
            <MetricCard label="Retry wait" value={overview ? String(overview.jobs_retrying) : '--'} tone="warning" />
            <MetricCard label="Dead letters" value={overview ? String(overview.dead_letter_count) : '--'} tone="danger" />
          </div>
          {overview ? (
            <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
              <span>Success rate <span className="font-mono text-foreground">{overview.success_rate.toFixed(1)}%</span></span>
              <span>· Failure rate <span className="font-mono text-foreground">{overview.failure_rate.toFixed(1)}%</span></span>
              <span>· Queue backlog <span className="font-mono text-foreground">{overview.queue_backlog}</span></span>
              <span>· Avg execution <span className="font-mono text-foreground">{overview.avg_execution_ms.toFixed(0)} ms</span></span>
              <span>· Active alerts <span className="font-mono text-foreground">{overview.active_alerts}</span></span>
            </div>
          ) : null}
        </section>

        <section className="space-y-3">
          <SectionHeader title="Activity charts" description="Bucket aggregates from persisted jobs and assignments." />
          <div className="grid gap-4 lg:grid-cols-2">
            {[
              ['Submitted jobs', submitted],
              ['Completed jobs', completed],
              ['Failed jobs', failed],
              ['Average execution duration (ms)', duration],
            ].map(([label, series]) =>
              series ? <Sparkline key={String(label)} points={(series as MetricSeries).points} label={String(label)} /> : null,
            )}
          </div>
          {!submitted && !completed && !failed && !duration ? <EmptyState title="No chart data available" /> : null}
        </section>

        <section className="space-y-3">
          <SectionHeader title="Recent jobs" actions={<Link href="/jobs" className="text-xs text-secondary hover:underline">All jobs</Link>} />
          {!recentJobs || recentJobs.items.length === 0 ? <EmptyState title="No jobs yet" /> : (
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Job', 'Task', 'Status', 'Priority', 'Attempts', 'Created'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                <tbody>{recentJobs.items.map((job: Job) => (
                  <tr key={job.id} className="border-t border-border">
                    <td className="px-3 py-2"><Link className="font-mono text-xs text-secondary hover:underline" href={`/jobs/${job.id}`}>{job.id.slice(0, 8)}…</Link></td>
                    <td className="px-3 py-2"><p className="font-medium">{job.name}</p><p className="font-mono text-xs text-muted-foreground">{job.task_type}</p></td>
                    <td className="px-3 py-2"><StatusBadge status={job.status} /></td>
                    <td className="px-3 py-2 font-mono">{job.priority}</td>
                    <td className="px-3 py-2 font-mono">{job.attempt_count}</td>
                    <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{job.created_at}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </section>

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="space-y-2">
            <SectionHeader title="Recent failures" actions={<Link href="/jobs?status=FAILED" className="text-xs text-secondary hover:underline">Inspect</Link>} />
            {!recentFailures || recentFailures.items.length === 0 ? <EmptyState title="No failed jobs" /> : (
              <ul className="rounded-md border border-border bg-surface">
                {recentFailures.items.map((job) => (
                  <li key={job.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-2 text-sm first:border-t-0">
                    <Link className="font-mono text-xs text-secondary hover:underline" href={`/jobs/${job.id}`}>{job.id.slice(0, 8)}…</Link>
                    <span className="min-w-0 flex-1 truncate">{job.name}</span>
                    <span className="text-xs text-destructive">{job.failure_reason ?? job.status}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="space-y-2">
            <SectionHeader title="Recent alerts" actions={<Link href="/observability#alerts" className="text-xs text-secondary hover:underline">All alerts</Link>} />
            {!alerts || alerts.items.length === 0 ? <EmptyState title="No alert instances" /> : (
              <ul className="rounded-md border border-border bg-surface">
                {alerts.items.slice(0, 5).map((alert: AlertInstance) => (
                  <li key={alert.id} className="flex items-center justify-between gap-3 border-t border-border px-4 py-2 text-sm first:border-t-0">
                    <StatusBadge status={alert.state} />
                    <span className="font-mono text-xs text-muted-foreground">value {alert.value ?? '--'}</span>
                    <span className="font-mono text-xs text-muted-foreground">{alert.started_at}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <section className="space-y-3">
          <SectionHeader title="Queue status" actions={<Link href="/queues" className="text-xs text-secondary hover:underline">Manage queues</Link>} />
          {!queues || queues.length === 0 ? <EmptyState title="No queues" /> : (
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Queue', 'Depth', 'Queued', 'Running', 'Retry wait', 'Failure %', 'Capacity', 'Diagnostics'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                <tbody>{queues.map((queue: QueueHealth) => (
                  <tr key={queue.queue_id} className="border-t border-border">
                    <td className="px-3 py-2 font-medium">{queue.name}</td>
                    <td className="px-3 py-2 font-mono">{queue.depth}</td>
                    <td className="px-3 py-2 font-mono">{queue.queued}</td>
                    <td className="px-3 py-2 font-mono">{queue.running}</td>
                    <td className="px-3 py-2 font-mono">{queue.retry_wait}</td>
                    <td className="px-3 py-2 font-mono">{queue.failure_rate.toFixed(1)}</td>
                    <td className="px-3 py-2 font-mono">{queue.available_capacity}</td>
                    <td className="max-w-64 px-3 py-2 text-xs text-muted-foreground">{queue.diagnostics.join(' · ') || 'Healthy'}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </section>

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="space-y-2">
            <SectionHeader title="Worker status" actions={<Link href="/workers" className="text-xs text-secondary hover:underline">All workers</Link>} />
            {!workers || workers.length === 0 ? <EmptyState title="No registered workers" /> : (
              <ul className="rounded-md border border-border bg-surface">
                {workers.slice(0, 6).map((worker: WorkerHealth) => (
                  <li key={worker.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2 text-sm first:border-t-0">
                    <Link href={`/workers/${worker.id}`} className="font-medium text-secondary hover:underline">{worker.name}</Link>
                    <StatusBadge status={worker.status} />
                    <span className="font-mono text-xs">{worker.active_jobs}/{worker.max_concurrency}</span>
                    <span className="font-mono text-xs text-muted-foreground">{worker.utilization.toFixed(0)}%</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="space-y-2">
            <SectionHeader title="Active workflows" actions={<Link href="/workflows" className="text-xs text-secondary hover:underline">All workflows</Link>} />
            {!workflows || workflows.items.length === 0 ? <EmptyState title="No workflows" /> : (
              <ul className="rounded-md border border-border bg-surface">
                {workflows.items.slice(0, 6).map((workflow: Workflow) => (
                  <li key={workflow.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2 text-sm first:border-t-0">
                    <Link href={`/workflows/${workflow.id}`} className="font-medium text-secondary hover:underline">{workflow.name}</Link>
                    <StatusBadge status={workflow.status} />
                    <span className="font-mono text-xs text-muted-foreground">v{workflow.latest_version}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <section className="space-y-2">
          <SectionHeader title="System health" actions={<Link href="/observability#health" className="text-xs text-secondary hover:underline">Full diagnostics</Link>} />
          {!health ? <EmptyState title="Health unavailable" /> : <HealthComponents health={health} />}
        </section>
      </div>
    </DashboardShell>
  )
}

function HealthComponents({ health }: { health: SystemHealth }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">Overall <span className="font-medium text-foreground">{health.status}</span></p>
      <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {health.components.map((component) => (
          <li key={component.name} className="flex items-start justify-between gap-3 rounded-md border border-border bg-surface px-3 py-2 text-sm">
            <div><p className="font-medium">{component.name}</p>{component.detail ? <p className="text-xs text-muted-foreground">{component.detail}</p> : null}</div>
            <StatusBadge status={component.status.toUpperCase()} />
          </li>
        ))}
      </ul>
    </div>
  )
}
