import Link from 'next/link'

import { RelayLogo } from '@/components/relay-logo'
import { ThemeToggle } from '@/components/theme-toggle'

const NAV = [
  { href: '/docs', label: 'Docs' },
  { href: '/docs/python', label: 'Python SDK' },
  { href: '/docs/typescript', label: 'TypeScript SDK' },
]

export function PublicShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-40 border-b border-border/70 bg-background/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link href="/" aria-label="Relay home" className="shrink-0">
            <RelayLogo />
          </Link>

          <nav aria-label="Public" className="hidden items-center gap-6 text-sm text-muted-foreground md:flex">
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} className="transition-colors hover:text-foreground">
                {item.label}
              </Link>
            ))}
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            <ThemeToggle />
            <Link href="/login" className="hidden text-sm text-muted-foreground hover:text-foreground sm:inline">
              Log in
            </Link>
            <Link
              href="/signup"
              className="rounded-sm bg-primary px-3.5 py-2 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <div className="flex-1">{children}</div>

      <footer className="border-t border-border/70">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-6 text-xs text-muted-foreground sm:px-6">
          <p>Relay — distributed task processing with queues, workers, schedules, and workflows.</p>
          <nav aria-label="Footer" className="flex flex-wrap items-center gap-4">
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} className="hover:text-foreground">
                {item.label}
              </Link>
            ))}
            <Link href="/signup" className="hover:text-foreground">
              Sign up
            </Link>
            <Link href="/login" className="hover:text-foreground">
              Log in
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  )
}
