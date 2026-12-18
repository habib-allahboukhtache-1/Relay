import Link from 'next/link'

import { AppShell } from '@/components/app-shell'
import { WorkflowGraph } from '@/components/workflow-graph'
import {
  fetchWorkflow,
  fetchWorkflowExecutions,
  fetchWorkflowGraph,
  type Workflow,
  type WorkflowExecution,
  type WorkflowGraph as WorkflowGraphData,
} from '@/lib/workflows-api'

export const dynamic = 'force-dynamic'

export default async function WorkflowDetailPage({
  params,
}: {
  params: Promise<{ workflowId: string }>
}) {
  const { workflowId } = await params
  let workflow: Workflow | null = null
  let execution: WorkflowExecution | null = null
  let graph: WorkflowGraphData | null = null
  let error: string | null = null

  try {
    workflow = await fetchWorkflow(workflowId)
    const executions = await fetchWorkflowExecutions(workflowId)
    execution = executions.items[0] ?? null
    graph = await fetchWorkflowGraph(workflowId, execution?.id)
  } catch {
    error = 'This workflow could not be loaded from the Relay API.'
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <Link href="/workflows" className="text-xs text-secondary hover:underline">
            Back to workflows
          </Link>
        </div>

        {error || !workflow || !graph ? (
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            {error ?? 'The workflow was not found.'}
          </div>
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
              <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-xs sm:grid-cols-3">
                <div>
                  <dt className="text-muted-foreground">Status</dt>
                  <dd className="font-medium">{workflow.status}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Strategy</dt>
                  <dd className="font-medium">{workflow.failure_strategy}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Latest execution</dt>
                  <dd className="font-medium">
                    {execution ? execution.status : 'None'}
                  </dd>
                </div>
              </dl>
            </header>

            <WorkflowGraph graph={graph} />

            <section className="rounded-md border border-border bg-surface p-4">
              <h2 className="text-sm font-semibold">Execution notes</h2>
              <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
                {execution
                  ? `Showing execution ${execution.id} started ${execution.started_at ?? 'not yet'}. Node badges reflect its real step states.`
                  : 'No execution exists yet. Node badges are unset; the graph shows the versioned definition only.'}
              </p>
              {execution?.error ? (
                <p className="mt-2 font-mono text-xs text-destructive">
                  {JSON.stringify(execution.error)}
                </p>
              ) : null}
            </section>
          </>
        )}
      </div>
    </AppShell>
  )
}
