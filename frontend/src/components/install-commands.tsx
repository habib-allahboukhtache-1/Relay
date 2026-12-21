'use client'

import { useState } from 'react'

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(value)
        setCopied(true)
      }}
      className="shrink-0 rounded-sm border border-border px-2 py-1 text-xs hover:bg-surface-raised"
    >
      {copied ? 'Copied' : 'Copy'}
    </button>
  )
}

const COMMANDS = [
  { label: 'Python', command: 'pip install relay-queue' },
  { label: 'Node.js', command: 'npm install relay-queue' },
]

export function InstallCommands() {
  return (
    <div className="space-y-2">
      {COMMANDS.map(({ label, command }) => (
        <div
          key={label}
          className="flex items-center justify-between gap-3 rounded-md border border-border bg-background/60 px-3 py-2"
        >
          <div className="min-w-0">
            <p className="technical-label">{label}</p>
            <code className="block truncate font-mono text-xs text-foreground">{command}</code>
          </div>
          <CopyButton value={command} />
        </div>
      ))}
    </div>
  )
}