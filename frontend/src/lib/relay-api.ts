import { cookies } from 'next/headers'

export interface ReadinessDetail {
  status: string
  latency_ms: number | null
  error: string | null
}

export interface ReadinessResponse {
  status: string
  checks: Record<string, ReadinessDetail>
}

export interface EngineSnapshot {
  queues: number
  jobs: number
  queued: number
  running: number
}

export type ControlPlaneState =
  | { kind: 'ready'; data: ReadinessResponse }
  | { kind: 'degraded'; data: ReadinessResponse }
  | { kind: 'unreachable'; message: string }

export const API_URL = process.env.RELAY_API_URL ?? 'http://localhost:8000'
export const REQUEST_TIMEOUT_MS = Number(process.env.RELAY_API_TIMEOUT_MS ?? 5000)

export const SESSION_COOKIE = 'relay_session'

/**
 * Request-scoped API authentication. When a browser session cookie is present
 * the request is forwarded as that user's session token, so the control plane
 * returns only their own scoped resources. The RELAY_API_KEY env var remains
 * a fallback for server-side contexts without a session (scripts, CI).
 */
export async function apiHeaders(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const headers = { ...extra }
  const token = (await cookies()).get(SESSION_COOKIE)?.value
  if (token) {
    headers.Authorization = `Bearer ${token}`
  } else {
    const key = process.env.RELAY_API_KEY
    if (key) headers['X-API-Key'] = key
  }
  return headers
}

export async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    cache: 'no-store',
    headers: await apiHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  if (!response.ok) {
    throw new Error(`Relay API returned ${response.status} for ${path}`)
  }
  return (await response.json()) as T
}

export async function fetchControlPlaneState(): Promise<ControlPlaneState> {
  try {
    const response = await fetch(`${API_URL}/health/ready`, {
      cache: 'no-store',
      headers: await apiHeaders(),
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    })
    const data = (await response.json()) as ReadinessResponse
    return response.ok && data.status === 'healthy'
      ? { kind: 'ready', data }
      : { kind: 'degraded', data }
  } catch {
    return {
      kind: 'unreachable',
      message: 'The Relay API did not respond. Start the control plane and reload.',
    }
  }
}

interface PageTotal {
  total: number
}

export async function fetchEngineSnapshot(): Promise<EngineSnapshot | null> {
  try {
    const [queues, jobs, queued, running] = await Promise.all([
      fetchJson<PageTotal>('/api/v1/queues?limit=1'),
      fetchJson<PageTotal>('/api/v1/jobs?limit=1'),
      fetchJson<PageTotal>('/api/v1/jobs?status=QUEUED&limit=1'),
      fetchJson<PageTotal>('/api/v1/jobs?status=RUNNING&limit=1'),
    ])
    return {
      queues: queues.total,
      jobs: jobs.total,
      queued: queued.total,
      running: running.total,
    }
  } catch {
    return null
  }
}
