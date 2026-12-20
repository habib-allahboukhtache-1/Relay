import Link from 'next/link'

import { cancelJobAction, retryJobAction } from '@/app/actions'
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
  fetchJob,
  fetchJobAttempts,
  fetchJobLogs,
  fetchQueue,
  fetchWorkers,
  type Assignment,
  type Job,
  type Queue,
  type Worker,
} from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function JobDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ jobId: string }>
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const { jobId } = await params
  const query = await searchParams
  let job: Job | null = null
  let attempts: Assignment[] = []
  let logs: Record<string, unknown>[] = []
  let queue: Queue | null = null
  let workers: Worker[] = []
  let error: string | null = null
  try {
    const [loadedJob, attemptPage, logPage, workerPage] = await Promise.all([
      fetchJob(jobId),
      fetchJobAttempts(jobId),
      fetchJobLogs(jobId),
      fetchWorkers({ limit: 100 }),
    ])
    job = loadedJob
    attempts = attemptPage.items
    logs = logPage.items
    workers = workerPage.items
    queue = await fetchQueue(job.queue_id)
  } catch {
    error = 'This job could not be loaded.'
  }
  const workerNames = new Map(workers.map((worker) => [worker.id, worker.name]))
  const activeAttempt = attempts.find((attempt) => attempt.status === 'ACTIVE')
  const traceIds = Array.from(new Set(logs.map((log) => String(log.trace_id ?? '')).filter(Boolean)))
  const metadata = job?.metadata ?? {}
  const workflowExecutionId = metadata.workflow_execution_id ? String(metadata.workflow_execution_id) : null
  const workflowId = metadata.workflow_id ? String(metadata.workflow_id) : null
  const canCancel = job && !['COMPLETED', 'FAILED', 'CANCELLED'].includes(job.status)
  const canRetry = job && ['FAILED', 'CANCELLED'].includes(job.status)

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap gap-4 text-xs">
          <Link href="/jobs" className="text-secondary hover:underline">Back to jobs</Link>
          {queue ? <Link href={`/queues/${queue.id}`} className="text-secondary hover:underline">Queue: {queue.name}</Link> : null}
          {activeAttempt ? <Link href={`/workers/${activeAttempt.worker_id}`} className="text-secondary hover:underline">Worker: {workerNames.get(activeAttempt.worker_id) ?? activeAttempt.worker_id}</Link> : null}
        </div>
        {query.notice ? <Notice tone="success" message={query.notice} /> : null}
        {query.error ? <Notice tone="error" message={query.error} /> : null}
        {error || !job ? (
          <ErrorState message={error ?? 'Job not found.'} />
        ) : (
          <>
            <PageHeader
              eyebrow="JOB"
              title={job.name}
              description={`${job.task_type} · ${job.id}`}
              actions={
                <div className="flex gap-2">
                  {canCancel ? (
                    <form action={cancelJobAction}>
                      <input type="hidden" name="job_id" value={job.id} />
                      <input type="hidden" name="return_to" value={`/jobs/${job.id}`} />
                      <ConfirmSubmit
                        label="Cancel job"
                        title="Cancel this job?"
                        description="Queued or waiting work is cancelled immediately. A running job receives a cooperative cancellation request and may still finish."
                        confirmLabel="Request cancellation"
                        tone="danger"
                      />
                    </form>
                  ) : null}
                  {canRetry ? (
                    <form action={retryJobAction}>
                      <input type="hidden" name="job_id" value={job.id} />
                      <input type="hidden" name="return_to" value={`/jobs/${job.id}`} />
                      <ConfirmSubmit
                        label="Retry as new job"
                        title="Create a linked retry job?"
                        description="Relay keeps this job immutable and creates a new queued job linked back to it."
                        confirmLabel="Create retry"
                      />
                    </form>
                  ) : null}
                </div>
              }
            />

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard label="Status" value={job.status} tone={job.status === 'FAILED' ? 'danger' : job.status === 'COMPLETED' ? 'primary' : 'default'} />
              <MetricCard label="Attempts" value={String(job.attempt_count)} hint={job.next_retry_at ? `next retry ${job.next_retry_at}` : undefined} />
              <MetricCard label="Priority" value={String(job.priority)} />
              <MetricCard label="Duration" value={job.duration_ms === null ? '--' : `${job.duration_ms} ms`} />
            </div>

            <section className="space-y-2">
              <SectionHeader title="Identity and lifecycle" />
              <div className="grid gap-4 rounded-md border border-border bg-surface p-4 lg:grid-cols-2">
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  {[
                    ['Job ID', job.id],
                    ['Queue ID', job.queue_id],
                    ['External reference', job.external_reference_id ?? '--'],
                    ['Created', job.created_at],
                    ['Started', job.started_at ?? '--'],
                    ['Completed', job.completed_at ?? '--'],
                    ['Cancelled', job.cancelled_at ?? '--'],
                    ['Cancellation requested', job.cancel_requested_at ?? '--'],
                    ['Dependency state', `${job.dependency_condition} / ${job.dependency_state}`],
                    ['Replayed from', job.replayed_from_job_id ?? '--'],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-xs text-muted-foreground">{label}</dt>
                      <dd className="flex items-center gap-2 break-all font-mono text-xs">
                        {value}
                        {value !== '--' ? <CopyText value={String(value)} /> : null}
                      </dd>
                    </div>
                  ))}
                </dl>
                <JsonBlock label="Retry policy" value={job.retry_policy} />
              </div>
              {workflowId || workflowExecutionId ? (
                <div className="rounded-md border border-border bg-surface px-4 py-3 text-sm">
                  <p className="text-xs text-muted-foreground">Related workflow</p>
                  <div className="mt-1 flex flex-wrap gap-4">
                    {workflowId ? <Link className="text-secondary hover:underline" href={`/workflows/${workflowId}`}>Workflow {workflowId}</Link> : null}
                    {workflowExecutionId ? <span className="font-mono text-xs">Execution {workflowExecutionId}</span> : null}
                  </div>
                </div>
              ) : null}
            </section>

            <div className="grid gap-6 lg:grid-cols-2">
              <JsonBlock label="Payload" value={job.payload} />
              <JsonBlock label="Result" value={job.result} />
              <JsonBlock label="Error" value={job.error} />
              <JsonBlock label="Metadata" value={job.metadata} />
            </div>

            <section className="space-y-3">
              <SectionHeader title="Attempt history" description="Assignments are immutable execution records; retries add rows." />
              {attempts.length === 0 ? (
                <EmptyState title="No attempts yet" />
              ) : (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="w-full min-w-[860px] text-left text-sm">
                    <thead className="bg-surface-raised text-xs text-muted-foreground">
                      <tr>{['Attempt', 'Worker', 'Status', 'Claimed', 'Finished', 'Duration', 'Failure', 'Metadata'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr>
                    </thead>
                    <tbody>
                      {attempts.map((attempt) => (
                        <tr key={attempt.id} className="border-t border-border align-top">
                          <td className="px-3 py-2 font-mono">{attempt.attempt_number}</td>
                          <td className="px-3 py-2 text-xs"><Link className="text-secondary hover:underline" href={`/workers/${attempt.worker_id}`}>{workerNames.get(attempt.worker_id) ?? attempt.worker_id.slice(0, 8)}</Link></td>
                          <td className="px-3 py-2"><StatusBadge status={attempt.status} /></td>
                          <td className="px-3 py-2 font-mono text-xs">{attempt.claimed_at}</td>
                          <td className="px-3 py-2 font-mono text-xs">{attempt.finished_at ?? '--'}</td>
                          <td className="px-3 py-2 font-mono text-xs">{attempt.duration_ms === null ? '--' : `${attempt.duration_ms} ms`}</td>
                          <td className="px-3 py-2 text-xs">{attempt.failure_reason ?? '--'}</td>
                          <td className="px-3 py-2"><JsonBlock label="Execution metadata" value={attempt.execution_metadata} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="space-y-3">
              <SectionHeader
                title="Execution logs"
                description="Persistent system and task logs. Trace links open the distributed span view."
                actions={
                  traceIds.length ? (
                    <div className="flex gap-2">
                      {traceIds.map((traceId) => <Link key={traceId} href={`/observability/traces/${traceId}`} className="font-mono text-xs text-secondary hover:underline">{traceId.slice(0, 12)}…</Link>)}
                    </div>
                  ) : undefined
                }
              />
              {logs.length === 0 ? (
                <EmptyState title="No execution logs" />
              ) : (
                <ol className="rounded-md border border-border bg-surface">
                  {logs.map((log) => (
                    <li key={String(log.id)} className="border-t border-border px-4 py-2 first:border-t-0">
                      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                        <span className="font-mono">{String(log.created_at)}</span>
                        <StatusBadge status={String(log.level)} />
                        <span>{String(log.source)}</span>
                        {log.trace_id ? <Link className="font-mono text-secondary hover:underline" href={`/observability/traces/${String(log.trace_id)}`}>{String(log.trace_id).slice(0, 12)}…</Link> : null}
                      </div>
                      <p className="mt-1 text-sm">{String(log.message)}</p>
                      {log.context && Object.keys(log.context as object).length ? <JsonBlock label="Context" value={log.context} /> : null}
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </>
        )}
      </div>
    </DashboardShell>
  )
}
