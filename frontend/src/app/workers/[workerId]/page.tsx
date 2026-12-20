import Link from 'next/link'

import { drainWorkerAction, resumeWorkerAction } from '@/app/actions'
import { DashboardShell } from '@/components/dashboard-shell'
import { ConfirmSubmit } from '@/components/confirm-submit'
import { CopyText } from '@/components/copy-text'
import {
  EmptyState,
  ErrorState,
  JsonBlock,
  MetricCard,
  Notice,
  PageHeader,
  SectionHeader,
  StatusBadge,
} from '@/components/ui'
import {
  fetchWorker,
  fetchWorkerAssignments,
  type Assignment,
  type Worker,
} from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function WorkerDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ workerId: string }>
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const { workerId } = await params
  const query = await searchParams
  let worker: Worker | null = null
  let assignments: Assignment[] = []
  let error: string | null = null
  try {
    const [loadedWorker, assignmentPage] = await Promise.all([
      fetchWorker(workerId),
      fetchWorkerAssignments(workerId),
    ])
    worker = loadedWorker
    assignments = assignmentPage.items
  } catch {
    error = 'This worker could not be loaded.'
  }
  const failures = assignments.filter((item) => ['FAILED', 'EXPIRED', 'TIMED_OUT'].includes(item.status))
  const completed = assignments.filter((item) => item.status === 'COMPLETED')
  const active = assignments.filter((item) => item.status === 'ACTIVE')

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <Link href="/workers" className="text-xs text-secondary hover:underline">Back to workers</Link>
        {query.notice ? <Notice tone="success" message={query.notice} /> : null}
        {query.error ? <Notice tone="error" message={query.error} /> : null}
        {error || !worker ? (
          <ErrorState message={error ?? 'Worker not found.'} />
        ) : (
          <>
            <PageHeader
              eyebrow="WORKER"
              title={worker.name}
              description={`${worker.hostname} · relay-worker ${worker.version}`}
              actions={
                <form action={worker.status === 'DRAINING' ? resumeWorkerAction : drainWorkerAction}>
                  <input type="hidden" name="worker_id" value={worker.id} />
                  <input type="hidden" name="return_to" value={`/workers/${worker.id}`} />
                  {worker.status === 'DRAINING' ? (
                    <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Resume worker</button>
                  ) : (
                    <ConfirmSubmit
                      label="Drain worker"
                      title="Drain this worker?"
                      description="It stops claiming new jobs and finishes current work before deregistration."
                      confirmLabel="Drain"
                    />
                  )}
                </form>
              }
            />

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard label="Status" value={worker.status} tone={worker.status === 'OFFLINE' ? 'danger' : worker.status === 'DRAINING' || worker.status === 'UNHEALTHY' ? 'warning' : 'primary'} />
              <MetricCard label="Active / capacity" value={`${worker.active_jobs} / ${worker.max_concurrency}`} hint={`${worker.available_capacity} slots available`} />
              <MetricCard label="Queues" value={String(worker.supported_queues.length)} hint={worker.supported_queues.join(', ')} />
              <MetricCard label="Assignments" value={String(assignments.length)} hint={`${active.length} active`} />
            </div>

            <section className="grid gap-4 rounded-md border border-border bg-surface p-4 lg:grid-cols-2">
              <dl className="grid grid-cols-2 gap-3 text-sm">
                {[
                  ['Worker ID', worker.id],
                  ['Hostname', worker.hostname],
                  ['Status', worker.status],
                  ['Draining requested', String(worker.draining_requested)],
                  ['Registered', worker.registered_at],
                  ['Last heartbeat', worker.last_heartbeat_at ?? '--'],
                  ['Last activity', worker.last_activity_at ?? '--'],
                  ['Deregistered', worker.deregistered_at ?? '--'],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-xs text-muted-foreground">{label}</dt>
                    <dd className="flex items-center gap-2 break-all font-mono text-xs">{value}{value !== '--' ? <CopyText value={String(value)} /> : null}</dd>
                  </div>
                ))}
              </dl>
              <JsonBlock label="Worker metadata" value={worker.metadata} />
            </section>

            <section className="space-y-3">
              <SectionHeader title="Assignments" description="All recorded attempts for this worker, newest first." />
              {assignments.length === 0 ? (
                <EmptyState title="No assignments recorded" />
              ) : (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="w-full min-w-[860px] text-left text-sm">
                    <thead className="bg-surface-raised text-xs text-muted-foreground">
                      <tr>{['Job', 'Attempt', 'Status', 'Claimed', 'Finished', 'Duration', 'Failure', 'Category'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr>
                    </thead>
                    <tbody>
                      {assignments.map((assignment) => (
                        <tr key={assignment.id} className="border-t border-border">
                          <td className="px-3 py-2"><Link className="font-mono text-xs text-secondary hover:underline" href={`/jobs/${assignment.job_id}`}>{assignment.job_id.slice(0, 8)}…</Link></td>
                          <td className="px-3 py-2 font-mono">{assignment.attempt_number}</td>
                          <td className="px-3 py-2"><StatusBadge status={assignment.status} /></td>
                          <td className="px-3 py-2 font-mono text-xs">{assignment.claimed_at}</td>
                          <td className="px-3 py-2 font-mono text-xs">{assignment.finished_at ?? '--'}</td>
                          <td className="px-3 py-2 font-mono text-xs">{assignment.duration_ms === null ? '--' : `${assignment.duration_ms} ms`}</td>
                          <td className="px-3 py-2 text-xs">{assignment.failure_reason ?? '--'}</td>
                          <td className="px-3 py-2 text-xs">{assignment.error_category ?? '--'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <div className="grid gap-6 lg:grid-cols-2">
              <section className="space-y-2">
                <SectionHeader title="Recent failures" />
                {failures.length === 0 ? <EmptyState title="No failure assignments" /> : (
                  <ul className="rounded-md border border-border bg-surface text-sm">
                    {failures.slice(0, 5).map((item) => (
                      <li key={item.id} className="flex items-center justify-between gap-3 border-t border-border px-4 py-2 first:border-t-0">
                        <Link href={`/jobs/${item.job_id}`} className="font-mono text-xs text-secondary hover:underline">{item.job_id.slice(0, 8)}…</Link>
                        <span className="text-xs text-destructive">{item.failure_reason ?? item.status}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <section className="space-y-2">
                <SectionHeader title="Recent completions" />
                {completed.length === 0 ? <EmptyState title="No completed assignments" /> : (
                  <ul className="rounded-md border border-border bg-surface text-sm">
                    {completed.slice(0, 5).map((item) => (
                      <li key={item.id} className="flex items-center justify-between gap-3 border-t border-border px-4 py-2 first:border-t-0">
                        <Link href={`/jobs/${item.job_id}`} className="font-mono text-xs text-secondary hover:underline">{item.job_id.slice(0, 8)}…</Link>
                        <span className="text-xs text-muted-foreground">{item.duration_ms ?? 0} ms</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </DashboardShell>
  )
}
