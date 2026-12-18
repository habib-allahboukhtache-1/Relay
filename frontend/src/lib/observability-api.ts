import { fetchJson } from '@/lib/relay-api'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface Overview {
  window_seconds: number
  jobs_submitted: number
  jobs_completed: number
  jobs_failed: number
  jobs_retrying: number
  success_rate: number
  failure_rate: number
  queue_backlog: number
  active_workers: number
  worker_utilization: number
  avg_execution_ms: number
  active_alerts: number
  dead_letter_count: number
}

export interface MetricPoint {
  bucket: string
  value: number
}

export interface MetricSeries {
  metric: string
  window_seconds: number
  bucket_seconds: number
  points: MetricPoint[]
}

export interface MetricCatalogItem {
  name: string
  description: string
  unit: string
}

export interface QueueHealth {
  queue_id: string
  name: string
  is_active: boolean
  depth: number
  queued: number
  running: number
  retry_wait: number
  completed: number
  failed: number
  pending: number
  cancelled: number
  oldest_waiting_seconds: number | null
  avg_wait_ms: number | null
  failure_rate: number
  throughput: number
  available_capacity: number
  diagnostics: string[]
}

export interface WorkerHealth {
  id: string
  name: string
  status: string
  active_jobs: number
  max_concurrency: number
  utilization: number
  available_capacity: number
  completed: number
  failed: number
  avg_duration_ms: number | null
  disconnects: number
  last_heartbeat_at: string | null
}

export interface WorkflowHealth {
  status_counts: Record<string, number>
  executions_started: number
  executions_completed: number
  executions_failed: number
  executions_cancelled: number
  avg_duration_ms: number | null
}

export interface ApiPathPerformance {
  path_group: string
  requests: number
  errors: number
  error_rate: number
  avg_latency_ms: number
}

export interface ApiPerformance {
  window_seconds: number
  requests: number
  errors: number
  error_rate: number
  avg_latency_ms: number
  paths: ApiPathPerformance[]
}

export interface ComponentHealth {
  name: string
  status: string
  detail: string | null
  latency_ms: number | null
}

export interface SystemHealth {
  status: string
  generated_at: string
  components: ComponentHealth[]
}

export interface AlertInstance {
  id: string
  rule_id: string
  state: string
  value: number | null
  started_at: string
  last_evaluated_at: string
  resolved_at: string | null
  acknowledged_at: string | null
  notification_sent_at: string | null
}

export interface TraceSummary {
  trace_id: string
  started_at: string
  ended_at: string
  duration_ms: number
  span_count: number
  error_count: number
  root_name: string
  service: string
}

export interface TraceSpan {
  id: string
  trace_id: string
  span_id: string
  parent_span_id: string | null
  name: string
  service: string
  component: string | null
  kind: string
  status: string
  start_time: string
  end_time: string
  duration_ms: number
  attributes: Record<string, unknown>
  created_at: string
}

export interface TraceDetail {
  trace_id: string
  spans: TraceSpan[]
}

export interface JobLog {
  id: string
  job_id: string
  assignment_id: string | null
  worker_id: string | null
  source: string
  level: string
  message: string
  context: Record<string, unknown>
  trace_id: string | null
  event_time: string | null
  created_at: string
}

export async function fetchOverview(windowSeconds = 3600): Promise<Overview> {
  return fetchJson<Overview>(`/api/v1/observability/overview?window_seconds=${windowSeconds}`)
}

export async function fetchMetricCatalog(): Promise<MetricCatalogItem[]> {
  return fetchJson<MetricCatalogItem[]>('/api/v1/observability/metrics')
}

export async function fetchSeries(
  metric: string,
  windowSeconds = 3600,
  bucketSeconds = 60,
): Promise<MetricSeries> {
  return fetchJson<MetricSeries>(
    `/api/v1/observability/series?metric=${encodeURIComponent(metric)}&window_seconds=${windowSeconds}&bucket_seconds=${bucketSeconds}`,
  )
}

export async function fetchQueueHealth(): Promise<QueueHealth[]> {
  return fetchJson<QueueHealth[]>('/api/v1/observability/queues')
}

export async function fetchWorkerHealth(): Promise<WorkerHealth[]> {
  return fetchJson<WorkerHealth[]>('/api/v1/observability/workers')
}

export async function fetchWorkflowHealth(): Promise<WorkflowHealth> {
  return fetchJson<WorkflowHealth>('/api/v1/observability/workflows')
}

export async function fetchApiPerformance(): Promise<ApiPerformance> {
  return fetchJson<ApiPerformance>('/api/v1/observability/api')
}

export async function fetchSystemHealth(): Promise<SystemHealth> {
  return fetchJson<SystemHealth>('/api/v1/observability/health')
}

export async function fetchAlerts(): Promise<Page<AlertInstance>> {
  return fetchJson<Page<AlertInstance>>('/api/v1/alerts?limit=20')
}

export async function fetchTraces(): Promise<Page<TraceSummary>> {
  return fetchJson<Page<TraceSummary>>('/api/v1/traces?limit=20')
}

export async function fetchTrace(traceId: string): Promise<TraceDetail> {
  return fetchJson<TraceDetail>(`/api/v1/traces/${traceId}`)
}

export interface LogFilters {
  q?: string
  level?: string
  source?: string
  job_id?: string
  worker_id?: string
  trace_id?: string
  limit?: number
  offset?: number
}

export async function fetchLogs(filters: LogFilters = {}): Promise<Page<JobLog>> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return fetchJson<Page<JobLog>>(`/api/v1/logs?${params.toString()}`)
}
