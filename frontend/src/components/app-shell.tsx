'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useState } from 'react'
import { Menu, X } from 'lucide-react'

import { navigation } from '@/lib/navigation'
import { cn } from '@/lib/utils'
import { ThemeToggle } from '@/components/theme-toggle'

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const [open, setOpen] = useState(false)

  const nav = (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {navigation.map((item) => {
        const active =
          item.available &&
          (pathname === item.href ||
            (item.href !== '/' && pathname.startsWith(`${item.href}/`)))
        return item.available ? (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? 'page' : undefined}
            onClick={() => setOpen(false)}
            className={cn(
              'rounded-sm px-3 py-2 text-sm transition-colors',
              active
                ? 'bg-surface-raised font-medium text-foreground'
                : 'text-muted-foreground hover:bg-surface-raised hover:text-foreground',
            )}
          >
            {item.label}
          </Link>
        ) : (
          <span
            key={item.href}
            aria-disabled="true"
            title="Later phase"
            className="cursor-default rounded-sm px-3 py-2 text-sm text-muted-foreground/50"
          >
            {item.label}
          </span>
        )
      })}
    </nav>
  )

  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-sm focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to content
      </a>

      <aside className="hidden w-56 shrink-0 flex-col gap-6 border-r border-border bg-surface px-4 py-6 md:flex">
        <Brand />
        {nav}
        <p className="mt-auto text-xs leading-relaxed text-muted-foreground">
          Phase 7 observability.
          <br />
          Execution features arrive in later phases.
        </p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-border bg-surface/80 px-4 py-3 backdrop-blur md:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="flex h-8 w-8 items-center justify-center rounded-sm border border-border md:hidden"
              aria-expanded={open}
              aria-controls="mobile-nav"
              aria-label={open ? 'Close navigation' : 'Open navigation'}
              onClick={() => setOpen((value) => !value)}
            >
              {open ? <X size={16} aria-hidden="true" /> : <Menu size={16} aria-hidden="true" />}
            </button>
            <div>
              <p className="text-xs text-muted-foreground">Control plane</p>
              <p className="font-mono text-sm">relay / local</p>
            </div>
          </div>
          <ThemeToggle />
        </header>

        {open && (
          <div id="mobile-nav" className="border-b border-border bg-surface px-4 py-4 md:hidden">
            {nav}
          </div>
        )}

        <main id="main" className="min-w-0 flex-1 px-4 py-8 md:px-8">
          {children}
        </main>
      </div>
    </div>
  )
}

function Brand() {
  return (
    <div className="flex items-center gap-2 px-3">
      <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-primary" />
      <span className="text-base font-semibold tracking-tight">Relay</span>
    </div>
  )
}
