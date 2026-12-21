'use client'

import { useActionState } from 'react'

import { createQueueAction, type CreateQueueState } from '@/app/actions'

const initialState: CreateQueueState = {}

export function CreateQueueForm() {
  const [state, action, pending] = useActionState(createQueueAction, initialState)

  return (
    <form action={action} className="glass-card space-y-3 rounded-lg p-4">
      <h3 className="text-sm font-semibold">Create a queue</h3>
      <label className="block space-y-1 text-xs text-muted-foreground">
        Name
        <input
          name="name"
          required
          maxLength={100}
          className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"
          placeholder="email-delivery"
          aria-describedby="queue-name-hint"
        />
        <span id="queue-name-hint" className="block text-[11px] text-muted-foreground/80">
          Lowercase letters, numbers, hyphens, or underscores.
        </span>
      </label>
      <label className="block space-y-1 text-xs text-muted-foreground">
        Description <span className="text-muted-foreground/70">(optional)</span>
        <input
          name="description"
          maxLength={1000}
          className="block w-full rounded-sm border border-border bg-background px-2 py-1.5 text-sm text-foreground"
          placeholder="What this queue is used for"
        />
      </label>
      <button
        type="submit"
        disabled={pending}
        className="rounded-sm bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {pending ? 'Creating…' : 'Create queue'}
      </button>

      {state.error ? (
        <p role="alert" className="text-sm text-destructive">
          {state.error}
        </p>
      ) : null}
      {state.queueName && !state.error ? (
        <p role="status" className="text-sm text-primary">
          Queue &ldquo;{state.queueName}&rdquo; created.
        </p>
      ) : null}
    </form>
  )
}