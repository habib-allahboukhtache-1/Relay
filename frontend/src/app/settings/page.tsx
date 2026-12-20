import Link from 'next/link'

import { revokeApiKeyAction } from '@/app/actions'
import { DashboardShell } from '@/components/dashboard-shell'
import { ConfirmSubmit } from '@/components/confirm-submit'
import { CreateApiKeyForm } from '@/components/create-api-key-form'
import { ThemeToggle } from '@/components/theme-toggle'
import {
  EmptyState,
  ErrorState,
  Notice,
  PageHeader,
  SectionHeader,
  StatusBadge,
} from '@/components/ui'
import {
  fetchApiKeys,
  fetchWebhookDeliveries,
  fetchWebhooks,
  type ApiKey,
  type Webhook,
  type WebhookDelivery,
} from '@/lib/control-plane-api'

export const dynamic = 'force-dynamic'

export default async function SettingsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>
}) {
  const query = await searchParams
  let keys: ApiKey[] = []
  let webhooks: Webhook[] = []
  let deliveries: { webhook: Webhook; items: WebhookDelivery[] }[] = []
  let error: string | null = null
  try {
    const [keyPage, webhookPage] = await Promise.all([
      fetchApiKeys({ limit: 100 }),
      fetchWebhooks({ limit: 100 }),
    ])
    keys = keyPage.items
    webhooks = webhookPage.items
    deliveries = await Promise.all(
      webhooks.map(async (webhook) => {
        try {
          const page = await fetchWebhookDeliveries(webhook.id, { limit: 5 })
          return { webhook, items: page.items }
        } catch {
          return { webhook, items: [] }
        }
      }),
    )
  } catch {
    error = 'Settings data could not be loaded from the Relay API.'
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-5xl space-y-8">
        <PageHeader eyebrow="CONFIGURATION" title="Settings" description="Appearance, developer credentials, webhook endpoints, and links to the real system configuration surfaces." />
        {query.notice ? <Notice tone="success" message={query.notice} /> : null}
        {query.error ? <Notice tone="error" message={query.error} /> : null}
        {error ? <ErrorState message={error} /> : null}

        <section id="general" className="space-y-3">
          <SectionHeader title="General" description="Deployment identity and connection facts. Values here are not invented settings." />
          <div className="grid gap-3 rounded-md border border-border bg-surface p-4 text-sm sm:grid-cols-2">
            <div><p className="text-xs text-muted-foreground">Product</p><p className="font-medium">Relay distributed task processing platform</p></div>
            <div><p className="text-xs text-muted-foreground">Control plane</p><p className="font-mono text-xs">Configured by RELAY_API_URL</p></div>
            <div><p className="text-xs text-muted-foreground">API authentication</p><p className="text-xs">API keys are enforced according to deployment configuration.</p></div>
            <div><p className="text-xs text-muted-foreground">API reference</p><a className="text-secondary hover:underline" href="/docs" target="_blank" rel="noreferrer">FastAPI documentation</a> · <a className="text-secondary hover:underline" href="/openapi.json" target="_blank" rel="noreferrer">OpenAPI</a></div>
          </div>
        </section>

        <section id="appearance" className="space-y-3">
          <SectionHeader title="Appearance" description="Dark is the default; light and system preferences persist in this browser." />
          <div className="flex items-center justify-between gap-4 rounded-md border border-border bg-surface p-4">
            <p className="text-sm">Color theme</p>
            <ThemeToggle />
          </div>
        </section>

        <section id="api-keys" className="space-y-3">
          <SectionHeader title="API keys" description="Only key prefixes are stored for display. The complete secret appears once at creation." />
          <CreateApiKeyForm />
          {keys.length === 0 ? (
            <EmptyState title="No API keys" description="Create one above for external integrations." />
          ) : (
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-surface-raised text-xs text-muted-foreground"><tr>{['Name', 'Prefix', 'Scopes', 'Status', 'Expires', 'Last used', 'Created', 'Action'].map((head) => <th key={head} className="px-3 py-2 font-medium">{head}</th>)}</tr></thead>
                <tbody>
                  {keys.map((key) => (
                    <tr key={key.id} className="border-t border-border">
                      <td className="px-3 py-2 font-medium">{key.name}</td>
                      <td className="px-3 py-2 font-mono text-xs">{key.key_prefix}…</td>
                      <td className="px-3 py-2"><div className="flex max-w-72 flex-wrap gap-1">{key.scopes.map((scope) => <span key={scope} className="rounded-full border border-border px-1.5 py-0.5 font-mono text-[10px]">{scope}</span>)}</div></td>
                      <td className="px-3 py-2"><StatusBadge status={key.revoked_at ? 'CANCELLED' : 'ACTIVE'} /></td>
                      <td className="px-3 py-2 font-mono text-xs">{key.expires_at ?? 'never'}</td>
                      <td className="px-3 py-2 font-mono text-xs">{key.last_used_at ?? '--'}</td>
                      <td className="px-3 py-2 font-mono text-xs">{key.created_at}</td>
                      <td className="px-3 py-2">
                        {key.revoked_at ? null : (
                          <form action={revokeApiKeyAction}>
                            <input type="hidden" name="key_id" value={key.id} />
                            <input type="hidden" name="return_to" value="/settings" />
                            <ConfirmSubmit
                              label="Revoke"
                              title="Revoke this API key?"
                              description="Any integration using it will immediately receive authentication errors."
                              confirmLabel="Revoke key"
                              tone="danger"
                            />
                          </form>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section id="webhooks" className="space-y-3">
          <SectionHeader title="Webhooks" description="Registered outbound event endpoints and their newest delivery attempts." />
          {webhooks.length === 0 ? (
            <EmptyState title="No webhook endpoints" description="Register endpoints through POST /api/v1/webhooks." />
          ) : (
            <div className="space-y-3">
              {deliveries.map(({ webhook, items }) => (
                <div key={webhook.id} className="rounded-md border border-border bg-surface">
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <div><p className="text-sm font-medium">{webhook.name}</p><p className="break-all font-mono text-[11px] text-muted-foreground">{webhook.url}</p></div>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <StatusBadge status={webhook.enabled ? 'ACTIVE' : 'PAUSED'} />
                      {webhook.events.map((event) => <span key={event} className="rounded-full border border-border px-2 py-0.5 font-mono text-[10px]">{event}</span>)}
                    </div>
                  </div>
                  {items.length === 0 ? (
                    <p className="border-t border-border px-4 py-2 text-xs text-muted-foreground">No deliveries recorded.</p>
                  ) : (
                    <ul className="border-t border-border">
                      {items.map((item) => (
                        <li key={item.id} className="flex flex-wrap items-center gap-3 border-t border-border px-4 py-2 text-xs first:border-t-0">
                          <StatusBadge status={item.status} />
                          <span className="font-mono">{item.event_type}</span>
                          <span className="text-muted-foreground">attempts {item.attempt_count}</span>
                          <span className="text-muted-foreground">{item.response_status ?? '--'}</span>
                          <span className="font-mono text-muted-foreground">{item.created_at}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        <section id="notifications" className="space-y-3">
          <SectionHeader title="Notifications" description="Alert notifications are configured on alert rules; webhook endpoints are listed above." />
          <div className="rounded-md border border-border bg-surface p-4 text-sm text-muted-foreground">
            Manage alert rules and notification URLs through the alerting API. Active alerts appear on the{' '}
            <Link href="/observability#alerts" className="text-secondary hover:underline">observability page</Link>.
          </div>
        </section>

        <section id="system" className="space-y-3">
          <SectionHeader title="System configuration" description="Operational configuration is deployment-managed through RELAY_* environment variables." />
          <ul className="space-y-1 rounded-md border border-border bg-surface p-4 text-sm text-muted-foreground">
            <li><Link className="text-secondary hover:underline" href="/observability#health">System health and component status</Link></li>
            <li><Link className="text-secondary hover:underline" href="/observability">Metrics, queues, workers, and alerts</Link></li>
            <li><Link className="text-secondary hover:underline" href="/observability/logs">Logs explorer</Link></li>
            <li><a className="text-secondary hover:underline" href="/docs" target="_blank" rel="noreferrer">Interactive API reference</a></li>
          </ul>
        </section>
      </div>
    </DashboardShell>
  )
}
