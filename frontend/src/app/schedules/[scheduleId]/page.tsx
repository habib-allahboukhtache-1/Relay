import Link from 'next/link'

import {
  archiveScheduleAction,
  setScheduleEnabledAction,
  updateScheduleAction,
} from '@/app/actions'
import { DashboardShell } from '@/components/dashboard-shell'
import { ConfirmSubmit } from '@/components/confirm-submit'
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
  fetchNextOccurrences,
  fetchQueue,
  fetchSchedule,
  fetchScheduleExecutions,
  type Queue,
  type Schedule,
  type ScheduleExecution,
} from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function ScheduleDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ scheduleId: string }>
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const { scheduleId } = await params
  const query = await searchParams
  let schedule: Schedule | null = null
  let history: ScheduleExecution[] = []
  let upcoming: string[] = []
  let queue: Queue | null = null
  let error: string | null = null
  try {
    const [loaded, executions, occurrences] = await Promise.all([
      fetchSchedule(scheduleId),
      fetchScheduleExecutions(scheduleId, { limit: 50 }),
      fetchNextOccurrences(scheduleId, 5),
    ])
    schedule = loaded
    history = executions.items
    upcoming = occurrences.occurrences
    queue = await fetchQueue(schedule.queue_id)
  } catch {
    error = 'This schedule could not be loaded.'
  }
  const returnTo = `/schedules/${scheduleId}`

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap gap-4 text-xs">
          <Link href="/schedules" className="text-secondary hover:underline">Back to schedules</Link>
          {queue ? <Link href={`/queues/${queue.id}`} className="text-secondary hover:underline">Queue: {queue.name}</Link> : null}
        </div>
        {query.notice ? <Notice tone="success" message={query.notice} /> : null}
        {query.error ? <Notice tone="error" message={query.error} /> : null}
        {error || !schedule ? (
          <ErrorState message={error ?? 'Schedule not found.'} />
        ) : (
          <>
            <PageHeader
              eyebrow="SCHEDULE"
              title={schedule.name}
              description={`${schedule.kind} · ${schedule.timezone} · ${schedule.task_type}`}
              actions={
                <div className="flex gap-2">
                  <form action={setScheduleEnabledAction}>
                    <input type="hidden" name="schedule_id" value={schedule.id} />
                    <input type="hidden" name="enabled" value={schedule.enabled ? 'false' : 'true'} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">{schedule.enabled ? 'Pause schedule' : 'Resume schedule'}</button>
                  </form>
                  <form action={archiveScheduleAction}>
                    <input type="hidden" name="schedule_id" value={schedule.id} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <ConfirmSubmit
                      label="Archive"
                      title="Archive this schedule?"
                      description="It will stop generating occurrences and disappear from the default list. Execution history is retained."
                      confirmLabel="Archive schedule"
                      tone="danger"
                    />
                  </form>
                </div>
              }
            />

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard label="Status" value={schedule.enabled ? 'ENABLED' : 'DISABLED'} tone={schedule.enabled ? 'primary' : 'warning'} />
              <MetricCard label="Execution count" value={String(schedule.execution_count)} />
              <MetricCard label="Next run" value={schedule.next_run_at} />
              <MetricCard label="Last run" value={schedule.last_run_at ?? '--'} />
            </div>

            <section className="grid gap-4 rounded-md border border-border bg-surface p-4 lg:grid-cols-2">
              <dl className="grid grid-cols-2 gap-3 text-sm">
                {[
                  ['Schedule ID', schedule.id],
                  ['Queue ID', schedule.queue_id],
                  ['Kind', schedule.kind],
                  ['Expression', schedule.kind === 'CRON' ? schedule.cron_expression ?? '--' : `${schedule.interval_seconds}s`],
                  ['Timezone', schedule.timezone],
                  ['Misfire policy', schedule.misfire_policy],
                  ['Catch-up limit', String(schedule.catch_up_limit)],
                  ['Created', schedule.created_at],
                ].map(([label, value]) => (
                  <div key={label}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="break-all font-mono text-xs">{value}</dd></div>
                ))}
              </dl>
              <JsonBlock label="Job payload" value={schedule} />
            </section>

            <section className="space-y-3">
              <SectionHeader title="Edit schedule" description="Only the fields you fill are sent. Cron and interval changes recompute the next occurrence." />
              <form action={updateScheduleAction} className="grid gap-3 rounded-md border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-3">
                <input type="hidden" name="schedule_id" value={schedule.id} />
                <input type="hidden" name="return_to" value={returnTo} />
                <label className="space-y-1 text-xs text-muted-foreground">Name<input name="name" defaultValue={schedule.name} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" /></label>
                <label className="space-y-1 text-xs text-muted-foreground">Timezone<input name="timezone" defaultValue={schedule.timezone} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" /></label>
                <label className="space-y-1 text-xs text-muted-foreground">Misfire<select name="misfire_policy" defaultValue={schedule.misfire_policy} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"><option>SKIP</option><option>RUN_ONCE</option><option>CATCH_UP</option></select></label>
                <label className="space-y-1 text-xs text-muted-foreground">Cron expression<input name="cron_expression" defaultValue={schedule.cron_expression ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" /></label>
                <label className="space-y-1 text-xs text-muted-foreground">Interval seconds<input name="interval_seconds" type="number" min={1} defaultValue={schedule.interval_seconds ?? ''} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" /></label>
                <div className="flex items-end"><button type="submit" className="rounded-sm bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground">Save changes</button></div>
              </form>
            </section>

            <div className="grid gap-6 lg:grid-cols-2">
              <section className="space-y-2">
                <SectionHeader title="Upcoming occurrences" description="Computed in the schedule timezone and returned as UTC." />
                {upcoming.length === 0 ? <EmptyState title="No upcoming occurrences" /> : (
                  <ol className="rounded-md border border-border bg-surface">
                    {upcoming.map((occurrence) => <li key={occurrence} className="border-t border-border px-4 py-2 font-mono text-xs first:border-t-0">{occurrence}</li>)}
                  </ol>
                )}
              </section>
              <section className="space-y-2">
                <SectionHeader title="Execution history" description="Unique occurrence records, including misfires and skipped runs." />
                {history.length === 0 ? <EmptyState title="No occurrences processed yet" /> : (
                  <div className="overflow-x-auto rounded-md border border-border">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Occurrence', 'Status', 'Job', 'Misfired', 'Missed'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                      <tbody>
                        {history.map((item) => (
                          <tr key={item.id} className="border-t border-border">
                            <td className="px-3 py-2 font-mono text-xs">{item.occurrence_at}</td>
                            <td className="px-3 py-2"><StatusBadge status={item.status} /></td>
                            <td className="px-3 py-2 font-mono text-xs">{item.job_id ? <Link className="text-secondary hover:underline" href={`/jobs/${item.job_id}`}>{item.job_id.slice(0, 8)}…</Link> : '--'}</td>
                            <td className="px-3 py-2 text-xs">{item.misfired ? 'yes' : 'no'}</td>
                            <td className="px-3 py-2 font-mono text-xs">{item.missed_count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </DashboardShell>
  )
}
