'use server'

import { revalidatePath } from 'next/cache'
import { cookies, headers } from 'next/headers'
import { redirect } from 'next/navigation'

import { SESSION_COOKIE } from '@/lib/auth'
import { API_URL, REQUEST_TIMEOUT_MS } from '@/lib/relay-api'

import {
  archiveSchedule,
  cancelJob,
  createApiKey,
  createQueue,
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

export interface CreateQueueState {
  queueName?: string
  error?: string
}

// Mirrors the backend QueueCreate.name pattern so users get a clear message
// before the request instead of an opaque 422.
const QUEUE_NAME_PATTERN = /^[a-z0-9][a-z0-9_-]*$/

export async function createQueueAction(
  _previous: CreateQueueState,
  formData: FormData,
): Promise<CreateQueueState> {
  const name = String(formData.get('name') || '').trim()
  const description = String(formData.get('description') || '').trim()
  if (!name) return { error: 'Queue name is required.' }
  if (!QUEUE_NAME_PATTERN.test(name)) {
    return {
      error: 'Use lowercase letters, numbers, hyphens, or underscores, starting with a letter or number.',
    }
  }
  try {
    const queue = await createQueue({ name, ...(description ? { description } : {}) })
    revalidatePath('/onboarding')
    revalidatePath('/queues')
    revalidatePath('/')
    return { queueName: queue.name }
  } catch (error) {
    return { error: error instanceof Error ? error.message : 'Queue creation failed.' }
  }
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
    revalidatePath('/onboarding')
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


export interface AuthFormState {
  error?: string
}

interface AuthResponse {
  session_token: string
  expires_at: string
}

async function callAuth(path: 'login' | 'signup', body: Record<string, unknown>): Promise<AuthResponse> {
  const response = await fetch(`${API_URL}/api/v1/auth/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    cache: 'no-store',
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  if (!response.ok) {
    let detail = `Relay authentication returned ${response.status}.`
    try {
      const problem = (await response.json()) as { detail?: string }
      detail = problem.detail ?? detail
    } catch {
      // Keep the status-based message.
    }
    throw new Error(detail)
  }
  return (await response.json()) as AuthResponse
}

async function setSessionCookie(token: string, expiresAt: string): Promise<void> {
  const requestHeaders = await headers()
  const secure = (requestHeaders.get('x-forwarded-proto') ?? 'http') === 'https'
  const maxAge = Math.max(
    60,
    Math.floor((new Date(expiresAt).getTime() - Date.now()) / 1000),
  )
  ;(await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    sameSite: 'lax',
    secure,
    path: '/',
    maxAge,
  })
}

function safeNext(value: FormDataEntryValue | null): string {
  const next = String(value || '/')
  return next.startsWith('/') && !next.startsWith('//') ? next : '/'
}

export async function loginAction(
  _previous: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  try {
    const result = await callAuth('login', {
      email: String(formData.get('email') || ''),
      password: String(formData.get('password') || ''),
    })
    await setSessionCookie(result.session_token, result.expires_at)
  } catch (error) {
    return { error: error instanceof Error ? error.message : 'Login failed.' }
  }
  redirect(safeNext(formData.get('next')))
}

export async function signupAction(
  _previous: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  try {
    const result = await callAuth('signup', {
      email: String(formData.get('email') || ''),
      password: String(formData.get('password') || ''),
      display_name: String(formData.get('display_name') || ''),
    })
    await setSessionCookie(result.session_token, result.expires_at)
  } catch (error) {
    return { error: error instanceof Error ? error.message : 'Signup failed.' }
  }
  redirect('/onboarding')
}

export async function logoutAction(): Promise<never> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value
  if (token) {
    try {
      await fetch(`${API_URL}/api/v1/auth/logout`, {
        method: 'POST',
        headers: { Cookie: `${SESSION_COOKIE}=${token}` },
        cache: 'no-store',
        signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
      })
    } catch {
      // Local cookie removal is still the correct outcome.
    }
  }
  ;(await cookies()).delete(SESSION_COOKIE)
  redirect('/login')
}
