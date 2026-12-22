import Link from 'next/link'
import {
  ArrowRight,
  CalendarClock,
  Cpu,
  GitBranch,
  Layers3,
  RotateCcw,
  Webhook,
} from 'lucide-react'

import { InstallCommands } from '@/components/install-commands'
import { PublicShell } from '@/components/public-shell'
import { cn } from '@/lib/utils'

const PYTHON_SNIPPET = `from relay_queue import Relay

with Relay(
    api_key="rk_...",
    base_url="https://your-relay-instance",
) as relay:
    queue = relay.queues.create("email")
    job = relay.jobs.create(
        task_type="send_receipt",
        queue_id=queue.id,
        payload={"to": "user@example.com"},
        idempotency_key="order-123",
    )
    print(job.id, job.status)`

const FEATURES = [
  {
    icon: Layers3,
    title: 'Queues and jobs',
    description:
      'Group related work into queues, submit jobs with priorities and idempotency keys, and follow every attempt.',
  },
  {
    icon: Cpu,
    title: 'Workers',
    description:
      'Run workers against the queues you choose, set concurrency, and drain or resume them from the console.',
  },
  {
    icon: CalendarClock,
    title: 'Schedules',
    description: 'Trigger jobs on a timetable with named schedules you can enable, pause, and inspect.',
  },
  {
    icon: GitBranch,
    title: 'Workflows',
    description: 'Compose multi-step workflows and track the status of every step execution.',
  },
  {
    icon: RotateCcw,
    title: 'Retries and dead letters',
    description:
      'Failed jobs retry with their attempt history intact; exhausted jobs land in dead letters for inspection and replay.',
  },
  {
    icon: Webhook,
    title: 'Webhooks and API keys',
    description:
      'React to job events from your own systems, and authenticate applications with scoped, revocable API keys.',
  },
]

const STEPS = [
  {
    title: 'Create your workspace',
    description: 'Sign up, then follow the short onboarding checklist to create your first queue and API key.',
  },
  {
    title: 'Install the SDK',
    description: 'Add relay-queue to your Python or TypeScript application with a single command.',
  },
  {
    title: 'Enqueue and track',
    description: 'Submit jobs from your code and follow queues, attempts, logs, and outcomes in the console.',
  },
]

const STATUSES = ['QUEUED', 'RUNNING', 'COMPLETED']

export function LandingPage() {
  return (
    <PublicShell>
      <main>
        {/* Hero */}
        <section className="mx-auto grid max-w-6xl gap-10 px-4 pt-14 pb-16 sm:px-6 lg:grid-cols-2 lg:items-center lg:gap-14 lg:pt-24">
          <div className="space-y-6">
            <h1 className="text-4xl leading-[1.05] font-semibold tracking-[-0.045em] text-balance sm:text-5xl">
              Enqueue the work. Relay runs it.
            </h1>
            <p className="max-w-xl text-base leading-relaxed text-muted-foreground sm:text-lg">
              Relay is a task processing platform for application teams. Create queues, enqueue jobs
              from Python or TypeScript, run workers, and watch every attempt, retry, and failure from
              one console.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                href="/signup"
                className="inline-flex items-center gap-2 rounded-sm bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
              >
                Create your workspace
                <ArrowRight size={16} aria-hidden="true" />
              </Link>
              <Link
                href="/docs"
                className="rounded-sm border border-border bg-surface-raised px-5 py-2.5 text-sm font-medium hover:border-primary/50"
              >
                Read the quickstart
              </Link>
            </div>
            <div className="max-w-md">
              <InstallCommands />
            </div>
          </div>

          <div className="glass-card overflow-hidden rounded-xl">
            <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
              <span className="font-mono text-xs text-muted-foreground">main.py</span>
              <span className="font-mono text-[11px] text-muted-foreground/70">Python</span>
            </div>
            <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed text-foreground sm:text-[13px]">
              <code>{PYTHON_SNIPPET}</code>
            </pre>
            <div
              aria-hidden="true"
              className="flex flex-wrap items-center gap-2 border-t border-border px-4 py-3 font-mono text-[11px]"
            >
              {STATUSES.map((status, index) => (
                <span key={status} className="flex items-center gap-2">
                  <span
                    className={cn(
                      'rounded-sm border px-2 py-1',
                      index === STATUSES.length - 1
                        ? 'border-primary/40 bg-primary/10 text-primary'
                        : 'border-border bg-surface-raised text-muted-foreground',
                    )}
                  >
                    {status}
                  </span>
                  {index < STATUSES.length - 1 ? (
                    <ArrowRight size={12} className="text-muted-foreground/60" />
                  ) : null}
                </span>
              ))}
            </div>
          </div>
        </section>

        {/* Features */}
        <section className="border-t border-border/70">
          <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
            <h2 className="text-2xl font-semibold tracking-[-0.03em]">Everything between enqueue and done</h2>
            <div className="mt-8 divide-y divide-border/70">
              {FEATURES.map((feature) => (
                <div key={feature.title} className="flex gap-4 py-5 first:pt-0 last:pb-0 sm:gap-5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border bg-surface-raised text-primary">
                    <feature.icon size={17} aria-hidden="true" />
                  </span>
                  <div className="max-w-2xl">
                    <h3 className="text-sm font-semibold">{feature.title}</h3>
                    <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{feature.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Steps */}
        <section className="border-t border-border/70">
          <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
            <h2 className="text-2xl font-semibold tracking-[-0.03em]">From signup to first job in minutes</h2>
            <ol className="mt-8 grid gap-8 sm:grid-cols-3">
              {STEPS.map((step, index) => (
                <li key={step.title}>
                  <p className="font-mono text-xs text-primary">{index + 1}</p>
                  <h3 className="mt-2 text-sm font-semibold">{step.title}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{step.description}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Closing CTA */}
        <section className="border-t border-border/70">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-12 sm:px-6">
            <div>
              <h2 className="text-xl font-semibold tracking-[-0.03em]">Start with your first queue</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Free to create an account. Your data stays in your own isolated workspace.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link
                href="/signup"
                className="rounded-sm bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
              >
                Create your workspace
              </Link>
              <Link
                href="/docs"
                className="rounded-sm border border-border bg-surface-raised px-5 py-2.5 text-sm font-medium hover:border-primary/50"
              >
                Read the docs
              </Link>
            </div>
          </div>
        </section>
      </main>
    </PublicShell>
  )
}
