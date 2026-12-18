import type { MetricPoint } from '@/lib/observability-api'

export function Sparkline({
  points,
  label,
  height = 160,
}: {
  points: MetricPoint[]
  label: string
  height?: number
}) {
  if (points.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center rounded-md border border-dashed border-border text-xs text-muted-foreground">
        No samples in this range.
      </div>
    )
  }

  const width = 640
  const padding = 12
  const values = points.map((point) => point.value)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const range = max - min || 1
  const step = points.length > 1 ? (width - padding * 2) / (points.length - 1) : 0
  const coordinates = points.map((point, index) => {
    const x = padding + index * step
    const y = height - padding - ((point.value - min) / range) * (height - padding * 2)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })
  const last = points[points.length - 1]

  return (
    <figure className="space-y-2">
      <figcaption className="flex items-baseline justify-between text-xs text-muted-foreground">
        <span>{label}</span>
        <span className="font-mono">
          {last.value.toFixed(2)} · {points.length} buckets
        </span>
      </figcaption>
      <svg
        role="img"
        aria-label={`${label}: ${points.length} buckets, latest ${last.value.toFixed(2)}`}
        viewBox={`0 0 ${width} ${height}`}
        className="h-40 w-full rounded-md border border-border bg-surface"
        preserveAspectRatio="none"
      >
        <line
          x1={padding}
          y1={height - padding}
          x2={width - padding}
          y2={height - padding}
          stroke="var(--color-border)"
          strokeWidth="1"
        />
        <polyline
          points={coordinates.join(' ')}
          fill="none"
          stroke="var(--color-primary)"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
        {points.map((point, index) => (
          <circle
            key={`${point.bucket}-${index}`}
            cx={padding + index * step}
            cy={height - padding - ((point.value - min) / range) * (height - padding * 2)}
            r="2"
            fill="var(--color-primary)"
          />
        ))}
      </svg>
    </figure>
  )
}
