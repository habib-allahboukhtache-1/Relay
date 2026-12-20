import type { MetricPoint } from '@/lib/observability-api'

export function Sparkline({
  points,
  label,
  height = 150,
}: {
  points: MetricPoint[]
  label: string
  height?: number
}) {
  if (points.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center rounded-lg border border-dashed border-border bg-surface/35 text-xs text-muted-foreground backdrop-blur-sm">
        No samples in this range.
      </div>
    )
  }

  const width = 640
  const padding = 14
  const values = points.map((point) => point.value)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const range = max - min || 1
  const step = points.length > 1 ? (width - padding * 2) / (points.length - 1) : 0
  const coordinates = points.map((point, index) => {
    const x = padding + index * step
    const y = height - padding - ((point.value - min) / range) * (height - padding * 2)
    return { x, y }
  })
  const line = coordinates.map((point) => `${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(' ')
  const area = [
    `M ${coordinates[0].x.toFixed(1)} ${(height - padding).toFixed(1)}`,
    ...coordinates.map((point) => `L ${point.x.toFixed(1)} ${point.y.toFixed(1)}`),
    `L ${coordinates[coordinates.length - 1].x.toFixed(1)} ${(height - padding).toFixed(1)}`,
    'Z',
  ].join(' ')
  const last = points[points.length - 1]
  const lastPoint = coordinates[coordinates.length - 1]

  return (
    <figure className="glass-card rounded-lg p-3">
      <figcaption className="mb-2 flex items-baseline justify-between gap-3 text-xs">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-mono tabular-nums text-primary">
          {last.value.toFixed(2)} · {points.length} buckets
        </span>
      </figcaption>
      <svg
        role="img"
        aria-label={`${label}: ${points.length} buckets, latest ${last.value.toFixed(2)}`}
        viewBox={`0 0 ${width} ${height}`}
        className="h-36 w-full"
        preserveAspectRatio="none"
      >
        {[0.25, 0.5, 0.75].map((fraction) => (
          <line
            key={fraction}
            x1={padding}
            y1={padding + (height - padding * 2) * fraction}
            x2={width - padding}
            y2={padding + (height - padding * 2) * fraction}
            stroke="var(--color-border)"
            strokeDasharray="3 6"
            strokeWidth="1"
          />
        ))}
        <line
          x1={padding}
          y1={height - padding}
          x2={width - padding}
          y2={height - padding}
          stroke="var(--color-border)"
          strokeWidth="1"
        />
        <path d={area} fill="var(--color-primary)" fillOpacity="0.08" />
        <polyline
          points={line}
          fill="none"
          stroke="var(--color-primary)"
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
          style={{ filter: 'drop-shadow(0 0 5px rgb(79 209 165 / 0.35))' }}
        />
        <circle cx={lastPoint.x} cy={lastPoint.y} r="3" fill="var(--color-primary)" />
      </svg>
      <div className="mt-1 flex justify-between font-mono text-[10px] text-muted-foreground">
        <span>{min.toFixed(2)}</span>
        <span>{max.toFixed(2)}</span>
      </div>
    </figure>
  )
}
