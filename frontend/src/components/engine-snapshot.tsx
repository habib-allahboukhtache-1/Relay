import type { EngineSnapshot as EngineSnapshotData } from '@/lib/relay-api'

const entries: { key: keyof EngineSnapshotData; label: string; hint: string }[] = [
  { key: 'queues', label: 'Queues', hint: 'registered' },
  { key: 'jobs', label: 'Jobs', hint: 'all states' },
  { key: 'queued', label: 'Queued', hint: 'awaiting execution' },
  { key: 'running', label: 'Running', hint: 'in progress' },
]

export function EngineSnapshot({ snapshot }: { snapshot: EngineSnapshotData }) {
  return (
    <section aria-labelledby="engine-snapshot" className="rounded-md border border-border bg-surface">
      <header className="flex flex-wrap items-baseline justify-between gap-2 px-4 pb-2 pt-4">
        <h2 id="engine-snapshot" className="text-sm font-semibold">
          Engine snapshot
        </h2>
        <p className="text-xs text-muted-foreground">Live counts from the job engine</p>
      </header>
      <dl className="grid grid-cols-2 gap-px bg-border sm:grid-cols-4">
        {entries.map(({ key, label, hint }) => (
          <div key={key} className="bg-surface px-4 py-3">
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="mt-1 font-mono text-xl tabular-nums">{snapshot[key]}</dd>
            <dd className="text-[11px] text-muted-foreground">{hint}</dd>
          </div>
        ))}
      </dl>
      <footer className="border-t border-border px-4 py-2">
        <p className="text-xs text-muted-foreground">
          Counts come from <span className="font-mono">/api/v1/queues</span> and{' '}
          <span className="font-mono">/api/v1/jobs</span>, not sample data.
        </p>
      </footer>
    </section>
  )
}
