'use client'

import Link from 'next/link'
import { useActionState } from 'react'

import { loginAction, signupAction, type AuthFormState } from '@/app/actions'

const initialState: AuthFormState = {}

export function AuthForm({
  mode,
  next,
}: {
  mode: 'login' | 'signup'
  next?: string
}) {
  const handler = mode === 'login' ? loginAction : signupAction
  const [state, action, pending] = useActionState(handler, initialState)

  return (
    <form action={action} className="space-y-4">
      {next ? <input type="hidden" name="next" value={next} /> : null}
      {mode === 'signup' ? (
        <label className="block space-y-1 text-xs text-muted-foreground">
          Display name
          <input
            name="display_name"
            required
            maxLength={100}
            autoComplete="name"
            className="block w-full rounded-lg border border-border bg-background/60 px-3 py-2 text-sm text-foreground backdrop-blur"
          />
        </label>
      ) : null}
      <label className="block space-y-1 text-xs text-muted-foreground">
        Email
        <input
          name="email"
          type="email"
          required
          autoComplete="email"
          className="block w-full rounded-lg border border-border bg-background/60 px-3 py-2 text-sm text-foreground backdrop-blur"
        />
      </label>
      <label className="block space-y-1 text-xs text-muted-foreground">
        Password
        <input
          name="password"
          type="password"
          required
          minLength={mode === 'signup' ? 12 : 1}
          maxLength={128}
          autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
          className="block w-full rounded-lg border border-border bg-background/60 px-3 py-2 text-sm text-foreground backdrop-blur"
        />
        {mode === 'signup' ? (
          <span className="block text-[11px] text-muted-foreground">
            At least 12 characters.
          </span>
        ) : null}
      </label>
      {mode === 'signup' ? (
        <label className="block space-y-1 text-xs text-muted-foreground">
          Invite code
          <input
            name="invite_code"
            maxLength={200}
            className="block w-full rounded-lg border border-border bg-background/60 px-3 py-2 text-sm text-foreground backdrop-blur"
          />
          <span className="block text-[11px] text-muted-foreground">
            Required after the first account when the deployment has a signup code.
          </span>
        </label>
      ) : null}

      {state.error ? (
        <p role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {state.error}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={pending}
        className="w-full rounded-lg bg-primary px-3 py-2 text-sm font-semibold text-primary-foreground shadow-[0_10px_30px_-18px_var(--color-primary)] disabled:opacity-50"
      >
        {pending
          ? mode === 'login'
            ? 'Signing in…'
            : 'Creating account…'
          : mode === 'login'
            ? 'Sign in'
            : 'Create account'}
      </button>

      <p className="text-center text-xs text-muted-foreground">
        {mode === 'login' ? (
          <>
            Need an account?{' '}
            <Link href="/signup" className="text-secondary hover:underline">
              Sign up
            </Link>
          </>
        ) : (
          <>
            Already have an account?{' '}
            <Link href="/login" className="text-secondary hover:underline">
              Sign in
            </Link>
          </>
        )}
      </p>
    </form>
  )
}
