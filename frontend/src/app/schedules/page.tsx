import Link from 'next/link'

import { createScheduleAction, setScheduleEnabledAction } from '@/app/actions'
import { DashboardShell } from '@/components/dashboard-shell'
import { EmptyState, ErrorState, Notice, PageHeader, Pagination, StatusBadge } from '@/components/ui'
import { fetchQueues, fetchSchedules, type Queue, type Schedule } from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function SchedulesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const params = await searchParams
  const limit = 20
  const offset = Math.max(0, Number(params.offset ?? 0))
  let page: Awaited<ReturnType<typeof fetchSchedules>> | null = null
  let queues: Queue[] = []
  let error: string | null = null
  try {
    const [schedulePage, queuePage] = await Promise.all([
      fetchSchedules({ limit, offset }),
      fetchQueues({ limit: 100 }),
    ])
    page = schedulePage
    queues = queuePage.items
  } catch {
    error = 'Schedules could not be loaded.'
  }
  const queueNames = new Map(queues.map((queue) => [queue.id, queue.name]))

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <PageHeader
          eyebrow="ENGINE / SCHEDULES"
          title="Schedules"
          description="Recurring interval and cron definitions. Each occurrence materializes an ordinary Relay job."
        />
        {params.notice ? <Notice tone="success" message={params.notice} /> : null}
        {params.error ? <Notice tone="error" message={params.error} /> : null}

        <form action={createScheduleAction} className="grid gap-3 rounded-md border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
          <input type="hidden" name="return_to" value="/schedules" />
          <label className="space-y-1 text-xs text-muted-foreground">Name<input name="name" required maxLength={100} className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" /></label>
          <label className="space-y-1 text-xs text-muted-foreground">Queue<select name="queue_id" required className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground">{queues.map((queue) => <option key={queue.id} value={queue.id}>{queue.name}</option>)}</select></label>
          <label className="space-y-1 text-xs text-muted-foreground">Task type<input name="task_type" required defaultValue="examples.echo" className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" /></label>
          <label className="space-y-1 text-xs text-muted-foreground">Kind<select name="kind" defaultValue="CRON" className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"><option value="CRON">CRON</option><option value="INTERVAL">INTERVAL</option></select></label>
          <label className="space-y-1 text-xs text-muted-foreground">Cron expression<input name="cron_expression" placeholder="0 8 * * *" className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" /></label>
          <label className="space-y-1 text-xs text-muted-foreground">Interval seconds<input name="interval_seconds" type="number" min={1} placeholder="60" className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground" /></label>
          <label className="space-y-1 text-xs text-muted-foreground">Timezone<input name="timezone" defaultValue="UTC" className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 font-mono text-sm text-foreground" /></label>
          <label className="space-y-1 text-xs text-muted-foreground">Misfire policy<select name="misfire_policy" defaultValue="RUN_ONCE" className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"><option>SKIP</option><option>RUN_ONCE</option><option>CATCH_UP</option></select></label>
          <div className="sm:col-span-2 lg:col-span-4"><button type="submit" className="rounded-sm bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground">Create schedule</button></div>
        </form>

        {error ? (
          <ErrorState message={error} />
        ) : !page || page.items.length === 0 ? (
          <EmptyState title="No schedules yet" description="Create one with the form above." />
        ) : (
          <div className="space-y-3">
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[900px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground">
                  <tr>{['Schedule', 'Task', 'Queue', 'Expression', 'Timezone', 'Next run', 'Status', 'Misfire', 'Actions'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr>
                </thead>
                <tbody>
                  {page.items.map((schedule: Schedule) => (
                    <tr key={schedule.id} className="border-t border-border">
                      <td className="px-3 py-2"><Link href={`/schedules/${schedule.id}`} className="font-medium text-secondary hover:underline">{schedule.name}</Link></td>
                      <td className="px-3 py-2 font-mono text-xs">{schedule.task_type}</td>
                      <td className="px-3 py-2 text-xs">{queueNames.get(schedule.queue_id) ?? schedule.queue_id.slice(0, 8)}</td>
                      <td className="px-3 py-2 font-mono text-xs">{schedule.kind === 'CRON' ? schedule.cron_expression : `${schedule.interval_seconds}s`}</td>
                      <td className="px-3 py-2 font-mono text-xs">{schedule.timezone}</td>
                      <td className="px-3 py-2 font-mono text-xs">{schedule.next_run_at}</td>
                      <td className="px-3 py-2"><StatusBadge status={schedule.enabled ? 'ACTIVE' : 'PAUSED'} /></td>
                      <td className="px-3 py-2 text-xs">{schedule.misfire_policy}</td>
                      <td className="px-3 py-2">
                        <form action={setScheduleEnabledAction}>
                          <input type="hidden" name="schedule_id" value={schedule.id} />
                          <input type="hidden" name="enabled" value={schedule.enabled ? 'false' : 'true'} />
                          <input type="hidden" name="return_to" value="/schedules" />
                          <button type="submit" className="text-xs text-secondary hover:underline">{schedule.enabled ? 'Pause' : 'Resume'}</button>
                        </form>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination basePath="/schedules" params={{}} limit={limit} offset={offset} total={page.total} />
          </div>
        )}
      </div>
    </DashboardShell>
  )
}
