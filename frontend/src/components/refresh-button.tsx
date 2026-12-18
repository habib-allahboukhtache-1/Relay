'use client'

import { useRouter } from 'next/navigation'
import { useTransition } from 'react'

export function RefreshButton({ label = 'Refresh' }: { label?: string }) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  return (
    <button
      type="button"
      onClick={() => startTransition(() => router.refresh())}
      disabled={pending}
      className="rounded-sm border border-border bg-surface-raised px-3 py-1.5 text-sm transition-colors hover:border-primary/50 disabled:opacity-50"
    >
      {pending ? 'Refreshing…' : label}
    </button>
  )
}
