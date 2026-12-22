import type { Metadata } from 'next'

import { CodeBlock, DocsList, DocsSection, DocsText } from '@/components/docs-ui'

export const metadata: Metadata = { title: 'Python SDK' }

const INSTALL = `pip install relay-queue`

const SYNC_EXAMPLE = `from relay_queue import Relay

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

const ASYNC_EXAMPLE = `from relay_queue import AsyncRelay

async with AsyncRelay(api_key="rk_...", base_url="https://your-relay-instance") as relay:
    job = await relay.jobs.create(task_type="send_receipt", queue_id=queue_id)
    print(job.id)`

const PAGINATION = `for job in relay.jobs.list_iter(status="QUEUED", limit=100):
    print(job.id)`

const ERRORS = `from relay_queue import Relay, RelayConflictError, RelayError, RelayTimeoutError

try:
    relay.jobs.cancel(job_id)
except RelayConflictError as exc:
    print(exc.code, exc.request_id)
except RelayTimeoutError:
    print("timed out")`

export default function PythonSdkPage() {
  return (
    <>
      <header className="space-y-3">
        <h1 className="text-3xl font-semibold tracking-[-0.04em]">Python SDK</h1>
        <DocsText>
          The Python package is <code className="font-mono text-foreground">relay-queue</code> on PyPI
          (import name <code className="font-mono text-foreground">relay_queue</code>, Python 3.12+).
          It provides typed models, resource clients, pagination helpers, and a dedicated error class
          per failure mode.
        </DocsText>
      </header>

      <DocsSection id="install" title="Install">
        <CodeBlock code={INSTALL} />
      </DocsSection>

      <DocsSection id="client" title="Client">
        <CodeBlock title="main.py" code={SYNC_EXAMPLE} />
        <DocsText>
          <code className="font-mono text-foreground">base_url</code> defaults to{' '}
          <code className="font-mono text-foreground">http://localhost:8000</code>; point it at your
          Relay instance. Pass your API key from an environment variable in real code.
        </DocsText>
      </DocsSection>

      <DocsSection id="async" title="Async facade">
        <DocsText>
          <code className="font-mono text-foreground">AsyncRelay</code> exposes the same resource API
          with <code className="font-mono text-foreground">await</code>. Network I/O runs in a worker
          thread via <code className="font-mono text-foreground">asyncio.to_thread</code> in this
          version, so it never blocks your event loop.
        </DocsText>
        <CodeBlock code={ASYNC_EXAMPLE} />
      </DocsSection>

      <DocsSection id="resources" title="Resources">
        <DocsText>
          Resource clients are available as attributes on the client:{' '}
          <code className="font-mono text-foreground">
            jobs, queues, workers, schedules, workflows, workflow_executions, attempts, dead_letters,
            webhooks, api_keys
          </code>
          . List endpoints return pages with{' '}
          <code className="font-mono text-foreground">items</code>,{' '}
          <code className="font-mono text-foreground">total</code>,{' '}
          <code className="font-mono text-foreground">limit</code>, and{' '}
          <code className="font-mono text-foreground">offset</code>;{' '}
          <code className="font-mono text-foreground">list_iter()</code> walks every page for you:
        </DocsText>
        <CodeBlock code={PAGINATION} />
      </DocsSection>

      <DocsSection id="errors" title="Errors and retries">
        <DocsText>
          All errors derive from <code className="font-mono text-foreground">RelayError</code>.{' '}
          <code className="font-mono text-foreground">RelayAPIError</code> carries{' '}
          <code className="font-mono text-foreground">status_code</code>,{' '}
          <code className="font-mono text-foreground">code</code>,{' '}
          <code className="font-mono text-foreground">detail</code>,{' '}
          <code className="font-mono text-foreground">request_id</code>, and validation details.
          Authentication, authorization, validation, not-found, conflict, rate-limit, server, network,
          and timeout failures each have a dedicated subclass:
        </DocsText>
        <CodeBlock code={ERRORS} />
        <DocsList
          items={[
            'The SDK retries only safe requests: reads, and writes submitted with an idempotency key.',
            'It never silently retries an unsafe write, and never claims exactly-once execution.',
          ]}
        />
      </DocsSection>
    </>
  )
}
