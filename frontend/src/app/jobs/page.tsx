import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { RefreshButton } from '@/components/refresh-button'
import {
  EmptyState,
  ErrorState,
  PageHeader,
  Pagination,
  StatusBadge,
} from '@/components/ui'
import {
  fetchAssignments,
  fetchJobs,
  fetchQueues,
  fetchWorkers,
  type Assignment,
  type Job,
  type Queue,
  type Worker,
} from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

const STATUSES = ['PENDING', 'QUEUED', 'RUNNING', 'RETRY_WAIT', 'COMPLETED', 'FAILED', 'CANCELLED']

function isoUtc(value?: string): string | undefined {
  if (!value) return undefined
  const withSeconds = value.length === 16 ? `${value}:00` : value
  return `${withSeconds}Z`
}

async function latestAssignments(jobIds: string[]): Promise<Map<string, Assignment>> {
  const byJob = new Map<string, Assignment>()
  if (jobIds.length === 0) return byJob
  try {
    const page = await fetchAssignments({ job_ids: jobIds, limit: 100 })
    for (const assignment of page.items) {
      if (!byJob.has(assignment.job_id)) byJob.set(assignment.job_id, assignment)
    }
  } catch {
    // The jobs table remains useful without assignment enrichment.
  }
  return byJob
}

export default async function JobsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const params = await searchParams
  const limit = Math.min(100, Math.max(1, Number(params.limit ?? 20)))
  const offset = Math.max(0, Number(params.offset ?? 0))
  let jobs: Awaited<ReturnType<typeof fetchJobs>> | null = null
  let queues: Queue[] = []
  let workers: Worker[] = []
  let error: string | null = null
  try {
    const [jobPage, queuePage, workerPage] = await Promise.all([
      fetchJobs({
        q: params.q,
        status: params.status,
        queue_id: params.queue_id,
        worker_id: params.worker_id,
        created_after: isoUtc(params.created_after),
        created_before: isoUtc(params.created_before),
        order_by: params.order_by ?? 'created_desc',
        limit,
        offset,
      }),
      fetchQueues({ limit: 100 }),
      fetchWorkers({ limit: 100 }),
    ])
    jobs = jobPage
    queues = queuePage.items
    workers = workerPage.items
  } catch {
    error = 'Jobs could not be loaded from the Relay API.'
  }
  const queueNames = new Map(queues.map((queue) => [queue.id, queue.name]))
  const assignmentByJob = jobs
    ? await latestAssignments(jobs.items.map((job) => job.id))
    : new Map<string, Assignment>()

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <PageHeader
          eyebrow="ENGINE / JOBS"
          title="Jobs"
          description="Every job is a durable Relay record. Filters are shareable through the URL; overflow is paginated."
          actions={<RefreshButton />}
        />

        <form method="get" className="grid gap-3 rounded-md border border-border bg-surface p-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="space-y-1 text-xs text-muted-foreground">
            Search ID or task
            <input name="q" defaultValue={params.q ?? ''} maxLength={100} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Status
            <select name="status" defaultValue={params.status ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              <option value="">Any status</option>
              {STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Queue
            <select name="queue_id" defaultValue={params.queue_id ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              <option value="">Any queue</option>
              {queues.map((queue) => <option key={queue.id} value={queue.id}>{queue.name}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Worker
            <select name="worker_id" defaultValue={params.worker_id ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              <option value="">Any worker</option>
              {workers.map((worker) => <option key={worker.id} value={worker.id}>{worker.name}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Created after (UTC)
            <input type="datetime-local" name="created_after" defaultValue={params.created_after ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Created before (UTC)
            <input type="datetime-local" name="created_before" defaultValue={params.created_before ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Order
            <select name="order_by" defaultValue={params.order_by ?? 'created_desc'} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              <option value="created_desc">Newest first</option>
              <option value="priority">Priority then FIFO</option>
            </select>
          </label>
          <div className="flex items-end gap-2">
            <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Apply filters</button>
            <Link href="/jobs" className="px-2 py-1.5 text-sm text-muted-foreground hover:text-foreground">Clear</Link>
          </div>
        </form>

        {error ? (
          <ErrorState message={error} />
        ) : !jobs || jobs.items.length === 0 ? (
          <EmptyState title="No jobs match" description="Submit a job through the API or clear the filters." />
        ) : (
          <div className="space-y-3">
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[980px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground">
                  <tr>{['Job', 'Task', 'Queue', 'Status', 'Priority', 'Attempts', 'Worker', 'Created', 'Duration'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr>
                </thead>
                <tbody>
                  {jobs.items.map((job: Job) => {
                    const assignment = assignmentByJob.get(job.id)
                    return (
                      <tr key={job.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link href={`/jobs/${job.id}`} className="font-mono text-xs text-secondary hover:underline">{job.id.slice(0, 8)}…</Link>
                        </td>
                        <td className="px-3 py-2">
                          <p className="font-medium">{job.name}</p>
                          <p className="font-mono text-xs text-muted-foreground">{job.task_type}</p>
                        </td>
                        <td className="px-3 py-2 text-xs">{queueNames.get(job.queue_id) ?? job.queue_id.slice(0, 8)}</td>
                        <td className="px-3 py-2"><StatusBadge status={job.status} /></td>
                        <td className="px-3 py-2 font-mono">{job.priority}</td>
                        <td className="px-3 py-2 font-mono">{job.attempt_count}</td>
                        <td className="px-3 py-2 font-mono text-xs">
                          {assignment ? <Link className="text-secondary hover:underline" href={`/workers/${assignment.worker_id}`}>{assignment.worker_id.slice(0, 8)}…</Link> : '--'}
                        </td>
                        <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{job.created_at}</td>
                        <td className="px-3 py-2 font-mono text-xs">{job.duration_ms === null ? '--' : `${job.duration_ms} ms`}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <Pagination basePath="/jobs" params={{ q: params.q, status: params.status, queue_id: params.queue_id, worker_id: params.worker_id, order_by: params.order_by }} limit={limit} offset={offset} total={jobs.total} />
          </div>
        )}
      </div>
    </DashboardShell>
  )
}
