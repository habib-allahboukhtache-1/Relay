import type { Metadata } from 'next'

import { CodeBlock, DocsList, DocsSection, DocsText } from '@/components/docs-ui'

export const metadata: Metadata = { title: 'TypeScript SDK' }

const INSTALL = `npm install relay-queue`

const CLIENT_EXAMPLE = `import { Relay } from 'relay-queue'

const relay = new Relay({
  apiKey: 'rk_...',
  baseUrl: 'https://your-relay-instance',
  timeoutMs: 10_000,
  maxRetries: 2,
})

const queue = await relay.queues.create('email')
const job = await relay.jobs.create({
  task_type: 'send_receipt',
  queue_id: queue.id,
  payload: { to: 'user@example.com' },
  idempotencyKey: 'order-123',
})
console.log(job.id, job.status)`

const PAGINATION = `for await (const job of relay.jobs.listIter({ status: 'QUEUED', limit: 100 })) {
  console.log(job.id)
}`

const ERRORS = `import { RelayConflictError, RelayError, RelayTimeoutError } from 'relay-queue'

try {
  await relay.jobs.cancel(jobId)
} catch (error) {
  if (error instanceof RelayConflictError) console.log(error.code, error.requestId)
  else if (error instanceof RelayTimeoutError) console.log('timed out')
  else if (error instanceof RelayError) console.log(error.message)
}`

export default function TypeScriptSdkPage() {
  return (
    <>
      <header className="space-y-3">
        <h1 className="text-3xl font-semibold tracking-[-0.04em]">TypeScript SDK</h1>
        <DocsText>
          The TypeScript package is <code className="font-mono text-foreground">relay-queue</code> on
          npm: ESM, Node 20+ or modern browsers with{' '}
          <code className="font-mono text-foreground">fetch</code>. It ships typed models, resource
          clients, pagination helpers, and a dedicated error class per failure mode.
        </DocsText>
      </header>

      <DocsSection id="install" title="Install">
        <CodeBlock code={INSTALL} />
      </DocsSection>

      <DocsSection id="client" title="Client">
        <CodeBlock title="main.ts" code={CLIENT_EXAMPLE} />
        <DocsText>
          <code className="font-mono text-foreground">baseUrl</code> points at your Relay instance.
          Pass your API key from an environment variable in real code, and submit writes with an{' '}
          <code className="font-mono text-foreground">idempotencyKey</code> so a retry after a lost
          response returns the original job instead of creating a duplicate.
        </DocsText>
      </DocsSection>

      <DocsSection id="resources" title="Resources">
        <DocsText>
          Resource clients are available as properties on the client:{' '}
          <code className="font-mono text-foreground">
            jobs, queues, workers, schedules, workflows, workflowExecutions, attempts, deadLetters,
            webhooks, apiKeys
          </code>
          . List endpoints return pages with{' '}
          <code className="font-mono text-foreground">items</code>,{' '}
          <code className="font-mono text-foreground">total</code>,{' '}
          <code className="font-mono text-foreground">limit</code>, and{' '}
          <code className="font-mono text-foreground">offset</code>;{' '}
          <code className="font-mono text-foreground">listIter()</code> walks every page for you:
        </DocsText>
        <CodeBlock code={PAGINATION} />
      </DocsSection>

      <DocsSection id="errors" title="Errors and retries">
        <DocsText>
          All errors derive from <code className="font-mono text-foreground">RelayError</code>;
          API failures carry a <code className="font-mono text-foreground">code</code> and{' '}
          <code className="font-mono text-foreground">requestId</code>, and authentication,
          authorization, validation, not-found, conflict, rate-limit, server, network, and timeout
          failures have dedicated subclasses:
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
