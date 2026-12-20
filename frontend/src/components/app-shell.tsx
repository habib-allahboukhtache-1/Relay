'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useState } from 'react'
import {
  BriefcaseBusiness,
  CalendarClock,
  ChartNoAxesCombined,
  Cpu,
  GitBranch,
  Layers3,
  LayoutDashboard,
  Menu,
  ScrollText,
  Settings2,
  X,
} from 'lucide-react'

import { RelayLogo } from '@/components/relay-logo'
import { ThemeToggle } from '@/components/theme-toggle'
import { logoutAction } from '@/app/actions'
import type { AuthUser } from '@/lib/auth'
import { navigation } from '@/lib/navigation'
import { cn } from '@/lib/utils'

const ICONS: Record<string, typeof LayoutDashboard> = {
  Overview: LayoutDashboard,
  Queues: Layers3,
  Jobs: BriefcaseBusiness,
  Workers: Cpu,
  Workflows: GitBranch,
  Schedules: CalendarClock,
  Analytics: ChartNoAxesCombined,
  Logs: ScrollText,
  Settings: Settings2,
}

export function AppShell({
  children,
  user,
}: {
  children: React.ReactNode
  user: AuthUser
}) {
  const pathname = usePathname()
  const [open, setOpen] = useState(false)
  const initials = user.display_name
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  const nav = (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {navigation.map((item) => {
        const active =
          item.available &&
          (pathname === item.href ||
            (item.href !== '/' && pathname.startsWith(`${item.href}/`)))
        const Icon = ICONS[item.label]
        return item.available ? (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? 'page' : undefined}
            onClick={() => setOpen(false)}
            className={cn(
              'group flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors',
              active
                ? 'nav-link-active font-medium text-foreground'
                : 'text-muted-foreground hover:bg-surface-raised/70 hover:text-foreground',
            )}
          >
            {Icon ? (
              <Icon
                size={15}
                aria-hidden="true"
                className={cn(
                  'shrink-0',
                  active ? 'text-primary' : 'text-muted-foreground group-hover:text-foreground',
                )}
              />
            ) : null}
            {item.label}
          </Link>
        ) : (
          <span
            key={item.href}
            aria-disabled="true"
            title="Later phase"
            className="flex cursor-default items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-muted-foreground/50"
          >
            {Icon ? <Icon size={15} aria-hidden="true" /> : null}
            {item.label}
          </span>
        )
      })}
    </nav>
  )

  return (
    <div className="flex min-h-dvh flex-col gap-3 p-3 md:flex-row">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to content
      </a>

      <aside className="glass-panel hidden w-60 shrink-0 flex-col gap-6 rounded-xl px-3 py-4 md:sticky md:top-3 md:flex md:h-[calc(100dvh-1.5rem)]">
        <div className="px-2">
          <RelayLogo />
        </div>
        {nav}
        <div className="mt-auto space-y-2">
          <div className="rounded-lg border border-border/70 bg-surface/35 p-3">
            <p className="technical-label">Team console</p>
            <div className="mt-2 flex items-center gap-2">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/15 font-mono text-[10px] font-semibold text-primary">
                {initials}
              </span>
              <div className="min-w-0">
                <p className="truncate text-xs font-medium">{user.display_name}</p>
                <p className="truncate text-[10px] text-muted-foreground">{user.email}</p>
              </div>
            </div>
            <form action={logoutAction} className="mt-2">
              <button
                type="submit"
                className="w-full rounded-md border border-border px-2 py-1 text-[11px] text-muted-foreground hover:bg-surface-raised hover:text-foreground"
              >
                Sign out
              </button>
            </form>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="glass-panel sticky top-3 z-30 flex items-center justify-between gap-3 rounded-xl px-3 py-2.5 md:px-4">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              className="flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-surface-raised/70 md:hidden"
              aria-expanded={open}
              aria-controls="mobile-nav"
              aria-label={open ? 'Close navigation' : 'Open navigation'}
              onClick={() => setOpen((value) => !value)}
            >
              {open ? <X size={16} aria-hidden="true" /> : <Menu size={16} aria-hidden="true" />}
            </button>
            <div className="md:hidden">
              <RelayLogo compact />
            </div>
            <div className="hidden md:block">
              <p className="technical-label">Control plane</p>
              <p className="font-mono text-sm text-foreground">relay / local</p>
            </div>
            <span className="hidden h-5 w-px bg-border md:block" aria-hidden="true" />
            <p className="hidden text-xs text-muted-foreground md:block">
              Distributed task processing
            </p>
          </div>
          <ThemeToggle />
        </header>

        {open ? (
          <div id="mobile-nav" className="glass-panel mt-3 rounded-xl p-3 md:hidden">
            {nav}
            <div className="mt-3 flex items-center justify-between gap-3 border-t border-border pt-3">
              <div className="min-w-0">
                <p className="truncate text-xs font-medium">{user.display_name}</p>
                <p className="truncate text-[10px] text-muted-foreground">{user.email}</p>
              </div>
              <form action={logoutAction}>
                <button
                  type="submit"
                  className="rounded-md border border-border px-2 py-1 text-[11px] text-muted-foreground hover:text-foreground"
                >
                  Sign out
                </button>
              </form>
            </div>
          </div>
        ) : null}

        <main id="main" className="min-w-0 flex-1 px-1 pb-10 pt-6 md:px-4 md:pt-8">
          {children}
        </main>
      </div>
    </div>
  )
}
