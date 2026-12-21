# TypeScript SDK

Package: `relay-js/` · name: `relay-queue` · ESM, Node 20+ or modern browsers with `fetch`.

## Install and build locally

```sh
cd relay-js
npm install
npm run build
```

```ts
import { Relay } from 'relay-queue'

const relay = new Relay({
  apiKey: process.env.RELAY_API_KEY,
  baseUrl: 'http://localhost:8000',
  timeoutMs: 10_000,
  maxRetries: 2,
})
```

## Examples

```ts
const queue = await relay.queues.create('email')
const job = await relay.jobs.create({
  task_type: 'examples.echo',
  queue_id: queue.id,
  payload: { dataset: 'customers' },
  idempotencyKey: 'order-123',
})

const fetched = await relay.jobs.get(job.id)
const cancelled = await relay.jobs.cancel(job.id)
```

Pagination:

```ts
for await (const job of relay.jobs.listIter({ status: 'QUEUED', limit: 100 })) {
  console.log(job.id)
}
```

Resources: `jobs`, `queues`, `workers`, `schedules`, `workflows`, `workflowExecutions`, `attempts`, `deadLetters`, `webhooks`, `apiKeys`.

## Errors

```ts
import { RelayConflictError, RelayError, RelayTimeoutError } from 'relay-queue'

try {
  await relay.jobs.cancel(jobId)
} catch (error) {
  if (error instanceof RelayConflictError) console.log(error.code, error.requestId)
  else if (error instanceof RelayTimeoutError) console.log('timed out')
  else if (error instanceof RelayError) console.log(error.message)
}
```

`RelayAPIError` exposes `statusCode`, `code`, `detail`, `requestId`, and validation `errors`. Retries apply only to safe reads or writes with an idempotency key. Redirects are not handled by the SDK.

## Tests

```sh
cd relay-js
npm test
```

Against a live backend:

```sh
node examples/smoke.mjs
```