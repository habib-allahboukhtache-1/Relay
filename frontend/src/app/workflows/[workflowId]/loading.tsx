export default function Loading() {
  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-8 md:px-8" aria-busy="true">
      <div className="h-4 w-32 animate-pulse rounded bg-surface-raised" />
      <div className="h-8 w-64 animate-pulse rounded bg-surface-raised" />
      <div className="h-[460px] animate-pulse rounded-md border border-border bg-surface" />
    </div>
  )
}
