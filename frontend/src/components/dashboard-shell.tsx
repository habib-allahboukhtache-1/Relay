import { AppShell } from '@/components/app-shell'
import { requireUser } from '@/lib/auth'

export async function DashboardShell({ children }: { children: React.ReactNode }) {
  const user = await requireUser()
  return <AppShell user={user}>{children}</AppShell>
}
