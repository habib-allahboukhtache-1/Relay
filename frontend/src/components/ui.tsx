import Link from 'next/link'

import { cn } from '@/lib/utils'

const STATUS_TONES: Record<string, string> = {
  COMPLETED: 'border-primary/40 text-primary',
  ONLINE: 'border-primary/40 text-primary',
  ACTIVE: 'border-primary/40 text-primary',
  HEALTHY: 'border-primary/40 text-primary',
  QUEUED: 'border-secondary/40 text-secondary',
  RUNNING: 'border-secondary/40 text-secondary',
  BUSY: 'border-secondary/40 text-secondary',
  SCHEDULED: 'border-secondary/40 text-secondary',
  PENDING: 'border-border text-muted-foreground',
  PAUSED: 'border-warning/50 text-warning',
  DRAINING: 'border-warning/50 text-warning',
  UNHEALTHY: 'border-warning/50 text-warning',
  RETRY_WAIT: 'border-warning/50 text-warning',
  DEGRADED: 'border-warning/50 text-warning',
  SKIPPED: 'border-warning/50 text-warning',
  FAILED: 'border-destructive/50 text-destructive',
  OFFLINE: 'border-destructive/50 text-destructive',
  UNREACHABLE: 'border-destructive/50 text-destructive',
  CANCELLED: 'border-border text-muted-foreground',
  EXPIRED: 'border-border text-muted-foreground',
  TIMED_OUT: 'border-destructive/50 text-destructive',
  RESOLVED: 'border-border text-muted-foreground',
  FIRING: 'border-destructive/50 text-destructive',
  DELIVERED: 'border-primary/40 text-primary',
}

export function StatusBadge({ status, className }: { status: string | null; className?: string }) {
  const label = status ?? 'UNKNOWN'
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border bg-surface-raised/50 px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.08em]',
        STATUS_TONES[label] ?? 'border-border text-muted-foreground',
        className,
      )}
    >
      <span aria-hidden="true" className="signal-dot h-1.5 w-1.5 rounded-full bg-current" />
      {label}
    </span>
  )
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string
  title: string
  description?: string
  actions?: React.ReactNode
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div className="space-y-2">
        {eyebrow ? (
          <p className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.18em] text-primary">
            <span aria-hidden="true" className="signal-dot h-1.5 w-1.5 rounded-full bg-primary" />
            {eyebrow}
          </p>
        ) : null}
        <h1 className="text-3xl font-semibold tracking-[-0.045em] md:text-[2.15rem]">{title}</h1>
        {description ? (
          <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  )
}

export function MetricCard({
  label,
  value,
  hint,
  tone = 'default',
}: {
  label: string
  value: string
  hint?: string
  tone?: 'default' | 'primary' | 'warning' | 'danger'
}) {
  const toneClass =
    tone === 'primary'
      ? 'text-primary'
      : tone === 'warning'
        ? 'text-warning'
        : tone === 'danger'
          ? 'text-destructive'
          : 'text-foreground'
  return (
    <div className="glass-card rounded-lg px-4 py-3.5">
      <p className="technical-label">{label}</p>
      <p className={cn('mt-2 font-mono text-2xl tabular-nums tracking-tight', toneClass)}>{value}</p>
      {hint ? <p className="mt-0.5 text-[11px] text-muted-foreground">{hint}</p> : null}
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: React.ReactNode
}) {
  return (
    <div className="rounded-lg border border-dashed border-border bg-surface/35 px-4 py-8 text-center text-sm text-muted-foreground backdrop-blur-sm">
      <p className="font-medium text-foreground">{title}</p>
      {description ? <p className="mx-auto mt-1 max-w-lg text-xs">{description}</p> : null}
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </div>
  )
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive backdrop-blur-sm"
    >
      {message}
    </div>
  )
}

export function Notice({ message, tone }: { message: string; tone: 'success' | 'error' }) {
  return (
    <div
      role="status"
      className={cn(
        'rounded-lg border px-4 py-2.5 text-sm backdrop-blur-sm',
        tone === 'success'
          ? 'border-primary/40 bg-primary/10 text-primary'
          : 'border-destructive/40 bg-destructive/10 text-destructive',
      )}
    >
      {message}
    </div>
  )
}

export function SectionHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: string
  actions?: React.ReactNode
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-2">
      <div>
        <h2 className="text-lg font-semibold tracking-[-0.02em]">{title}</h2>
        {description ? <p className="mt-1 text-xs text-muted-foreground">{description}</p> : null}
      </div>
      {actions}
    </div>
  )
}

export function Pagination({
  basePath,
  params,
  limit,
  offset,
  total,
}: {
  basePath: string
  params: Record<string, string | undefined>
  limit: number
  offset: number
  total: number
}) {
  const link = (nextOffset: number) => {
    const query = new URLSearchParams()
    for (const [key, value] of Object.entries(params)) {
      if (value) query.set(key, value)
    }
    query.set('limit', String(limit))
    query.set('offset', String(Math.max(0, nextOffset)))
    return `${basePath}?${query.toString()}`
  }
  const page = Math.floor(offset / limit) + 1
  const pages = Math.max(1, Math.ceil(total / limit))
  return (
    <nav
      aria-label="Pagination"
      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface/40 px-3 py-2 text-sm backdrop-blur-sm"
    >
      <span className="font-mono text-[11px] text-muted-foreground">
        {total} records · page {page} of {pages}
      </span>
      <span className="flex items-center gap-3">
        {offset > 0 ? (
          <Link className="text-secondary hover:underline" href={link(offset - limit)}>
            Previous
          </Link>
        ) : (
          <span className="text-muted-foreground">Previous</span>
        )}
        {offset + limit < total ? (
          <Link className="text-secondary hover:underline" href={link(offset + limit)}>
            Next
          </Link>
        ) : (
          <span className="text-muted-foreground">Next</span>
        )}
      </span>
    </nav>
  )
}

export function JsonBlock({ value, label }: { value: unknown; label: string }) {
  return (
    <div className="space-y-1">
      <p className="technical-label">{label}</p>
      <pre className="max-h-72 overflow-auto rounded-lg border border-border bg-background/60 p-3 font-mono text-[11px] leading-relaxed backdrop-blur-sm">
        {value === null || value === undefined ? 'null' : JSON.stringify(value, null, 2)}
      </pre>
    </div>
  )
}
