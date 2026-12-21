import Link from 'next/link'
import { Check } from 'lucide-react'

import { AppShell } from '@/components/app-shell'
import { CreateApiKeyForm } from '@/components/create-api-key-form'
import { CreateQueueForm } from '@/components/create-queue-form'
import { InstallCommands } from '@/components/install-commands'
import { Notice, PageHeader } from '@/components/ui'
import { requireUser } from '@/lib/auth'
import { fetchApiKeys, fetchQueues } from '@/lib/control-plane-api'
import { cn } from '@/lib/utils'

export const dynamic = 'force-dynamic'

function Step({
  number,
  title,
  description,
  done,
  children,
}: {
  number: number
  title: string
  description: string
  done: boolean
  children: React.ReactNode
}) {
  return (
    <section className="glass-card space-y-3 rounded-lg p-4">
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className={cn(
            'flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono text-xs',
            done
              ? 'bg-primary/15 text-primary'
              : 'border border-border bg-surface-raised text-muted-foreground',
          )}
        >
          {done ? <Check size={13} strokeWidth={3} /> : number}
        </span>
        <div className="min-w-0">
          <h2 className="text-sm font-semibold">{title}</h2>
          <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{description}</p>
        </div>
      </div>
      {children}
    </section>
  )
}

function DoneNote({ children, href, linkLabel }: { children: React.ReactNode; href: string; linkLabel: string }) {
  return (
    <p className="text-xs text-muted-foreground">
      {children}{' '}
      <Link href={href} className="text-secondary hover:underline">
        {linkLabel}
      </Link>
    </p>
  )
}

export default async function OnboardingPage() {
  const user = await requireUser()

  let hasQueues = false
  let hasKey = false
  try {
    const [queuePage, keyPage] = await Promise.all([
      fetchQueues({ limit: 1 }),
      fetchApiKeys({ limit: 50 }),
    ])
    hasQueues = queuePage.total > 0
    hasKey = keyPage.items.some((key) => !key.revoked_at)
  } catch {
    // If state can't be determined, show the setup forms; the user can retry.
  }

  const firstName = user.display_name.trim().split(/\s+/)[0] ?? ''
  const ready = hasQueues && hasKey

  return (
    <AppShell user={user}>
      <div className="mx-auto max-w-3xl space-y-6">
        <PageHeader
          eyebrow="SETUP"
          title="Get started with Relay"
          description={
            firstName
              ? `Welcome, ${firstName}. Two quick steps and your workspace is ready to process jobs.`
              : 'Two quick steps and your workspace is ready to process jobs.'
          }
        />

        {ready ? (
          <Notice
            message="Your workspace is ready. Create an API key or queue any time from Settings."
            tone="success"
          />
        ) : null}

        <Step
          number={1}
          title="Create your first queue"
          description="Queues group related jobs. Your workers pull jobs from the queues you create."
          done={hasQueues}
        >
          {hasQueues ? (
            <DoneNote href="/queues" linkLabel="View queues">
              You already have a queue.
            </DoneNote>
          ) : (
            <CreateQueueForm />
          )}
        </Step>

        <Step
          number={2}
          title="Create an API key"
          description="API keys authenticate your workers and SDK calls. The secret is shown only once."
          done={hasKey}
        >
          {hasKey ? (
            <DoneNote href="/settings" linkLabel="Manage keys">
              You already have an active API key.
            </DoneNote>
          ) : (
            <CreateApiKeyForm />
          )}
        </Step>

        <Step
          number={3}
          title="Install the SDK"
          description="Install the Relay SDK in your application to enqueue jobs and run workers."
          done={false}
        >
          <InstallCommands />
        </Step>

        {ready ? (
          <div className="flex justify-end">
            <Link
              href="/"
              className="rounded-sm bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Go to dashboard
            </Link>
          </div>
        ) : null}
      </div>
    </AppShell>
  )
}