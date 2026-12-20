import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { fetchLogs, type JobLog } from '@/lib/observability-api'
import { cn } from '@/lib/utils'

export const dynamic = 'force-dynamic'

const LEVELS = ['', 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
const SOURCES = ['', 'SYSTEM', 'TASK']

export default async function LogsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const params = await searchParams
  const offset = Math.max(0, Number(params.offset ?? 0))
  const limit = 50
  let page: Awaited<ReturnType<typeof fetchLogs>> | null = null
  let error: string | null = null
  try {
    page = await fetchLogs({
      q: params.q,
      level: params.level,
      source: params.source,
      job_id: params.job_id,
      worker_id: params.worker_id,
      trace_id: params.trace_id,
      limit,
      offset,
    })
  } catch {
    error = 'The Relay API did not return log data.'
  }

  const base = new URLSearchParams()
  for (const key of ['q', 'level', 'source', 'job_id', 'worker_id', 'trace_id']) {
    if (params[key]) base.set(key, params[key] as string)
  }

  const pageLink = (nextOffset: number) => {
    const query = new URLSearchParams(base)
    query.set('offset', String(Math.max(0, nextOffset)))
    return `/observability/logs?${query.toString()}`
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-2">
            <p className="font-mono text-xs text-primary">OPERATIONS / LOGS</p>
            <h1 className="text-2xl font-semibold tracking-tight">Logs explorer</h1>
            <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
              Persistent job execution logs from the control plane and task handlers. Application
              process logs remain on stdout; these records are attached to jobs and attempts.
            </p>
          </div>
          <Link href="/observability" className="text-sm text-secondary hover:underline">
            Back to observability
          </Link>
        </header>

        <form method="get" className="grid gap-3 rounded-md border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="space-y-1 text-xs text-muted-foreground">
            Search text
            <input name="q" defaultValue={params.q ?? ''} maxLength={200} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Level
            <select name="level" defaultValue={params.level ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              {LEVELS.map((level) => <option key={level} value={level}>{level || 'Any level'}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Source
            <select name="source" defaultValue={params.source ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">
              {SOURCES.map((source) => <option key={source} value={source}>{source || 'Any source'}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Trace ID
            <input name="trace_id" defaultValue={params.trace_id ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Job ID
            <input name="job_id" defaultValue={params.job_id ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" />
          </label>
          <label className="space-y-1 text-xs text-muted-foreground">
            Worker ID
            <input name="worker_id" defaultValue={params.worker_id ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" />
          </label>
          <div className="flex items-end gap-2 sm:col-span-2">
            <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm transition-colors hover:border-primary/50">
              Search logs
            </button>
            <Link href="/observability/logs" className="rounded-sm px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground">
              Clear
            </Link>
          </div>
        </form>

        {error ? (
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">{error}</div>
        ) : page && page.items.length === 0 ? (
          <div className="rounded-md border border-dashed border-border px-4 py-6 text-sm text-muted-foreground">
            No log records match these filters.
          </div>
        ) : page ? (
          <div className="space-y-3">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>{page.total} matching records</span>
              <span className="font-mono">offset {page.offset} · limit {page.limit}</span>
            </div>
            <ol className="rounded-md border border-border bg-surface">
              {page.items.map((entry: JobLog) => (
                <li key={entry.id} className="grid gap-1 border-t border-border px-4 py-2 first:border-t-0 md:grid-cols-[auto_auto_auto_minmax(0,1fr)] md:gap-3">
                  <span className="font-mono text-xs text-muted-foreground">{entry.created_at}</span>
                  <span className={cn('text-xs font-medium', entry.level === 'ERROR' || entry.level === 'CRITICAL' ? 'text-destructive' : entry.level === 'WARNING' ? 'text-warning' : 'text-muted-foreground')}>{entry.level}</span>
                  <span className="text-xs text-muted-foreground">{entry.source}</span>
                  <div className="min-w-0">
                    <p className="break-words text-sm">{entry.message}</p>
                    <p className="truncate font-mono text-[11px] text-muted-foreground">
                      job {entry.job_id}{entry.trace_id ? ` · trace ${entry.trace_id}` : ''}
                    </p>
                    {Object.keys(entry.context).length > 0 ? (
                      <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded bg-background p-2 font-mono text-[11px] text-muted-foreground">{JSON.stringify(entry.context, null, 2)}</pre>
                    ) : null}
                  </div>
                </li>
              ))}
            </ol>
            <div className="flex items-center gap-3 text-sm">
              {offset > 0 ? <Link className="text-secondary hover:underline" href={pageLink(offset - limit)}>Previous</Link> : <span className="text-muted-foreground">Previous</span>}
              {offset + limit < page.total ? <Link className="text-secondary hover:underline" href={pageLink(offset + limit)}>Next</Link> : <span className="text-muted-foreground">Next</span>}
            </div>
          </div>
        ) : null}
      </div>
    </DashboardShell>
  )
}
