import { Relay } from '../dist/index.js'

const baseUrl = process.env.RELAY_BASE_URL ?? 'http://localhost:8000'
const relay = new Relay({ baseUrl })
const suffix = Math.random().toString(16).slice(2, 10)

const queue = await relay.queues.create(`ts-sdk-${suffix}`)
const job = await relay.jobs.create({
  task_type: 'examples.echo',
  queue_id: queue.id,
  payload: { sdk: 'typescript' },
})
const fetched = await relay.jobs.get(job.id)
const listed = await relay.jobs.list({ queue_id: queue.id })
const cancelled = await relay.jobs.cancel(job.id)

console.log(
  JSON.stringify(
    {
      queue: queue.name,
      job: fetched.id,
      listed: listed.total,
      status: cancelled.status,
    },
    null,
    2,
  ),
)
