import { AlertTriangle, CheckCircle2, CircleDashed, XCircle } from 'lucide-react'

import type { ControlPlaneState, ReadinessDetail } from '@/lib/relay-api'
import { cn } from '@/lib/utils'

const serviceLabels: Record<string, string> = {
  postgres: 'PostgreSQL',
  redis: 'Redis',
}

const serviceRoles: Record<string, string> = {
  postgres: 'Authoritative job state',
  redis: 'Disposable acceleration',
}

function toneFor(status: string) {
  switch (status) {
    case 'healthy':
      return {
        icon: CheckCircle2,
        iconClass: 'text-success',
        label: 'Operational',
        labelClass: 'text-success',
      }
    case 'unhealthy':
      return {
        icon: XCircle,
        iconClass: 'text-destructive',
        label: 'Unreachable',
        labelClass: 'text-destructive',
      }
    default:
      return {
        icon: CircleDashed,
        iconClass: 'text-muted-foreground',
        label: 'Unknown',
        labelClass: 'text-muted-foreground',
      }
  }
}

function ServiceRow({ name, detail }: { name: string; detail: ReadinessDetail | null }) {
  const status = detail?.status ?? 'unknown'
  const tone = toneFor(status)
  const Icon = tone.icon
  const label = serviceLabels[name] ?? name

  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 border-t border-border py-3 first:border-t-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)_auto]">
      <div className="flex min-w-0 items-center gap-2">
        <Icon size={15} className={cn('shrink-0', tone.iconClass)} aria-hidden="true" />
        <span className="truncate text-sm font-medium">{label}</span>
      </div>
      <span className="hidden text-xs text-muted-foreground sm:block">{serviceRoles[name] ?? 'Dependency'}</span>
      <span className="flex items-center justify-end gap-3">
        <span className="font-mono text-xs text-muted-foreground">
          {detail?.latency_ms != null ? `${detail.latency_ms} ms` : '--'}
        </span>
        <span className={cn('w-24 text-right text-xs font-medium', tone.labelClass)}>{tone.label}</span>
      </span>
      {detail?.error && (
        <p className="col-span-full text-xs text-destructive">{detail.error}</p>
      )}
    </li>
  )
}

export function ServiceStatus({ state }: { state: ControlPlaneState }) {
  if (state.kind === 'unreachable') {
    return (
      <div className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3">
        <p className="flex items-center gap-2 text-sm font-medium text-destructive">
          <AlertTriangle size={15} aria-hidden="true" />
          API unreachable
        </p>
        <p className="mt-1 text-xs text-muted-foreground">{state.message}</p>
      </div>
    )
  }

  const names = Object.keys(state.data.checks)
  const summary = state.kind === 'ready' ? 'All dependencies responding' : 'One or more dependencies failing'
  const summaryTone = state.kind === 'ready' ? 'text-success' : 'text-warning'

  return (
    <section aria-labelledby="service-health" className="rounded-md border border-border bg-surface">
      <header className="flex flex-wrap items-baseline justify-between gap-2 px-4 pb-2 pt-4">
        <h2 id="service-health" className="text-sm font-semibold">
          Service health
        </h2>
        <p className={cn('text-xs font-medium', summaryTone)}>{summary}</p>
      </header>
      <ul className="px-4 pb-2">
        {names.length === 0 ? (
          <li className="border-t border-border py-3 text-sm text-muted-foreground">
            No dependency checks were reported.
          </li>
        ) : (
          names.map((name) => <ServiceRow key={name} name={name} detail={state.data.checks[name]} />)
        )}
      </ul>
      <footer className="border-t border-border px-4 py-2">
        <p className="text-xs text-muted-foreground">
          Live result from <span className="font-mono">GET /health/ready</span>. Refreshes on reload.
        </p>
      </footer>
    </section>
  )
}
