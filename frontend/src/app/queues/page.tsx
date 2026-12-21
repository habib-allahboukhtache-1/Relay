import Link from 'next/link'

import { CreateQueueForm } from '@/components/create-queue-form'
import { DashboardShell } from '@/components/dashboard-shell'
import {
  EmptyState,
  ErrorState,
  PageHeader,
  Pagination,
  StatusBadge,
} from '@/components/ui'
import { fetchAllQueueStats, fetchQueues, type QueueStats } from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function QueuesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const params = await searchParams
  const limit = Math.min(100, Math.max(1, Number(params.limit ?? 20)))
  const offset = Math.max(0, Number(params.offset ?? 0))
  let page: Awaited<ReturnType<typeof fetchQueues>> | null = null
  let allStats: QueueStats[] = []
  let error: string | null = null
  try {
    const [queuePage, stats] = await Promise.all([
      fetchQueues({
        limit,
        offset,
        ...(params.q ? { q: params.q } : {}),
        ...(params.is_active ? { is_active: params.is_active === 'true' } : {}),
      }),
      fetchAllQueueStats(),
    ])
    page = queuePage
    allStats = stats
  } catch {
    error = 'Queues could not be loaded from the Relay API.'
  }
  const byQueue = new Map(allStats.map((stat) => [stat.queue_id, stat]))
  const filtering = Boolean(params.q || params.is_active)
  const trulyEmpty = Boolean(page && page.total === 0) && !filtering

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <PageHeader
          eyebrow="ENGINE / QUEUES"
          title="Queues"
          description="Persistent queue configuration, live job counts, and worker capacity. Counts come from queue statistics, not sample data."
        />

        <form method="get" className="flex flex-wrap items-end gap-2 rounded-md border border-border bg-surface p-3">
          <label className="space-y-1 text-xs text-muted-foreground">
            Search
            <input
              name="q"
              defaultValue={params.q ?? ''}
              maxLength={100}
              className="block rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"
              placeholder="queue name"
            />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            State
            <select
              name="is_active"
              defaultValue={params.is_active ?? ''}
              className="block rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"
            >
              <option value="">Any</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </select>
          </label>
          <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">
            Filter
          </button>
          <Link href="/queues" className="px-2 py-1.5 text-sm text-muted-foreground hover:text-foreground">
            Clear
          </Link>
        </form>

        {error ? (
          <ErrorState message={error} />
        ) : trulyEmpty ? (
          <div className="space-y-3">
            <EmptyState
              title="No queues yet"
              description="Queues group related jobs. Create your first queue to start routing work to your workers."
            />
            <CreateQueueForm />
          </div>
        ) : !page || page.items.length === 0 ? (
          <EmptyState
            title="No queues match"
            description="No queues match your current filters."
            action={
              <Link
                href="/queues"
                className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50"
              >
                Clear filters
              </Link>
            }
          />
        ) : (
          <div className="space-y-3">
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground">
                  <tr>
                    {['Queue', 'State', 'Default priority', 'Queued', 'Running', 'Completed', 'Failed', 'Updated'].map((head) => (
                      <th key={head} className="px-3 py-2 font-medium">{head}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((queue) => {
                    const stat = byQueue.get(queue.id)
                    return (
                      <tr key={queue.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link href={`/queues/${queue.id}`} className="font-medium text-secondary hover:underline">
                            {queue.name}
                          </Link>
                          <p className="text-xs text-muted-foreground">{queue.description ?? 'No description'}</p>
                        </td>
                        <td className="px-3 py-2"><StatusBadge status={queue.is_active ? 'ACTIVE' : 'OFFLINE'} /></td>
                        <td className="px-3 py-2 font-mono">{queue.default_priority}</td>
                        <td className="px-3 py-2 font-mono">{stat?.counts.QUEUED ?? '--'}</td>
                        <td className="px-3 py-2 font-mono">{stat?.counts.RUNNING ?? '--'}</td>
                        <td className="px-3 py-2 font-mono">{stat?.counts.COMPLETED ?? '--'}</td>
                        <td className="px-3 py-2 font-mono">{stat?.counts.FAILED ?? '--'}</td>
                        <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{queue.updated_at}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <Pagination basePath="/queues" params={{ q: params.q, is_active: params.is_active }} limit={limit} offset={offset} total={page.total} />
          </div>
        )}
      </div>
    </DashboardShell>
  )
}
