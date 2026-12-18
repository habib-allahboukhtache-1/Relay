export type JsonObject = Record<string, unknown>

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface Job {
  id: string
  name: string
  task_type: string
  queue_id: string
  status: string
  priority: number
  payload: unknown
  metadata: JsonObject | null
  attempt_count: number
  retry_policy: JsonObject
  next_retry_at: string | null
  cancel_requested_at: string | null
  failure_reason: string | null
  result: unknown
  error: JsonObject | null
  created_at: string
  updated_at: string
}

export interface Queue {
  id: string
  name: string
  description: string | null
  is_active: boolean
  default_priority: number
  default_timeout_seconds: number | null
  default_retry_policy: JsonObject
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
  metadata: JsonObject | null
  draining_requested: boolean
  registered_at: string
  last_heartbeat_at: string | null
  deregistered_at: string | null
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
  execution_metadata: JsonObject | null
  result: unknown
  error: JsonObject | null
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
  created_at: string
  updated_at: string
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

export interface Workflow {
  id: string
  name: string
  description: string | null
  status: string
  failure_strategy: string
  latest_version: number
  created_at: string
  updated_at: string
}

export interface WorkflowExecution {
  id: string
  workflow_id: string
  workflow_version_id: string
  version_number: number
  status: string
  failure_strategy: string
  parameters: JsonObject
  started_at: string | null
  completed_at: string | null
  paused_at: string | null
  cancelled_at: string | null
  failure_reason: string | null
  error: JsonObject | null
}

export interface WorkflowStepExecution {
  id: string
  workflow_execution_id: string
  step_id: string
  name: string
  task_type: string
  status: string
  optional: boolean
  job_id: string | null
  condition_result: boolean | null
  output: unknown
  error: JsonObject | null
  scheduled_at: string | null
  started_at: string | null
  completed_at: string | null
}

export interface WorkflowExecutionDetail {
  execution: WorkflowExecution
  definition: JsonObject
  steps: WorkflowStepExecution[]
}

export interface WorkflowGraphNode {
  id: string
  name: string
  task_type: string
  status: string | null
}

export interface WorkflowGraph {
  workflow_id: string
  version: number
  nodes: WorkflowGraphNode[]
  edges: { source: string; target: string }[]
}

export interface DeadLetter {
  id: string
  job_id: string
  reason: string
  final_failure_reason: string | null
  error_category: string | null
  dead_lettered_at: string
  requeued_job_id: string | null
  discarded_at: string | null
}

export interface Webhook {
  id: string
  name: string
  url: string
  events: string[]
  enabled: boolean
  timeout_seconds: number
  max_attempts: number
  last_success_at: string | null
  last_failure_at: string | null
  created_at: string
}

export interface WebhookCreated extends Webhook {
  secret: string
}

export interface WebhookDelivery {
  id: string
  endpoint_id: string
  event_id: string
  event_type: string
  payload: JsonObject
  status: string
  attempt_count: number
  next_attempt_at: string | null
  last_attempt_at: string | null
  delivered_at: string | null
  response_status: number | null
  error: string | null
}

export interface ApiKey {
  id: string
  name: string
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
