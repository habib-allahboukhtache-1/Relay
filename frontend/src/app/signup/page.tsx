import { AuthForm } from '@/components/auth-form'
import { RelayLogo } from '@/components/relay-logo'

export const dynamic = 'force-dynamic'

export default function SignupPage() {
  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="flex justify-center">
          <RelayLogo />
        </div>
        <div className="glass-panel rounded-2xl p-6">
          <div className="mb-5 space-y-1">
            <p className="technical-label">Create access</p>
            <h1 className="text-2xl font-semibold tracking-[-0.04em]">Join the console</h1>
            <p className="text-sm text-muted-foreground">
              Create an account to start using Relay. Signup is open — no invite
              code required.
            </p>
          </div>
          <AuthForm mode="signup" />
        </div>
        <p className="text-center text-[11px] leading-relaxed text-muted-foreground">
          Each account gets its own isolated workspace — your queues, jobs, and keys stay yours.
        </p>
      </div>
    </main>
  )
}
