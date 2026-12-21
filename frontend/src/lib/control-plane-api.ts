import { API_URL, apiHeaders, fetchJson, REQUEST_TIMEOUT_MS } from '@/lib/relay-api'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export class RelayAPIError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
  ) {
    super(message)
  }
}

export interface Job {
  id: string
  name: string
  task_type: string
  queue_id: string
  status: string
  priority: number
  payload: unknown
  metadata: Record<string, unknown> | null
  attempt_count: number
  retry_policy: Record<string, unknown>
  next_retry_at: string | null
  cancel_requested_at: string | null
  failure_reason: string | null
  result: unknown
  error: Record<string, unknown> | null
  created_at: string
  updated_at: string
  started_at: string | null
  completed_at: string | null
  cancelled_at: string | null
  duration_ms: number | null
  replayed_from_job_id: string | null
  dependency_state: string
  dependency_condition: string
  external_reference_id: string | null
  timeout_seconds: number | null
}

export interface Assignment {
  id: string
  job_id: string
  worker_id: string
  attempt_number: number
  status: string
  claimed_at: string
  lease_expires_at: string
  deadline_at: string | null
  finished_at: string | null
  failure_reason: string | null
  error_category: string | null
  duration_ms: number | null
  execution_metadata: Record<string, unknown> | null
  result: unknown
  error: Record<string, unknown> | null
}

export interface Queue {
  id: string
  name: string
  description: string | null
  is_active: boolean
  default_priority: number
  default_timeout_seconds: number | null
  default_retry_policy: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface QueueStats {
  queue_id: string
  name: string
  is_active: boolean
  total_jobs: number
  counts: Record<string, number>
}

export interface Worker {
  id: string
  name: string
  hostname: string
  version: string
  status: string
  max_concurrency: number
  active_jobs: number
  available_capacity: number
  supported_queues: string[]
  metadata: Record<string, unknown> | null
  draining_requested: boolean
  registered_at: string
  last_heartbeat_at: string | null
  last_activity_at: string | null
  deregistered_at: string | null
}

export interface Schedule {
  id: string
  name: string
  queue_id: string
  task_type: string
  kind: string
  interval_seconds: number | null
  cron_expression: string | null
  timezone: string
  next_run_at: string
  last_run_at: string | null
  enabled: boolean
  misfire_policy: string
  catch_up_limit: number
  execution_count: number
  archived_at: string | null
  created_at: string
}

export interface ScheduleExecution {
  id: string
  schedule_id: string
  occurrence_at: string
  job_id: string | null
  status: string
  misfired: boolean
  missed_count: number
  created_at: string
}

export interface ApiKey {
  id: string
  name: string
  description: string | null
  key_prefix: string
  scopes: string[]
  expires_at: string | null
  revoked_at: string | null
  last_used_at: string | null
  created_at: string
}

export interface ApiKeyCreated extends ApiKey {
  secret: string
}

export interface Webhook {
  id: string
  name: string
  description: string | null
  url: string
  events: string[]
  enabled: boolean
  timeout_seconds: number
  max_attempts: number
  last_success_at: string | null
  last_failure_at: string | null
  created_at: string
}

export interface WebhookDelivery {
  id: string
  endpoint_id: string
  event_id: string
  event_type: string
  status: string
  attempt_count: number
  next_attempt_at: string | null
  last_attempt_at: string | null
  delivered_at: string | null
  response_status: number | null
  response_body: string | null
  error: string | null
  created_at: string
}

type QueryValue = string | number | boolean | null | undefined | string[]

function queryString(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (Array.isArray(value)) {
      for (const item of value) search.append(key, item)
    } else if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  }
  const encoded = search.toString()
  return encoded ? `?${encoded}` : ''
}

export async function relayMutation<T>(
  path: string,
  method: 'POST' | 'PATCH' | 'DELETE' = 'POST',
  body?: unknown,
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method,
    cache: 'no-store',
    headers: await apiHeaders(body === undefined ? {} : { 'Content-Type': 'application/json' }),
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  if (!response.ok) {
    let detail = `Relay API returned ${response.status}`
    let code = 'api_error'
    try {
      const problem = (await response.json()) as { detail?: string; code?: string }
      detail = problem.detail ?? detail
      code = problem.code ?? code
    } catch {
      // Keep the status-based message.
    }
    throw new RelayAPIError(detail, response.status, code)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function fetchJobs(filters: {
  status?: string
  queue_id?: string
  priority?: number
  worker_id?: string
  created_after?: string
  created_before?: string
  q?: string
  order_by?: string
  limit?: number
  offset?: number
} = {}): Promise<Page<Job>> {
  return fetchJson<Page<Job>>(`/api/v1/jobs${queryString(filters)}`)
}

export function fetchJob(jobId: string): Promise<Job> {
  return fetchJson<Job>(`/api/v1/jobs/${jobId}`)
}

export function fetchJobAttempts(jobId: string): Promise<Page<Assignment>> {
  return fetchJson<Page<Assignment>>(`/api/v1/jobs/${jobId}/attempts?limit=100`)
}

export function fetchJobLogs(jobId: string): Promise<Page<Record<string, unknown>>> {
  return fetchJson<Page<Record<string, unknown>>>(`/api/v1/jobs/${jobId}/logs?limit=100`)
}

export function cancelJob(jobId: string): Promise<Job> {
  return relayMutation<Job>(`/api/v1/jobs/${jobId}/cancel`)
}

export function retryJob(jobId: string): Promise<Job> {
  return relayMutation<Job>(`/api/v1/jobs/${jobId}/retry`)
}

export function fetchQueues(params: {
  q?: string
  is_active?: boolean
  limit?: number
  offset?: number
} = {}): Promise<Page<Queue>> {
  return fetchJson<Page<Queue>>(`/api/v1/queues${queryString(params)}`)
}

export function fetchQueue(queueId: string): Promise<Queue> {
  return fetchJson<Queue>(`/api/v1/queues/${queueId}`)
}

export function createQueue(input: {
  name: string
  description?: string
}): Promise<Queue> {
  return relayMutation<Queue>('/api/v1/queues', 'POST', input)
}

export function fetchQueueStats(queueId: string): Promise<QueueStats> {
  return fetchJson<QueueStats>(`/api/v1/queues/${queueId}/stats`)
}

export function fetchAllQueueStats(): Promise<QueueStats[]> {
  return fetchJson<QueueStats[]>('/api/v1/queues/statistics')
}

export function fetchQueueJobs(
  queueId: string,
  params: { status?: string; order_by?: string; limit?: number; offset?: number } = {},
): Promise<Page<Job>> {
  return fetchJson<Page<Job>>(`/api/v1/queues/${queueId}/jobs${queryString(params)}`)
}

export function setQueueActive(queueId: string, active: boolean): Promise<Queue> {
  return relayMutation<Queue>(`/api/v1/queues/${queueId}/${active ? 'activate' : 'deactivate'}`)
}

export function fetchWorkers(params: {
  status?: string
  q?: string
  limit?: number
  offset?: number
} = {}): Promise<Page<Worker>> {
  return fetchJson<Page<Worker>>(`/api/v1/workers${queryString(params)}`)
}

export function fetchWorker(workerId: string): Promise<Worker> {
  return fetchJson<Worker>(`/api/v1/workers/${workerId}`)
}

export function fetchWorkerAssignments(workerId: string): Promise<Page<Assignment>> {
  return fetchJson<Page<Assignment>>(`/api/v1/workers/${workerId}/assignments?limit=100`)
}

export function fetchAssignments(params: {
  job_id?: string
  job_ids?: string[]
  worker_id?: string
  status?: string
  limit?: number
  offset?: number
} = {}): Promise<Page<Assignment>> {
  return fetchJson<Page<Assignment>>(`/api/v1/assignments${queryString(params)}`)
}

export function drainWorker(workerId: string): Promise<Worker> {
  return relayMutation<Worker>(`/api/v1/workers/${workerId}/drain`)
}

export function resumeWorker(workerId: string): Promise<Worker> {
  return relayMutation<Worker>(`/api/v1/workers/${workerId}/resume`)
}

export function fetchSchedules(params: { limit?: number; offset?: number } = {}): Promise<Page<Schedule>> {
  return fetchJson<Page<Schedule>>(`/api/v1/schedules${queryString(params)}`)
}

export function createSchedule(input: Record<string, unknown>): Promise<Schedule> {
  return relayMutation<Schedule>('/api/v1/schedules', 'POST', input)
}

export function updateSchedule(
  scheduleId: string,
  changes: Record<string, unknown>,
): Promise<Schedule> {
  return relayMutation<Schedule>(`/api/v1/schedules/${scheduleId}`, 'PATCH', changes)
}

export function fetchSchedule(scheduleId: string): Promise<Schedule> {
  return fetchJson<Schedule>(`/api/v1/schedules/${scheduleId}`)
}

export function fetchScheduleExecutions(
  scheduleId: string,
  params: { limit?: number; offset?: number } = {},
): Promise<Page<ScheduleExecution>> {
  return fetchJson<Page<ScheduleExecution>>(
    `/api/v1/schedules/${scheduleId}/executions${queryString(params)}`,
  )
}

export function fetchNextOccurrences(scheduleId: string, count = 5): Promise<{ occurrences: string[] }> {
  return fetchJson<{ occurrences: string[] }>(
    `/api/v1/schedules/${scheduleId}/next-occurrences?count=${count}`,
  )
}

export function setScheduleEnabled(scheduleId: string, enabled: boolean): Promise<Schedule> {
  return relayMutation<Schedule>(
    `/api/v1/schedules/${scheduleId}/${enabled ? 'enable' : 'disable'}`,
  )
}

export function archiveSchedule(scheduleId: string): Promise<Schedule> {
  return relayMutation<Schedule>(`/api/v1/schedules/${scheduleId}`, 'DELETE')
}

export function fetchApiKeys(params: { limit?: number; offset?: number } = {}): Promise<Page<ApiKey>> {
  return fetchJson<Page<ApiKey>>(`/api/v1/api-keys${queryString(params)}`)
}

export function createApiKey(input: {
  name: string
  scopes: string[]
  description?: string
}): Promise<ApiKeyCreated> {
  return relayMutation<ApiKeyCreated>('/api/v1/api-keys', 'POST', input)
}

export function revokeApiKey(keyId: string): Promise<ApiKey> {
  return relayMutation<ApiKey>(`/api/v1/api-keys/${keyId}/revoke`)
}

export function fetchWebhooks(params: { limit?: number; offset?: number } = {}): Promise<Page<Webhook>> {
  return fetchJson<Page<Webhook>>(`/api/v1/webhooks${queryString(params)}`)
}

export function fetchWebhookDeliveries(
  webhookId: string,
  params: { limit?: number; offset?: number } = {},
): Promise<Page<WebhookDelivery>> {
  return fetchJson<Page<WebhookDelivery>>(
    `/api/v1/webhooks/${webhookId}/deliveries${queryString(params)}`,
  )
}
