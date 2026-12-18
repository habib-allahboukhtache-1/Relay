import { fetchJson } from '@/lib/relay-api'

export type WorkflowStatus =
  | 'DRAFT'
  | 'ACTIVE'
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED'
  | 'PAUSED'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface Workflow {
  id: string
  name: string
  description: string | null
  status: WorkflowStatus
  failure_strategy: 'FAIL_FAST' | 'CONTINUE' | 'IGNORE_OPTIONAL_FAILURES'
  metadata: Record<string, unknown> | null
  latest_version: number
  activated_at: string | null
  created_at: string
  updated_at: string
}

export interface WorkflowExecution {
  id: string
  workflow_id: string
  workflow_version_id: string
  version_number: number
  status: 'RUNNING' | 'PAUSED' | 'COMPLETED' | 'FAILED' | 'CANCELLED'
  failure_strategy: string
  parameters: Record<string, unknown>
  started_at: string | null
  completed_at: string | null
  paused_at: string | null
  cancelled_at: string | null
  failure_reason: string | null
  error: Record<string, unknown> | null
  created_at: string
  updated_at: string
}

export type StepStatus =
  | 'PENDING'
  | 'SCHEDULED'
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'SKIPPED'
  | 'CANCELLED'

export interface WorkflowGraphNode {
  id: string
  name: string
  task_type: string
  status: StepStatus | null
}

export interface WorkflowGraphEdge {
  source: string
  target: string
}

export interface WorkflowGraph {
  workflow_id: string
  version: number
  nodes: WorkflowGraphNode[]
  edges: WorkflowGraphEdge[]
}

export async function fetchWorkflows(): Promise<Page<Workflow>> {
  return fetchJson<Page<Workflow>>('/api/v1/workflows?limit=100')
}

export async function fetchWorkflow(workflowId: string): Promise<Workflow> {
  return fetchJson<Workflow>(`/api/v1/workflows/${workflowId}`)
}

export async function fetchWorkflowExecutions(
  workflowId: string,
): Promise<Page<WorkflowExecution>> {
  return fetchJson<Page<WorkflowExecution>>(
    `/api/v1/workflows/${workflowId}/executions?limit=20`,
  )
}

export async function fetchWorkflowGraph(
  workflowId: string,
  executionId?: string,
): Promise<WorkflowGraph> {
  const query = executionId ? `?execution_id=${executionId}` : ''
  return fetchJson<WorkflowGraph>(`/api/v1/workflows/${workflowId}/graph${query}`)
}
