import Link from 'next/link'

import { DashboardShell } from '@/components/dashboard-shell'
import { fetchWorkflows, type Workflow } from '@/lib/workflows-api'

export const dynamic = 'force-dynamic'

const statusClass: Record<Workflow['status'], string> = {
  DRAFT: 'text-muted-foreground',
  ACTIVE: 'text-primary',
  RUNNING: 'text-secondary',
  COMPLETED: 'text-primary',
  FAILED: 'text-destructive',
  CANCELLED: 'text-muted-foreground',
  PAUSED: 'text-warning',
}

export default async function WorkflowsPage() {
  let workflows: Workflow[] = []
  let error: string | null = null
  try {
    workflows = (await fetchWorkflows()).items
  } catch {
    error = 'The Relay API did not return workflow data. Start the control plane and reload.'
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="space-y-2">
          <p className="font-mono text-xs text-primary">ORCHESTRATION / WORKFLOWS</p>
          <h1 className="text-2xl font-semibold tracking-tight">Workflows</h1>
          <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
            Versioned workflow definitions and their latest execution state. Every graph and
            status is read from the Relay API.
          </p>
        </header>

        {error ? (
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            {error}
          </div>
        ) : workflows.length === 0 ? (
          <div className="rounded-md border border-border bg-surface p-6 text-sm text-muted-foreground">
            No workflows exist yet. Create one through <span className="font-mono">POST /api/v1/workflows</span>.
          </div>
        ) : (
          <section aria-labelledby="workflow-list" className="rounded-md border border-border bg-surface">
            <header className="flex items-baseline justify-between px-4 pb-2 pt-4">
              <h2 id="workflow-list" className="text-sm font-semibold">
                Definitions
              </h2>
              <span className="font-mono text-xs text-muted-foreground">
                {workflows.length} total
              </span>
            </header>
            <ul>
              {workflows.map((workflow) => (
                <li key={workflow.id} className="border-t border-border first:border-t-0">
                  <Link
                    href={`/workflows/${workflow.id}`}
                    className="grid gap-2 px-4 py-3 transition-colors hover:bg-surface-raised sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-center sm:gap-6"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{workflow.name}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        {workflow.description ?? 'No description'}
                      </p>
                    </div>
                    <span className={`text-xs font-medium ${statusClass[workflow.status]}`}>
                      {workflow.status}
                    </span>
                    <span className="font-mono text-xs text-muted-foreground">
                      v{workflow.latest_version} · {workflow.failure_strategy}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </DashboardShell>
  )
}
