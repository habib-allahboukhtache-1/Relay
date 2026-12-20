import Link from 'next/link'

import { setQueueActiveAction } from '@/app/actions'
import { DashboardShell } from '@/components/dashboard-shell'
import { ConfirmSubmit } from '@/components/confirm-submit'
import {
  EmptyState,
  ErrorState,
  JsonBlock,
  MetricCard,
  Notice,
  PageHeader,
  Pagination,
  SectionHeader,
  StatusBadge,
} from '@/components/ui'
import {
  fetchQueue,
  fetchQueueJobs,
  fetchQueueStats,
  type Job,
  type Queue,
  type QueueStats,
} from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function QueueDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ queueId: string }>
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const { queueId } = await params
  const query = await searchParams
  const limit = 20
  const offset = Math.max(0, Number(query.offset ?? 0))
  let queue: Queue | null = null
  let stats: QueueStats | null = null
  let jobs: Awaited<ReturnType<typeof fetchQueueJobs>> | null = null
  let error: string | null = null
  try {
    ;[queue, stats, jobs] = await Promise.all([
      fetchQueue(queueId),
      fetchQueueStats(queueId),
      fetchQueueJobs(queueId, {
        status: query.status,
        order_by: 'priority',
        limit,
        offset,
      }),
    ])
  } catch {
    error = 'This queue could not be loaded.'
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div>
          <Link href="/queues" className="text-xs text-secondary hover:underline">
            Back to queues
          </Link>
        </div>
        {query.notice ? <Notice tone="success" message={query.notice} /> : null}
        {query.error ? <Notice tone="error" message={query.error} /> : null}
        {error || !queue || !stats || !jobs ? (
          <ErrorState message={error ?? 'Queue not found.'} />
        ) : (
          <>
            <PageHeader
              eyebrow="QUEUE"
              title={queue.name}
              description={queue.description ?? 'No description'}
              actions={
                <form action={setQueueActiveAction} className="flex items-center gap-2">
                  <input type="hidden" name="queue_id" value={queue.id} />
                  <input type="hidden" name="active" value={queue.is_active ? 'false' : 'true'} />
                  <input type="hidden" name="return_to" value={`/queues/${queue.id}`} />
                  {queue.is_active ? (
                    <ConfirmSubmit
                      label="Deactivate queue"
                      title="Deactivate this queue?"
                      description="New jobs will be rejected and workers will stop claiming from it. Existing jobs remain."
                      confirmLabel="Deactivate"
                      tone="danger"
                    />
                  ) : (
                    <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">
                      Activate queue
                    </button>
                  )}
                </form>
              }
            />

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard label="Queued" value={String(stats.counts.QUEUED ?? 0)} tone="warning" />
              <MetricCard label="Running" value={String(stats.counts.RUNNING ?? 0)} />
              <MetricCard label="Completed" value={String(stats.counts.COMPLETED ?? 0)} tone="primary" />
              <MetricCard label="Failed / dead-lettered" value={String(stats.counts.FAILED ?? 0)} tone="danger" />
              <MetricCard label="Retry wait" value={String(stats.counts.RETRY_WAIT ?? 0)} />
              <MetricCard label="Pending" value={String(stats.counts.PENDING ?? 0)} />
              <MetricCard label="Cancelled" value={String(stats.counts.CANCELLED ?? 0)} />
              <MetricCard label="Default priority" value={String(queue.default_priority)} hint={`timeout ${queue.default_timeout_seconds ?? 'unset'}`} />
            </div>

            <section className="space-y-2">
              <SectionHeader title="Configuration" description="Persisted queue policy applied to newly submitted jobs." />
              <div className="grid gap-4 rounded-md border border-border bg-surface p-4 lg:grid-cols-2">
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div><dt className="text-xs text-muted-foreground">Queue ID</dt><dd className="break-all font-mono text-xs">{queue.id}</dd></div>
                  <div><dt className="text-xs text-muted-foreground">State</dt><dd><StatusBadge status={queue.is_active ? 'ACTIVE' : 'OFFLINE'} /></dd></div>
                  <div><dt className="text-xs text-muted-foreground">Created</dt><dd className="font-mono text-xs">{queue.created_at}</dd></div>
                  <div><dt className="text-xs text-muted-foreground">Updated</dt><dd className="font-mono text-xs">{queue.updated_at}</dd></div>
                </dl>
                <JsonBlock label="Default retry policy" value={queue.default_retry_policy} />
              </div>
            </section>

            <section className="space-y-3">
              <SectionHeader title="Queue jobs" description="Priority order: higher priority first, then FIFO." />
              <form method="get" className="flex flex-wrap items-end gap-2">
                <label className="space-y-1 text-xs text-muted-foreground">
                  Status
                  <select name="status" defaultValue={query.status ?? ''} className="block rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
                    <option value="">Any status</option>
                    {['PENDING', 'QUEUED', 'RUNNING', 'RETRY_WAIT', 'COMPLETED', 'FAILED', 'CANCELLED'].map((status) => (
                      <option key={status} value={status}>{status}</option>
                    ))}
                  </select>
                </label>
                <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Filter</button>
              </form>
              {jobs.items.length === 0 ? (
                <EmptyState title="No jobs in this queue" />
              ) : (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="w-full min-w-[720px] text-left text-sm">
                    <thead className="bg-surface-raised text-xs text-muted-foreground">
                      <tr>{['Job', 'Task', 'Status', 'Priority', 'Attempts', 'Created'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr>
                    </thead>
                    <tbody>
                      {jobs.items.map((job: Job) => (
                        <tr key={job.id} className="border-t border-border">
                          <td className="px-3 py-2"><Link className="font-mono text-xs text-secondary hover:underline" href={`/jobs/${job.id}`}>{job.id.slice(0, 8)}…</Link></td>
                          <td className="px-3 py-2"><p className="font-medium">{job.name}</p><p className="font-mono text-xs text-muted-foreground">{job.task_type}</p></td>
                          <td className="px-3 py-2"><StatusBadge status={job.status} /></td>
                          <td className="px-3 py-2 font-mono">{job.priority}</td>
                          <td className="px-3 py-2 font-mono">{job.attempt_count}</td>
                          <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{job.created_at}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <Pagination basePath={`/queues/${queue.id}`} params={{ status: query.status }} limit={limit} offset={offset} total={jobs.total} />
            </section>
          </>
        )}
      </div>
    </DashboardShell>
  )
}
