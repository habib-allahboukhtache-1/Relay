'use client'

import { useActionState, useState } from 'react'

import { createApiKeyAction, type CreateApiKeyState } from '@/app/actions'

const SCOPES = [
  'jobs:read',
  'jobs:write',
  'queues:read',
  'queues:write',
  'workers:read',
  'workers:write',
  'schedules:read',
  'schedules:write',
  'workflows:read',
  'workflows:write',
  'observability:read',
  'alerts:manage',
  'webhooks:manage',
  'api_keys:manage',
  'analytics:read',
]

const initialState: CreateApiKeyState = {}

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(value)
        setCopied(true)
      }}
      className="rounded-sm border border-border px-2 py-1 text-xs hover:bg-surface-raised"
    >
      {copied ? 'Copied' : 'Copy'}
    </button>
  )
}

export function CreateApiKeyForm() {
  const [state, action, pending] = useActionState(createApiKeyAction, initialState)

  return (
    <form action={action} className="space-y-3 rounded-md border border-border bg-surface p-4">
      <h3 className="text-sm font-semibold">Create an API key</h3>
      <label className="block space-y-1 text-xs text-muted-foreground">
        Name
        <input
          name="name"
          required
          maxLength={100}
          className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"
          placeholder="ci-deployment"
        />
      </label>
      <fieldset className="space-y-2">
        <legend className="text-xs text-muted-foreground">Scopes</legend>
        <div className="grid gap-1 sm:grid-cols-3">
          {SCOPES.map((scope) => (
            <label key={scope} className="flex items-center gap-2 font-mono text-[11px]">
              <input type="checkbox" name="scopes" value={scope} />
              {scope}
            </label>
          ))}
        </div>
      </fieldset>
      <button
        type="submit"
        disabled={pending}
        className="rounded-sm bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {pending ? 'Creating…' : 'Create key'}
      </button>

      {state.error ? <p role="alert" className="text-sm text-destructive">{state.error}</p> : null}
      {state.secret ? (
        <div className="space-y-2 rounded-md border border-warning/50 bg-warning/10 p-3">
          <p className="text-xs font-medium text-warning">
            Copy this secret now. Relay will not show it again.
          </p>
          <div className="flex items-start gap-2">
            <code className="min-w-0 flex-1 break-all rounded bg-background p-2 font-mono text-[11px]">
              {state.secret}
            </code>
            <CopyButton value={state.secret} />
          </div>
          <p className="font-mono text-[11px] text-muted-foreground">
            Prefix: {state.prefix}
          </p>
        </div>
      ) : null}
    </form>
  )
}
