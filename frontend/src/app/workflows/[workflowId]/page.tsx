import Link from 'next/link'

import {
  activateWorkflowAction,
  cancelWorkflowAction,
  createWorkflowVersionAction,
  pauseWorkflowAction,
  resumeWorkflowAction,
  startWorkflowAction,
} from '@/app/actions'
import { DashboardShell } from '@/components/dashboard-shell'
import { ConfirmSubmit } from '@/components/confirm-submit'
import { EmptyState, ErrorState, Notice, StatusBadge } from '@/components/ui'
import { WorkflowGraph } from '@/components/workflow-graph'
import {
  fetchExecutionDetail,
  fetchWorkflow,
  fetchWorkflowExecutions,
  fetchWorkflowGraph,
  fetchWorkflowVersion,
  type Workflow,
  type WorkflowExecution,
  type WorkflowExecutionDetail,
  type WorkflowGraph as WorkflowGraphData,
  type WorkflowVersion,
} from '@/lib/workflows-api'

export const dynamic = 'force-dynamic'

export default async function WorkflowDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ workflowId: string }>
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const { workflowId } = await params
  const query = await searchParams
  let workflow: Workflow | null = null
  let execution: WorkflowExecution | null = null
  let graph: WorkflowGraphData | null = null
  let version: WorkflowVersion | null = null
  let detail: WorkflowExecutionDetail | null = null
  let executions: WorkflowExecution[] = []
  let error: string | null = null

  try {
    workflow = await fetchWorkflow(workflowId)
    const [executionPage, loadedVersion] = await Promise.all([
      fetchWorkflowExecutions(workflowId),
      fetchWorkflowVersion(workflowId, workflow.latest_version),
    ])
    version = loadedVersion
    executions = executionPage.items
    execution = executions[0] ?? null
    ;[graph, detail] = await Promise.all([
      fetchWorkflowGraph(workflowId, execution?.id),
      execution ? fetchExecutionDetail(execution.id) : Promise.resolve(null),
    ])
  } catch {
    error = 'This workflow could not be loaded from the Relay API.'
  }

  const returnTo = `/workflows/${workflowId}`
  const canActivate =
    workflow && ['DRAFT', 'COMPLETED', 'FAILED', 'CANCELLED'].includes(workflow.status)
  const canStart = workflow?.status === 'ACTIVE'
  const canPause = workflow?.status === 'RUNNING'
  const canResume = workflow?.status === 'PAUSED'
  const canCancel = workflow && ['RUNNING', 'PAUSED'].includes(workflow.status)

  return (
    <DashboardShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <Link href="/workflows" className="text-xs text-secondary hover:underline">
            Back to workflows
          </Link>
        </div>
        {query.notice ? <Notice tone="success" message={query.notice} /> : null}
        {query.error ? <Notice tone="error" message={query.error} /> : null}

        {error || !workflow || !graph || !version ? (
          <ErrorState message={error ?? 'The workflow was not found.'} />
        ) : (
          <>
            <header className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1">
                <p className="font-mono text-xs text-primary">WORKFLOW / v{graph.version}</p>
                <h1 className="text-2xl font-semibold tracking-tight">{workflow.name}</h1>
                <p className="max-w-2xl text-sm text-muted-foreground">
                  {workflow.description ?? 'No description'}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {canActivate ? (
                  <form action={activateWorkflowAction}>
                    <input type="hidden" name="workflow_id" value={workflow.id} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Activate</button>
                  </form>
                ) : null}
                {canStart ? (
                  <form action={startWorkflowAction}>
                    <input type="hidden" name="workflow_id" value={workflow.id} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <button type="submit" className="rounded-sm bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground">Start execution</button>
                  </form>
                ) : null}
                {canPause ? (
                  <form action={pauseWorkflowAction}>
                    <input type="hidden" name="workflow_id" value={workflow.id} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Pause</button>
                  </form>
                ) : null}
                {canResume ? (
                  <form action={resumeWorkflowAction}>
                    <input type="hidden" name="workflow_id" value={workflow.id} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <button type="submit" className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm hover:border-primary/50">Resume</button>
                  </form>
                ) : null}
                {canCancel ? (
                  <form action={cancelWorkflowAction}>
                    <input type="hidden" name="workflow_id" value={workflow.id} />
                    <input type="hidden" name="return_to" value={returnTo} />
                    <ConfirmSubmit
                      label="Cancel workflow"
                      title="Cancel this workflow execution?"
                      description="Unscheduled steps are cancelled and active jobs receive a cooperative cancellation request. Running handler code may not stop immediately."
                      confirmLabel="Cancel workflow"
                      tone="danger"
                    />
                  </form>
                ) : null}
              </div>
            </header>

            <dl className="grid grid-cols-2 gap-3 rounded-md border border-border bg-surface p-4 text-xs sm:grid-cols-4">
              <div><dt className="text-muted-foreground">Definition status</dt><dd className="mt-1"><StatusBadge status={workflow.status} /></dd></div>
              <div><dt className="text-muted-foreground">Strategy</dt><dd className="mt-1 font-medium">{workflow.failure_strategy}</dd></div>
              <div><dt className="text-muted-foreground">Latest execution</dt><dd className="mt-1"><StatusBadge status={execution?.status ?? null} /></dd></div>
              <div><dt className="text-muted-foreground">Version</dt><dd className="mt-1 font-mono">v{workflow.latest_version}</dd></div>
            </dl>

            <WorkflowGraph graph={graph} />

            <section className="space-y-3">
              <h2 className="text-sm font-semibold">Latest execution steps</h2>
              {!detail ? (
                <EmptyState title="No execution yet" description="Activate the workflow and start an execution to inspect step state." />
              ) : (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="w-full min-w-[760px] text-left text-sm">
                    <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Step', 'Task', 'Status', 'Job', 'Condition', 'Started', 'Completed'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                    <tbody>
                      {detail.steps.map((step) => (
                        <tr key={step.id} className="border-t border-border align-top">
                          <td className="px-3 py-2"><p className="font-medium">{step.name}</p><p className="font-mono text-xs text-muted-foreground">{step.step_id}</p></td>
                          <td className="px-3 py-2 font-mono text-xs">{step.task_type}</td>
                          <td className="px-3 py-2"><StatusBadge status={step.status} /></td>
                          <td className="px-3 py-2 font-mono text-xs">{step.job_id ? <Link className="text-secondary hover:underline" href={`/jobs/${step.job_id}`}>{step.job_id.slice(0, 8)}…</Link> : '--'}</td>
                          <td className="px-3 py-2 text-xs">{step.condition_result === null ? '--' : step.condition_result ? 'true' : 'false'}</td>
                          <td className="px-3 py-2 font-mono text-xs">{step.started_at ?? '--'}</td>
                          <td className="px-3 py-2 font-mono text-xs">{step.completed_at ?? '--'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="space-y-3">
              <h2 className="text-sm font-semibold">Execution history</h2>
              {executions.length === 0 ? (
                <EmptyState title="No executions" />
              ) : (
                <ul className="rounded-md border border-border bg-surface">
                  {executions.map((item) => (
                    <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-2 text-sm first:border-t-0">
                      <span className="font-mono text-xs">{item.id.slice(0, 12)}…</span>
                      <StatusBadge status={item.status} />
                      <span className="text-xs text-muted-foreground">v{item.version_number}</span>
                      <span className="font-mono text-xs text-muted-foreground">{item.started_at ?? '--'}</span>
                      <span className="font-mono text-xs text-muted-foreground">{item.completed_at ?? '--'}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="space-y-3">
              <h2 className="text-sm font-semibold">Definition editor</h2>
              <p className="text-xs text-muted-foreground">
                Saving creates an immutable new version. Invalid JSON, unknown dependencies, cycles,
                and invalid queues are rejected by the API.
              </p>
              <form action={createWorkflowVersionAction} className="space-y-2">
                <input type="hidden" name="workflow_id" value={workflow.id} />
                <input type="hidden" name="return_to" value={returnTo} />
                <textarea
                  name="definition"
                  defaultValue={JSON.stringify(version.definition, null, 2)}
                  rows={18}
                  spellCheck={false}
                  className="w-full rounded-md border border-border bg-background p-3 font-mono text-[11px] leading-relaxed"
                />
                <button type="submit" className="rounded-sm bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground">Save new version</button>
              </form>
            </section>

            <section className="rounded-md border border-border bg-surface p-4">
              <h2 className="text-sm font-semibold">Execution notes</h2>
              <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
                {execution
                  ? `Showing execution ${execution.id} started ${execution.started_at ?? 'not yet'}. Node badges reflect its real step states.`
                  : 'No execution exists yet. Node badges are unset; the graph shows the versioned definition only.'}
              </p>
              {execution?.error ? <p className="mt-2 font-mono text-xs text-destructive">{JSON.stringify(execution.error)}</p> : null}
            </section>
          </>
        )}
      </div>
    </DashboardShell>
  )
}
