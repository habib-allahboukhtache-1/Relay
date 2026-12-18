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
        'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium',
        STATUS_TONES[label] ?? 'border-border text-muted-foreground',
        className,
      )}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-current" />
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
        {eyebrow ? <p className="font-mono text-xs text-primary">{eyebrow}</p> : null}
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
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
    <div className="rounded-md border border-border bg-surface px-4 py-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={cn('mt-1 font-mono text-xl tabular-nums', toneClass)}>{value}</p>
      {hint ? <p className="text-[11px] text-muted-foreground">{hint}</p> : null}
    </div>
  )
}

export function EmptyState({ title, description }: { title: string; description?: string }) {
  return (
    <div className="rounded-md border border-dashed border-border px-4 py-6 text-sm text-muted-foreground">
      <p className="font-medium text-foreground">{title}</p>
      {description ? <p className="mt-1 text-xs">{description}</p> : null}
    </div>
  )
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
      {message}
    </div>
  )
}

export function Notice({ message, tone }: { message: string; tone: 'success' | 'error' }) {
  return (
    <div
      role="status"
      className={cn(
        'rounded-md border px-4 py-2 text-sm',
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
        <h2 className="text-base font-semibold">{title}</h2>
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
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3 text-sm">
      <span className="text-xs text-muted-foreground">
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
      <p className="text-xs text-muted-foreground">{label}</p>
      <pre className="max-h-72 overflow-auto rounded-md border border-border bg-background p-3 font-mono text-[11px] leading-relaxed">
        {value === null || value === undefined ? 'null' : JSON.stringify(value, null, 2)}
      </pre>
    </div>
  )
}
