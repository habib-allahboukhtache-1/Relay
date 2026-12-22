export function CodeBlock({ code, title }: { code: string; title?: string }) {
  return (
    <div className="overflow-hidden rounded-lg border border-border bg-surface/60">
      {title ? (
        <div className="border-b border-border px-4 py-2 font-mono text-xs text-muted-foreground">{title}</div>
      ) : null}
      <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed text-foreground sm:text-[13px]">
        <code>{code}</code>
      </pre>
    </div>
  )
}

export function DocsSection({
  id,
  title,
  children,
}: {
  id: string
  title: string
  children: React.ReactNode
}) {
  return (
    <section id={id} className="space-y-3">
      <h2 className="text-xl font-semibold tracking-[-0.03em]">{title}</h2>
      {children}
    </section>
  )
}

export function DocsText({ children }: { children: React.ReactNode }) {
  return <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">{children}</p>
}

export function DocsList({ items }: { items: React.ReactNode[] }) {
  return (
    <ul className="max-w-3xl list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-muted-foreground marker:text-muted-foreground/60">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  )
}
