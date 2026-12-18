import { describe, expect, it } from 'vitest'

import { Relay, RelayAuthenticationError, RelayTimeoutError, type Job } from '../src/index.js'

const NOW = new Date().toISOString()

function job(overrides: Partial<Job> = {}): Job {
  return {
    id: crypto.randomUUID(),
    name: 'job',
    task_type: 'examples.echo',
    queue_id: crypto.randomUUID(),
    status: 'QUEUED',
    priority: 0,
    payload: {},
    metadata: null,
    attempt_count: 0,
    retry_policy: {},
    next_retry_at: null,
    cancel_requested_at: null,
    failure_reason: null,
    result: null,
    error: null,
    created_at: NOW,
    updated_at: NOW,
    ...overrides,
  }
}

describe('Relay TypeScript SDK', () => {
  it('sends authentication, serializes the request, and parses the response', async () => {
    let captured: { url?: string; init?: RequestInit } = {}
    const fakeFetch = async (url: string | URL | Request, init?: RequestInit) => {
      captured = { url: String(url), init }
      return new Response(JSON.stringify(job()), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    const relay = new Relay({
      apiKey: 'rk_test',
      baseUrl: 'http://relay.test',
      fetch: fakeFetch as typeof fetch,
    })

    const result = await relay.jobs.create({
      task_type: 'examples.echo',
      queue_id: crypto.randomUUID(),
      payload: { n: 1 },
    })

    expect(result.task_type).toBe('examples.echo')
    expect(captured.url).toBe('http://relay.test/api/v1/jobs')
    expect((captured.init?.headers as Record<string, string>)['X-API-Key']).toBe('rk_test')
    expect(JSON.parse(String(captured.init?.body)).payload).toEqual({ n: 1 })
  })

  it('maps API errors to typed classes', async () => {
    const fakeFetch = async () =>
      new Response(
        JSON.stringify({ code: 'invalid_api_key', detail: 'bad key', request_id: 'req-1' }),
        { status: 401, headers: { 'Content-Type': 'application/problem+json' } },
      )
    const relay = new Relay({ baseUrl: 'http://relay.test', fetch: fakeFetch as typeof fetch })

    await expect(relay.jobs.get(crypto.randomUUID())).rejects.toBeInstanceOf(
      RelayAuthenticationError,
    )
  })

  it('iterates pages without dropping records', async () => {
    const pages = [
      [job({ id: 'a' }), job({ id: 'b' })],
      [job({ id: 'c' })],
    ]
    const fakeFetch = async (url: string | URL | Request) => {
      const offset = Number(new URL(String(url)).searchParams.get('offset') ?? '0')
      const items = offset === 0 ? pages[0] : pages[1]
      return new Response(
        JSON.stringify({ items, total: 3, limit: 2, offset }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      )
    }
    const relay = new Relay({ baseUrl: 'http://relay.test', fetch: fakeFetch as typeof fetch })

    const ids: string[] = []
    for await (const item of relay.jobs.listIter({ limit: 2 })) ids.push(item.id)

    expect(ids).toEqual(['a', 'b', 'c'])
  })

  it('maps aborted requests to a timeout error', async () => {
    const hangingFetch = (_url: string | URL | Request, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new Error('aborted')))
      })
    const relay = new Relay({
      baseUrl: 'http://relay.test',
      timeoutMs: 10,
      maxRetries: 0,
      fetch: hangingFetch as typeof fetch,
    })

    await expect(relay.jobs.get(crypto.randomUUID())).rejects.toBeInstanceOf(
      RelayTimeoutError,
    )
  })
})
