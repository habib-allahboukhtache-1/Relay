import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { fetchTrace, type TraceDetail, type TraceSpan } from '@/lib/observability-api'
import { cn } from '@/lib/utils'

export const dynamic = 'force-dynamic'

function depthOf(span: TraceSpan, byId: Map<string, TraceSpan>, seen = new Set<string>()): number {
  if (!span.parent_span_id || seen.has(span.span_id)) return 0
  const parent = byId.get(span.parent_span_id)
  if (!parent) return 0
  seen.add(span.span_id)
  return 1 + depthOf(parent, byId, seen)
}

export default async function TraceDetailPage({
  params,
}: {
  params: Promise<{ traceId: string }>
}) {
  const { traceId } = await params
  let trace: TraceDetail | null = null
  let error: string | null = null
  try {
    trace = await fetchTrace(traceId)
  } catch {
    error = 'This trace could not be loaded.'
  }

  if (error || !trace) {
    return (
      <DashboardShell>
        <div className="mx-auto max-w-5xl space-y-4">
          <Link href="/observability" className="text-xs text-secondary hover:underline">Back to observability</Link>
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">{error ?? 'Trace not found.'}</div>
        </div>
      </DashboardShell>
    )
  }

  const byId = new Map(trace.spans.map((span) => [span.span_id, span]))
  const maxDuration = Math.max(1, ...trace.spans.map((span) => span.duration_ms))
  const root = trace.spans.find((span) => !span.parent_span_id) ?? trace.spans[0]

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="space-y-2">
          <Link href="/observability" className="text-xs text-secondary hover:underline">Back to observability</Link>
          <p className="font-mono text-xs text-primary">TRACE / {trace.trace_id}</p>
          <h1 className="text-2xl font-semibold tracking-tight">{root.name}</h1>
          <p className="text-sm text-muted-foreground">
            {trace.spans.length} spans · root service {root.service} · started {root.start_time}
          </p>
        </header>

        <ol className="rounded-md border border-border bg-surface">
          {trace.spans.map((span) => {
            const depth = depthOf(span, byId)
            return (
              <li key={span.id} className="border-t border-border px-4 py-3 first:border-t-0" style={{ paddingLeft: `${16 + depth * 20}px` }}>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">
                      {span.name}
                      {span.status === 'ERROR' ? <span className="ml-2 text-xs text-destructive">ERROR</span> : null}
                    </p>
                    <p className="font-mono text-[11px] text-muted-foreground">
                      {span.service}{span.component ? ` / ${span.component}` : ''} · {span.kind} · span {span.span_id}
                      {span.parent_span_id ? ` · parent ${span.parent_span_id}` : ''}
                    </p>
                  </div>
                  <span className="font-mono text-xs">{span.duration_ms} ms</span>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-raised">
                  <div
                    className={cn('h-full rounded-full', span.status === 'ERROR' ? 'bg-destructive' : 'bg-primary')}
                    style={{ width: `${Math.max(2, (span.duration_ms / maxDuration) * 100)}%` }}
                  />
                </div>
                {Object.keys(span.attributes).length > 0 ? (
                  <details className="mt-2">
                    <summary className="cursor-pointer text-[11px] text-muted-foreground">Attributes</summary>
                    <pre className="mt-1 overflow-x-auto rounded bg-background p-2 font-mono text-[11px] text-muted-foreground">{JSON.stringify(span.attributes, null, 2)}</pre>
                  </details>
                ) : null}
              </li>
            )
          })}
        </ol>
      </div>
    </DashboardShell>
  )
}
