import {
  RelayAPIError,
  RelayAuthenticationError,
  RelayAuthorizationError,
  RelayConflictError,
  RelayNetworkError,
  RelayNotFoundError,
  RelayRateLimitError,
  RelayServerError,
  RelayTimeoutError,
  RelayValidationError,
} from './errors.js'
import type {
  ApiKey,
  ApiKeyCreated,
  Assignment,
  DeadLetter,
  Job,
  Page,
  Queue,
  QueueStats,
  Schedule,
  ScheduleExecution,
  Webhook,
  WebhookCreated,
  WebhookDelivery,
  Worker,
  Workflow,
  WorkflowExecution,
  WorkflowExecutionDetail,
  WorkflowGraph,
  WorkflowStepExecution,
} from './types.js'

export interface RelayOptions {
  apiKey?: string
  baseUrl?: string
  timeoutMs?: number
  maxRetries?: number
  fetch?: typeof fetch
}

type Query = Record<string, string | number | boolean | null | undefined>

interface RequestOptions {
  query?: Query
  body?: unknown
  idempotencyKey?: string
}

function compactQuery(query?: Query): string {
  if (!query) return ''
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) params.set(key, String(value))
  }
  const encoded = params.toString()
  return encoded ? `?${encoded}` : ''
}

async function errorFrom(response: Response): Promise<RelayAPIError> {
  let problem: Record<string, unknown> = {}
  try {
    problem = (await response.json()) as Record<string, unknown>
  } catch {
    // Non-JSON upstream error.
  }
  const code = String(problem.code ?? 'api_error')
  const detail = String(problem.detail ?? response.statusText ?? 'Relay request failed')
  const requestId = problem.request_id ? String(problem.request_id) : undefined
  const errors = Array.isArray(problem.errors)
    ? (problem.errors as { message?: string }[])
    : undefined
  switch (response.status) {
    case 401:
      return new RelayAuthenticationError(response.status, code, detail, requestId, errors)
    case 403:
      return new RelayAuthorizationError(response.status, code, detail, requestId, errors)
    case 404:
      return new RelayNotFoundError(response.status, code, detail, requestId, errors)
    case 409:
      return new RelayConflictError(response.status, code, detail, requestId, errors)
    case 422:
      return new RelayValidationError(response.status, code, detail, requestId, errors)
    case 429:
      return new RelayRateLimitError(response.status, code, detail, requestId, errors)
    default:
      return response.status >= 500
        ? new RelayServerError(response.status, code, detail, requestId, errors)
        : new RelayAPIError(response.status, code, detail, requestId, errors)
  }
}

class HttpClient {
  private readonly baseUrl: string
  private readonly apiKey?: string
  private readonly timeoutMs: number
  private readonly maxRetries: number
  private readonly fetchImpl: typeof fetch

  constructor(options: RelayOptions) {
    this.baseUrl = (options.baseUrl ?? 'http://localhost:8000').replace(/\/$/, '')
    this.apiKey = options.apiKey
    this.timeoutMs = options.timeoutMs ?? 10_000
    this.maxRetries = options.maxRetries ?? 2
    this.fetchImpl = options.fetch ?? globalThis.fetch.bind(globalThis)
  }

  async request<T>(
    method: string,
    path: string,
    options: RequestOptions = {},
  ): Promise<T> {
    const url = `${this.baseUrl}${path}${compactQuery(options.query)}`
    const retrySafe = method === 'GET' || method === 'HEAD' || Boolean(options.idempotencyKey)
    const headers: Record<string, string> = { Accept: 'application/json' }
    if (this.apiKey) headers['X-API-Key'] = this.apiKey
    if (options.body !== undefined) headers['Content-Type'] = 'application/json'
    if (options.idempotencyKey) headers['Idempotency-Key'] = options.idempotencyKey

    for (let attempt = 0; attempt <= this.maxRetries; attempt += 1) {
      const controller = new AbortController()
      const timer = setTimeout(() => controller.abort(), this.timeoutMs)
      let response: Response
      try {
        response = await this.fetchImpl(url, {
          method,
          headers,
          body: options.body === undefined ? undefined : JSON.stringify(options.body),
          signal: controller.signal,
        })
      } catch (error) {
        if (controller.signal.aborted) {
          if (retrySafe && attempt < this.maxRetries) continue
          throw new RelayTimeoutError('Relay request timed out', error)
        }
        if (retrySafe && attempt < this.maxRetries) continue
        throw new RelayNetworkError('Relay could not be reached', error)
      } finally {
        clearTimeout(timer)
      }

      if ((response.status === 429 || response.status >= 500) && retrySafe) {
        if (attempt < this.maxRetries) {
          const retryAfter = Number(response.headers.get('Retry-After') ?? '0')
          await new Promise((resolve) =>
            setTimeout(resolve, retryAfter > 0 ? retryAfter * 1000 : Math.min(2 ** attempt * 500, 5000)),
          )
          continue
        }
      }
      if (response.ok) {
        if (response.status === 204) return undefined as T
        return (await response.json()) as T
      }
      throw await errorFrom(response)
    }
    throw new RelayAPIError(0, 'retry_exhausted', 'Relay retries were exhausted')
  }
}

class JobsResource {
  constructor(private readonly http: HttpClient) {}

  create(input: {
    task_type: string
    queue_id: string
    name?: string
    payload?: unknown
    priority?: number
    scheduled_at?: string
    timeout_seconds?: number
    retry_policy?: Record<string, unknown>
    metadata?: Record<string, unknown>
    idempotencyKey?: string
  }): Promise<Job> {
    const { idempotencyKey, name, ...rest } = input
    return this.http.request<Job>('POST', '/api/v1/jobs', {
      body: { ...rest, name: name ?? input.task_type },
      idempotencyKey,
    })
  }

  get(jobId: string): Promise<Job> {
    return this.http.request<Job>('GET', `/api/v1/jobs/${jobId}`)
  }

  list(params: {
    status?: string
    queue_id?: string
    priority?: number
    q?: string
    order_by?: string
    limit?: number
    offset?: number
  } = {}): Promise<Page<Job>> {
    return this.http.request<Page<Job>>('GET', '/api/v1/jobs', { query: params })
  }

  async *listIter(params: Parameters<JobsResource['list']>[0] = {}): AsyncGenerator<Job> {
    const limit = params.limit ?? 100
    let offset = params.offset ?? 0
    for (;;) {
      const page = await this.list({ ...params, limit, offset })
      for (const item of page.items) yield item
      if (page.items.length < limit) return
      offset += limit
    }
  }

  cancel(jobId: string): Promise<Job> {
    return this.http.request<Job>('POST', `/api/v1/jobs/${jobId}/cancel`)
  }

  attempts(jobId: string, params: { limit?: number; offset?: number } = {}): Promise<Page<Assignment>> {
    return this.http.request<Page<Assignment>>('GET', `/api/v1/jobs/${jobId}/attempts`, {
      query: params,
    })
  }
}

class QueuesResource {
  constructor(private readonly http: HttpClient) {}
  create(name: string, options: Record<string, unknown> = {}): Promise<Queue> {
    return this.http.request<Queue>('POST', '/api/v1/queues', { body: { name, ...options } })
  }
  get(queueId: string): Promise<Queue> {
    return this.http.request<Queue>('GET', `/api/v1/queues/${queueId}`)
  }
  list(params: { limit?: number; offset?: number } = {}): Promise<Page<Queue>> {
    return this.http.request<Page<Queue>>('GET', '/api/v1/queues', { query: params })
  }
  stats(queueId: string): Promise<QueueStats> {
    return this.http.request<QueueStats>('GET', `/api/v1/queues/${queueId}/stats`)
  }
}

class WorkersResource {
  constructor(private readonly http: HttpClient) {}
  list(params: { status?: string; limit?: number; offset?: number } = {}): Promise<Page<Worker>> {
    return this.http.request<Page<Worker>>('GET', '/api/v1/workers', { query: params })
  }
  get(workerId: string): Promise<Worker> {
    return this.http.request<Worker>('GET', `/api/v1/workers/${workerId}`)
  }
  drain(workerId: string): Promise<Worker> {
    return this.http.request<Worker>('POST', `/api/v1/workers/${workerId}/drain`)
  }
  assignments(workerId: string, params: { status?: string; limit?: number; offset?: number } = {}): Promise<Page<Assignment>> {
    return this.http.request<Page<Assignment>>('GET', `/api/v1/workers/${workerId}/assignments`, {
      query: params,
    })
  }
}

class SchedulesResource {
  constructor(private readonly http: HttpClient) {}
  create(definition: Record<string, unknown>): Promise<Schedule> {
    return this.http.request<Schedule>('POST', '/api/v1/schedules', { body: definition })
  }
  get(scheduleId: string): Promise<Schedule> {
    return this.http.request<Schedule>('GET', `/api/v1/schedules/${scheduleId}`)
  }
  list(params: { limit?: number; offset?: number } = {}): Promise<Page<Schedule>> {
    return this.http.request<Page<Schedule>>('GET', '/api/v1/schedules', { query: params })
  }
  update(scheduleId: string, changes: Record<string, unknown>): Promise<Schedule> {
    return this.http.request<Schedule>('PATCH', `/api/v1/schedules/${scheduleId}`, {
      body: changes,
    })
  }
  disable(scheduleId: string): Promise<Schedule> {
    return this.http.request<Schedule>('POST', `/api/v1/schedules/${scheduleId}/disable`)
  }
  executions(scheduleId: string, params: { limit?: number; offset?: number } = {}): Promise<Page<ScheduleExecution>> {
    return this.http.request<Page<ScheduleExecution>>(
      'GET',
      `/api/v1/schedules/${scheduleId}/executions`,
      { query: params },
    )
  }
}

class WorkflowsResource {
  constructor(private readonly http: HttpClient) {}
  create(definition: Record<string, unknown>, metadata?: Record<string, unknown>): Promise<Workflow> {
    return this.http.request<Workflow>('POST', '/api/v1/workflows', {
      body: { definition, metadata },
    })
  }
  get(workflowId: string): Promise<Workflow> {
    return this.http.request<Workflow>('GET', `/api/v1/workflows/${workflowId}`)
  }
  list(params: { limit?: number; offset?: number } = {}): Promise<Page<Workflow>> {
    return this.http.request<Page<Workflow>>('GET', '/api/v1/workflows', { query: params })
  }
  activate(workflowId: string): Promise<Workflow> {
    return this.http.request<Workflow>('POST', `/api/v1/workflows/${workflowId}/activate`)
  }
  startExecution(workflowId: string, input: { version?: number; parameters?: Record<string, unknown> } = {}): Promise<WorkflowExecution> {
    return this.http.request<WorkflowExecution>(
      'POST',
      `/api/v1/workflows/${workflowId}/executions`,
      { body: { version: input.version, parameters: input.parameters ?? {} } },
    )
  }
  executions(workflowId: string, params: { limit?: number; offset?: number } = {}): Promise<Page<WorkflowExecution>> {
    return this.http.request<Page<WorkflowExecution>>(
      'GET',
      `/api/v1/workflows/${workflowId}/executions`,
      { query: params },
    )
  }
  graph(workflowId: string, executionId?: string): Promise<WorkflowGraph> {
    return this.http.request<WorkflowGraph>('GET', `/api/v1/workflows/${workflowId}/graph`, {
      query: { execution_id: executionId },
    })
  }
}

class WorkflowExecutionsResource {
  constructor(private readonly http: HttpClient) {}
  get(executionId: string): Promise<WorkflowExecutionDetail> {
    return this.http.request<WorkflowExecutionDetail>(
      'GET',
      `/api/v1/workflow-executions/${executionId}`,
    )
  }
  steps(executionId: string): Promise<WorkflowStepExecution[]> {
    return this.http.request<WorkflowStepExecution[]>(
      'GET',
      `/api/v1/workflow-executions/${executionId}/steps`,
    )
  }
}

class AttemptsResource {
  constructor(private readonly http: HttpClient) {}
  listForJob(jobId: string, params: { limit?: number; offset?: number } = {}): Promise<Page<Assignment>> {
    return this.http.request<Page<Assignment>>('GET', `/api/v1/jobs/${jobId}/attempts`, {
      query: params,
    })
  }
  get(jobId: string, attemptId: string): Promise<Assignment> {
    return this.http.request<Assignment>('GET', `/api/v1/jobs/${jobId}/attempts/${attemptId}`)
  }
}

class DeadLettersResource {
  constructor(private readonly http: HttpClient) {}
  list(params: { reason?: string; limit?: number; offset?: number } = {}): Promise<Page<DeadLetter>> {
    return this.http.request<Page<DeadLetter>>('GET', '/api/v1/dead-letters', { query: params })
  }
  get(entryId: string): Promise<Record<string, unknown>> {
    return this.http.request<Record<string, unknown>>('GET', `/api/v1/dead-letters/${entryId}`)
  }
  requeue(entryId: string): Promise<Record<string, unknown>> {
    return this.http.request<Record<string, unknown>>(
      'POST',
      `/api/v1/dead-letters/${entryId}/requeue`,
    )
  }
  discard(entryId: string, reason?: string): Promise<DeadLetter> {
    return this.http.request<DeadLetter>('POST', `/api/v1/dead-letters/${entryId}/discard`, {
      body: { confirm: true, reason },
    })
  }
}

class WebhooksResource {
  constructor(private readonly http: HttpClient) {}
  create(definition: Record<string, unknown>): Promise<WebhookCreated> {
    return this.http.request<WebhookCreated>('POST', '/api/v1/webhooks', { body: definition })
  }
  list(params: { limit?: number; offset?: number } = {}): Promise<Page<Webhook>> {
    return this.http.request<Page<Webhook>>('GET', '/api/v1/webhooks', { query: params })
  }
  get(webhookId: string): Promise<Webhook> {
    return this.http.request<Webhook>('GET', `/api/v1/webhooks/${webhookId}`)
  }
  update(webhookId: string, changes: Record<string, unknown>): Promise<Webhook> {
    return this.http.request<Webhook>('PATCH', `/api/v1/webhooks/${webhookId}`, {
      body: changes,
    })
  }
  delete(webhookId: string): Promise<Webhook> {
    return this.http.request<Webhook>('DELETE', `/api/v1/webhooks/${webhookId}`)
  }
  rotateSecret(webhookId: string): Promise<{ secret: string; previous_secret_expires_at: string }> {
    return this.http.request<{ secret: string; previous_secret_expires_at: string }>(
      'POST',
      `/api/v1/webhooks/${webhookId}/rotate-secret`,
    )
  }
  deliveries(webhookId: string, params: { status?: string; limit?: number; offset?: number } = {}): Promise<Page<WebhookDelivery>> {
    return this.http.request<Page<WebhookDelivery>>(
      'GET',
      `/api/v1/webhooks/${webhookId}/deliveries`,
      { query: params },
    )
  }
}

class ApiKeysResource {
  constructor(private readonly http: HttpClient) {}
  create(input: { name: string; scopes: string[]; expires_at?: string }): Promise<ApiKeyCreated> {
    return this.http.request<ApiKeyCreated>('POST', '/api/v1/api-keys', { body: input })
  }
  list(params: { limit?: number; offset?: number } = {}): Promise<Page<ApiKey>> {
    return this.http.request<Page<ApiKey>>('GET', '/api/v1/api-keys', { query: params })
  }
  revoke(keyId: string): Promise<ApiKey> {
    return this.http.request<ApiKey>('POST', `/api/v1/api-keys/${keyId}/revoke`)
  }
  rotate(keyId: string, input: Record<string, unknown> = {}): Promise<ApiKeyCreated> {
    return this.http.request<ApiKeyCreated>('POST', `/api/v1/api-keys/${keyId}/rotate`, {
      body: input,
    })
  }
}

export class Relay {
  private readonly http: HttpClient
  readonly jobs: JobsResource
  readonly queues: QueuesResource
  readonly workers: WorkersResource
  readonly schedules: SchedulesResource
  readonly workflows: WorkflowsResource
  readonly workflowExecutions: WorkflowExecutionsResource
  readonly attempts: AttemptsResource
  readonly deadLetters: DeadLettersResource
  readonly webhooks: WebhooksResource
  readonly apiKeys: ApiKeysResource

  constructor(options: RelayOptions = {}) {
    this.http = new HttpClient(options)
    this.jobs = new JobsResource(this.http)
    this.queues = new QueuesResource(this.http)
    this.workers = new WorkersResource(this.http)
    this.schedules = new SchedulesResource(this.http)
    this.workflows = new WorkflowsResource(this.http)
    this.workflowExecutions = new WorkflowExecutionsResource(this.http)
    this.attempts = new AttemptsResource(this.http)
    this.deadLetters = new DeadLettersResource(this.http)
    this.webhooks = new WebhooksResource(this.http)
    this.apiKeys = new ApiKeysResource(this.http)
  }
}
