import type { Metadata } from 'next'
import Link from 'next/link'

import { CodeBlock, DocsSection, DocsText } from '@/components/docs-ui'
import { InstallCommands } from '@/components/install-commands'

export const metadata: Metadata = { title: 'Quickstart' }

const PYTHON_JOB = `from relay_queue import Relay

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

const TYPESCRIPT_JOB = `import { Relay } from 'relay-queue'

const relay = new Relay({ apiKey: 'rk_...', baseUrl: 'https://your-relay-instance' })
const queue = await relay.queues.create('email')
const job = await relay.jobs.create({
  task_type: 'send_receipt',
  queue_id: queue.id,
  payload: { to: 'user@example.com' },
  idempotencyKey: 'order-123',
})
console.log(job.id, job.status)`

const WORKER_COMMAND = `# from a Relay backend checkout, with the built-in example tasks
uv run relay-worker --name worker-a --url http://localhost:8000 --queues email --concurrency 2 --examples`

export default function QuickstartPage() {
  return (
    <>
      <header className="space-y-3">
        <h1 className="text-3xl font-semibold tracking-[-0.04em]">Quickstart</h1>
        <DocsText>
          From a fresh account to a running job: create a queue and API key, install the SDK, enqueue
          your first job, and follow it in the console. Everything here works the same for the hosted
          Relay and a self-hosted instance — only the API address changes.
        </DocsText>
      </header>

      <DocsSection id="account" title="1. Create your workspace">
        <DocsText>
          <Link href="/signup" className="text-secondary hover:underline">
            Create an account
          </Link>{' '}
          and complete the onboarding checklist: create your first queue, then an API key. The key
          secret is shown only once — store it somewhere safe (an environment variable is ideal) and
          use it as <code className="font-mono text-foreground">rk_...</code> below. Each account gets
          its own isolated workspace: your queues, jobs, and keys are never visible to anyone else.
        </DocsText>
      </DocsSection>

      <DocsSection id="install" title="2. Install the SDK">
        <DocsText>
          The official SDKs are published as <code className="font-mono text-foreground">relay-queue</code>{' '}
          for both Python (3.12+) and TypeScript (Node 20+):
        </DocsText>
        <div className="max-w-md">
          <InstallCommands />
        </div>
      </DocsSection>

      <DocsSection id="enqueue" title="3. Enqueue your first job">
        <DocsText>
          Create a queue and submit a job. The idempotency key makes the submission safe to retry: if
          your client never got the response, resending with the same key returns the original job
          instead of creating a duplicate.
        </DocsText>
        <CodeBlock title="Python" code={PYTHON_JOB} />
        <CodeBlock title="TypeScript" code={TYPESCRIPT_JOB} />
      </DocsSection>

      <DocsSection id="follow" title="4. Run workers and follow the job">
        <DocsText>
          Workers pull jobs from the queues you name and report their progress back to Relay. In a
          self-hosted checkout you can start one against the built-in example tasks:
        </DocsText>
        <CodeBlock title="Terminal" code={WORKER_COMMAND} />
        <DocsText>
          Open the <strong className="text-foreground">Jobs</strong> page in the console to watch the
          job move from queued to running to completed, and open the job to see every attempt, log
          line, and retry. If a job exhausts its retries it lands in dead letters, where you can
          inspect the payload and replay it.
        </DocsText>
      </DocsSection>

      <DocsSection id="next" title="Next steps">
        <DocsText>
          Dive into the{' '}
          <Link href="/docs/python" className="text-secondary hover:underline">
            Python SDK
          </Link>{' '}
          or{' '}
          <Link href="/docs/typescript" className="text-secondary hover:underline">
            TypeScript SDK
          </Link>{' '}
          reference for resources, pagination, and error handling — or browse the OpenAPI reference at{' '}
          <code className="font-mono text-foreground">/docs</code> on your Relay API instance for the
          full HTTP surface.
        </DocsText>
      </DocsSection>
    </>
  )
}
