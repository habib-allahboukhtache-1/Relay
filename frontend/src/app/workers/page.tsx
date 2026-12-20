import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { RefreshButton } from '@/components/refresh-button'
import { EmptyState, ErrorState, PageHeader, Pagination, StatusBadge } from '@/components/ui'
import { fetchWorkers } from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

const STATUSES = ['STARTING', 'ONLINE', 'BUSY', 'DRAINING', 'UNHEALTHY', 'OFFLINE']

export default async function WorkersPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const params = await searchParams
  const limit = Math.min(100, Math.max(1, Number(params.limit ?? 20)))
  const offset = Math.max(0, Number(params.offset ?? 0))
  let page: Awaited<ReturnType<typeof fetchWorkers>> | null = null
  let error: string | null = null
  try {
    page = await fetchWorkers({ status: params.status, q: params.q, limit, offset })
  } catch {
    error = 'Workers could not be loaded.'
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <PageHeader
          eyebrow="ENGINE / WORKERS"
          title="Workers"
          description="Registered Relay worker processes, heartbeat-backed status, queue subscriptions, and concurrency capacity."
          actions={<RefreshButton />}
        />
        <form method="get" className="flex flex-wrap items-end gap-2 rounded-md border border-border bg-surface p-3">
          <label className="space-y-1 text-xs text-muted-foreground">
            Search
            <input name="q" defaultValue={params.q ?? ''} maxLength={100} placeholder="name or hostname" className="block rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Status
            <select name="status" defaultValue={params.status ?? ''} className="block rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              <option value="">Any status</option>
              {STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
            </select>
          </label>
          <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Filter</button>
          <Link href="/workers" className="px-2 py-1.5 text-sm text-muted-foreground hover:text-foreground">Clear</Link>
        </form>

        {error ? (
          <ErrorState message={error} />
        ) : !page || page.items.length === 0 ? (
          <EmptyState title="No workers match" description="Start a worker with the relay-worker CLI." />
        ) : (
          <div className="space-y-3">
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[900px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground">
                  <tr>{['Worker', 'Host', 'Status', 'Queues', 'Active / Max', 'Available', 'Utilization', 'Heartbeat', 'Version'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr>
                </thead>
                <tbody>
                  {page.items.map((worker) => (
                    <tr key={worker.id} className="border-t border-border">
                      <td className="px-3 py-2"><Link href={`/workers/${worker.id}`} className="font-medium text-secondary hover:underline">{worker.name}</Link><p className="font-mono text-[11px] text-muted-foreground">{worker.id.slice(0, 8)}…</p></td>
                      <td className="px-3 py-2 text-xs">{worker.hostname}</td>
                      <td className="px-3 py-2"><StatusBadge status={worker.status} /></td>
                      <td className="px-3 py-2 font-mono text-xs">{worker.supported_queues.join(', ') || '--'}</td>
                      <td className="px-3 py-2 font-mono">{worker.active_jobs} / {worker.max_concurrency}</td>
                      <td className="px-3 py-2 font-mono">{worker.available_capacity}</td>
                      <td className="px-3 py-2 font-mono">{worker.max_concurrency ? `${((worker.active_jobs / worker.max_concurrency) * 100).toFixed(0)}%` : '--'}</td>
                      <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{worker.last_heartbeat_at ?? '--'}</td>
                      <td className="px-3 py-2 font-mono text-xs">{worker.version}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination basePath="/workers" params={{ q: params.q, status: params.status }} limit={limit} offset={offset} total={page.total} />
          </div>
        )}
      </div>
    </DashboardShell>
  )
}
