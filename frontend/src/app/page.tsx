import { AppShell } from '@/components/app-shell'
import { EngineSnapshot } from '@/components/engine-snapshot'
import { ServiceStatus } from '@/components/service-status'
import { fetchControlPlaneState, fetchEngineSnapshot } from '@/lib/relay-api'

export const dynamic = 'force-dynamic'

export default async function OverviewPage() {
  const [controlPlane, engine] = await Promise.all([
    fetchControlPlaneState(),
    fetchEngineSnapshot(),
  ])

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-8">
        <header className="space-y-2">
          <p className="font-mono text-xs text-primary">PHASE 2 / CORE ENGINE</p>
          <h1 className="text-2xl font-semibold tracking-tight">System overview</h1>
          <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
            Relay is a distributed task processing platform. This view reports live control-plane
            health and the current state of the durable job engine. Worker execution, scheduling,
            and workflow data will appear here as those systems are built.
          </p>
        </header>

        <ServiceStatus state={controlPlane} />

        {engine && <EngineSnapshot snapshot={engine} />}

        <section aria-labelledby="boundary" className="rounded-md border border-border bg-surface p-4">
          <h2 id="boundary" className="text-sm font-semibold">
            What this build includes
          </h2>
          <div className="mt-3 grid gap-4 text-sm sm:grid-cols-2">
            <div>
              <p className="font-medium text-success">Implemented</p>
              <ul className="mt-1 space-y-1 text-xs leading-relaxed text-muted-foreground">
                <li>FastAPI control plane with structured logging</li>
                <li>Live PostgreSQL and Redis readiness checks</li>
                <li>Queue management and durable job submission</li>
                <li>Job filtering, search, cancellation, and lifecycle rules</li>
                <li>SQLAlchemy 2 and Alembic migration workflow</li>
                <li>Dark and light design system foundation</li>
              </ul>
            </div>
            <div>
              <p className="font-medium text-muted-foreground">Not yet implemented</p>
              <ul className="mt-1 space-y-1 text-xs leading-relaxed text-muted-foreground">
                <li>Worker registration and background execution</li>
                <li>Retries, dead letters, and recurring schedules</li>
                <li>Workflow orchestration</li>
                <li>Analytics, logs, and the full management dashboard</li>
              </ul>
            </div>
          </div>
        </section>
      </div>
    </AppShell>
  )
}
