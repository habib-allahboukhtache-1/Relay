export default function Loading() {
  return (
    <div className="mx-auto max-w-6xl space-y-4 px-4 py-8 md:px-8" aria-busy="true" aria-label="Loading page">
      <div className="h-3 w-28 animate-pulse rounded bg-surface-raised" />
      <div className="h-8 w-72 animate-pulse rounded bg-surface-raised" />
      <div className="h-4 w-full max-w-xl animate-pulse rounded bg-surface-raised" />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <div key={item} className="h-24 animate-pulse rounded-md border border-border bg-surface" />
        ))}
      </div>
      <div className="h-64 animate-pulse rounded-md border border-border bg-surface" />
    </div>
  )
}
