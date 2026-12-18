export interface ReadinessDetail {
  status: string
  latency_ms: number | null
  error: string | null
}

export interface ReadinessResponse {
  status: string
  checks: Record<string, ReadinessDetail>
}

export type ControlPlaneState =
  | { kind: 'ready'; data: ReadinessResponse }
  | { kind: 'degraded'; data: ReadinessResponse }
  | { kind: 'unreachable'; message: string }

const API_URL = process.env.RELAY_API_URL ?? 'http://localhost:8000'

export async function fetchControlPlaneState(): Promise<ControlPlaneState> {
  try {
    const response = await fetch(`${API_URL}/health/ready`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(5000),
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
