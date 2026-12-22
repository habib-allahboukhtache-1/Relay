import Link from 'next/link'

import { PublicShell } from '@/components/public-shell'
import { cn } from '@/lib/utils'

const DOCS_NAV = [
  { href: '/docs', label: 'Quickstart' },
  { href: '/docs/python', label: 'Python SDK' },
  { href: '/docs/typescript', label: 'TypeScript SDK' },
]

export default function DocsLayout({ children }: { children: React.ReactNode }) {
  const nav = (
    <nav aria-label="Documentation" className="space-y-1">
      {DOCS_NAV.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          className="block rounded-sm px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-surface-raised hover:text-foreground"
        >
          {item.label}
        </Link>
      ))}
    </nav>
  )

  return (
    <PublicShell>
      <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        <div className="grid gap-10 lg:grid-cols-[220px_minmax(0,1fr)]">
          <aside className="lg:sticky lg:top-24 lg:self-start">
            <p className={cn('technical-label mb-3 px-3')}>Documentation</p>
            {nav}
            <div className="mt-6 rounded-lg border border-border bg-surface/50 p-4 text-xs leading-relaxed text-muted-foreground">
              <p className="font-medium text-foreground">API reference</p>
              <p className="mt-1">
                The full HTTP API is documented by the OpenAPI page at{' '}
                <code className="font-mono text-foreground">/docs</code> on your Relay API instance
                (for example <code className="font-mono text-foreground">http://localhost:8000/docs</code>{' '}
                when self-hosting).
              </p>
            </div>
          </aside>
          <div className="min-w-0 space-y-10">{children}</div>
        </div>
      </main>
    </PublicShell>
  )
}
