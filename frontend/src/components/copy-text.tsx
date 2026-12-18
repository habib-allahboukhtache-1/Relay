'use client'

import { useState } from 'react'

export function CopyText({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(value)
        setCopied(true)
      }}
      title={`Copy ${value}`}
      className="rounded-sm border border-border px-2 py-0.5 text-[10px] text-muted-foreground hover:bg-surface-raised hover:text-foreground"
    >
      {copied ? 'Copied' : label}
    </button>
  )
}
