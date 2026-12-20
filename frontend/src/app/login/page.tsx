import { AuthForm } from '@/components/auth-form'
import { RelayLogo } from '@/components/relay-logo'

export const dynamic = 'force-dynamic'

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>
}) {
  const params = await searchParams
  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="flex justify-center">
          <RelayLogo />
        </div>
        <div className="glass-panel rounded-2xl p-6">
          <div className="mb-5 space-y-1">
            <p className="technical-label">Control plane access</p>
            <h1 className="text-2xl font-semibold tracking-[-0.04em]">Welcome back</h1>
            <p className="text-sm text-muted-foreground">
              Sign in to the Relay operations console.
            </p>
          </div>
          <AuthForm mode="login" next={params.next} />
        </div>
        <p className="text-center text-[11px] leading-relaxed text-muted-foreground">
          Team console: every signed-in user operates the same Relay workspace.
        </p>
      </div>
    </main>
  )
}
