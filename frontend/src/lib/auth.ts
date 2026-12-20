import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'

import { API_URL, REQUEST_TIMEOUT_MS } from '@/lib/relay-api'

export const SESSION_COOKIE = 'relay_session'

export interface AuthUser {
  id: string
  email: string
  display_name: string
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

export async function getSessionToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value
}

export async function fetchCurrentUser(): Promise<AuthUser | null> {
  const token = await getSessionToken()
  if (!token) return null
  try {
    const response = await fetch(`${API_URL}/api/v1/auth/me`, {
      cache: 'no-store',
      headers: { Cookie: `${SESSION_COOKIE}=${token}` },
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    })
    if (!response.ok) return null
    return (await response.json()) as AuthUser
  } catch {
    return null
  }
}

export async function requireUser(): Promise<AuthUser> {
  const user = await fetchCurrentUser()
  if (!user) redirect('/login')
  return user
}
