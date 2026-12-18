'use client'

import { useId, useRef } from 'react'

import { cn } from '@/lib/utils'

export function ConfirmSubmit({
  label,
  title,
  description,
  confirmLabel = 'Confirm',
  tone = 'default',
}: {
  label: string
  title: string
  description: string
  confirmLabel?: string
  tone?: 'default' | 'danger'
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  return (
    <>
      <button
        type="button"
        onClick={() => dialogRef.current?.showModal()}
        className={cn(
          'rounded-sm border px-3 py-1.5 text-sm transition-colors',
          tone === 'danger'
            ? 'border-destructive/40 text-destructive hover:bg-destructive/10'
            : 'border-border bg-surface-raised hover:border-primary/50',
        )}
      >
        {label}
      </button>
      <dialog
        ref={dialogRef}
        aria-labelledby={titleId}
        className="m-auto w-full max-w-md rounded-md border border-border bg-surface p-5 text-foreground shadow-xl backdrop:bg-black/60"
      >
        <h2 id={titleId} className="text-base font-semibold">
          {title}
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{description}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            className="rounded-sm border border-border px-3 py-1.5 text-sm hover:bg-surface-raised"
          >
            Cancel
          </button>
          <button
            type="submit"
            className={cn(
              'rounded-sm px-3 py-1.5 text-sm font-medium',
              tone === 'danger'
                ? 'bg-destructive text-destructive-foreground'
                : 'bg-primary text-primary-foreground',
            )}
          >
            {confirmLabel}
          </button>
        </div>
      </dialog>
    </>
  )
}
