'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'

import {
  archiveSchedule,
  cancelJob,
  createApiKey,
  createSchedule,
  drainWorker,
  resumeWorker,
  retryJob,
  revokeApiKey,
  setQueueActive,
  setScheduleEnabled,
  updateSchedule,
  type ApiKeyCreated,
} from '@/lib/control-plane-api'
import {
  activateWorkflow,
  cancelWorkflow,
  createWorkflowVersion,
  pauseWorkflow,
  resumeWorkflow,
  startWorkflowExecution,
} from '@/lib/workflows-api'

function destination(returnTo: string, key: 'notice' | 'error', message: string): string {
  const url = new URL(returnTo || '/', 'http://relay.local')
  url.searchParams.set(key, message)
  return `${url.pathname}?${url.searchParams.toString()}`
}

async function runAction(
  formData: FormData,
  operation: () => Promise<unknown>,
  successMessage: string,
): Promise<never> {
  const returnTo = String(formData.get('return_to') || '/')
  try {
    await operation()
  } catch (error) {
    const message = error instanceof Error ? error.message : 'The operation failed.'
    redirect(destination(returnTo, 'error', message))
  }
  redirect(destination(returnTo, 'notice', successMessage))
}

export async function cancelJobAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => cancelJob(String(formData.get('job_id'))),
    'Cancellation confirmed by the control plane.',
  )
}

export async function retryJobAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => retryJob(String(formData.get('job_id'))),
    'A linked retry job was created.',
  )
}

export async function drainWorkerAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => drainWorker(String(formData.get('worker_id'))),
    'Worker is draining.',
  )
}

export async function resumeWorkerAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => resumeWorker(String(formData.get('worker_id'))),
    'Worker resumed.',
  )
}

export async function setQueueActiveAction(formData: FormData): Promise<never> {
  const active = String(formData.get('active')) === 'true'
  return runAction(
    formData,
    () => setQueueActive(String(formData.get('queue_id')), active),
    active ? 'Queue activated.' : 'Queue deactivated.',
  )
}

export async function setScheduleEnabledAction(formData: FormData): Promise<never> {
  const enabled = String(formData.get('enabled')) === 'true'
  return runAction(
    formData,
    () => setScheduleEnabled(String(formData.get('schedule_id')), enabled),
    enabled ? 'Schedule enabled.' : 'Schedule disabled.',
  )
}

export async function createScheduleAction(formData: FormData): Promise<never> {
  const kind = String(formData.get('kind') || 'CRON')
  const payload = {
    name: String(formData.get('name') || '').trim(),
    queue_id: String(formData.get('queue_id') || ''),
    task_type: String(formData.get('task_type') || '').trim(),
    payload: {},
    kind,
    timezone: String(formData.get('timezone') || 'UTC'),
    misfire_policy: String(formData.get('misfire_policy') || 'RUN_ONCE'),
    ...(kind === 'CRON'
      ? { cron_expression: String(formData.get('cron_expression') || '').trim() }
      : { interval_seconds: Number(formData.get('interval_seconds') || 60) }),
  }
  const returnTo = String(formData.get('return_to') || '/schedules')
  try {
    await createSchedule(payload)
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Schedule creation failed.'
    redirect(destination(returnTo, 'error', message))
  }
  redirect(destination(returnTo, 'notice', 'Schedule created.'))
}

export async function archiveScheduleAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => archiveSchedule(String(formData.get('schedule_id'))),
    'Schedule archived.',
  )
}

export async function updateScheduleAction(formData: FormData): Promise<never> {
  const scheduleId = String(formData.get('schedule_id'))
  const changes: Record<string, unknown> = {}
  for (const field of ['name', 'timezone', 'misfire_policy']) {
    const value = String(formData.get(field) || '').trim()
    if (value) changes[field] = value
  }
  const cron = String(formData.get('cron_expression') || '').trim()
  const interval = String(formData.get('interval_seconds') || '').trim()
  if (cron) changes.cron_expression = cron
  if (interval) changes.interval_seconds = Number(interval)
  return runAction(
    formData,
    () => updateSchedule(scheduleId, changes),
    'Schedule updated.',
  )
}

export async function revokeApiKeyAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => revokeApiKey(String(formData.get('key_id'))),
    'API key revoked.',
  )
}

export interface CreateApiKeyState {
  secret?: string
  prefix?: string
  error?: string
}

export async function createApiKeyAction(
  _previous: CreateApiKeyState,
  formData: FormData,
): Promise<CreateApiKeyState> {
  const name = String(formData.get('name') || '').trim()
  const scopes = formData.getAll('scopes').map(String)
  if (!name) return { error: 'Key name is required.' }
  if (scopes.length === 0) return { error: 'Select at least one scope.' }
  try {
    const created: ApiKeyCreated = await createApiKey({ name, scopes })
    revalidatePath('/settings')
    return { secret: created.secret, prefix: created.key_prefix }
  } catch (error) {
    return { error: error instanceof Error ? error.message : 'Key creation failed.' }
  }
}


export async function activateWorkflowAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => activateWorkflow(String(formData.get('workflow_id'))),
    'Workflow activated.',
  )
}

export async function startWorkflowAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => startWorkflowExecution(String(formData.get('workflow_id'))),
    'Workflow execution started.',
  )
}

export async function pauseWorkflowAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => pauseWorkflow(String(formData.get('workflow_id'))),
    'Workflow orchestration paused.',
  )
}

export async function resumeWorkflowAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => resumeWorkflow(String(formData.get('workflow_id'))),
    'Workflow orchestration resumed.',
  )
}

export async function cancelWorkflowAction(formData: FormData): Promise<never> {
  return runAction(
    formData,
    () => cancelWorkflow(String(formData.get('workflow_id'))),
    'Workflow cancelled and active jobs asked to stop.',
  )
}

export async function createWorkflowVersionAction(formData: FormData): Promise<never> {
  const workflowId = String(formData.get('workflow_id'))
  const returnTo = String(formData.get('return_to') || `/workflows/${workflowId}`)
  let definition: Record<string, unknown>
  try {
    definition = JSON.parse(String(formData.get('definition') || '{}')) as Record<string, unknown>
  } catch {
    redirect(destination(returnTo, 'error', 'Definition is not valid JSON.'))
  }
  try {
    await createWorkflowVersion(workflowId, definition)
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Version creation failed.'
    redirect(destination(returnTo, 'error', message))
  }
  redirect(destination(returnTo, 'notice', 'A new workflow version was saved.'))
}
