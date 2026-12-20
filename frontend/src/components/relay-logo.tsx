import { cn } from '@/lib/utils'

export function RelayMark({
  className,
  size = 34,
}: {
  className?: string
  size?: number
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className={cn('shrink-0', className)}
    >
      <defs>
        <linearGradient id="relay-mark-gradient" x1="8" y1="8" x2="29" y2="29" gradientUnits="userSpaceOnUse">
          <stop stopColor="var(--color-primary)" />
          <stop offset="1" stopColor="var(--color-secondary)" />
        </linearGradient>
        <linearGradient id="relay-mark-tile" x1="4" y1="2" x2="32" y2="34" gradientUnits="userSpaceOnUse">
          <stop stopColor="var(--color-surface-raised)" />
          <stop offset="1" stopColor="var(--color-surface)" />
        </linearGradient>
      </defs>
      <rect x="1.5" y="1.5" width="33" height="33" rx="11" fill="url(#relay-mark-tile)" stroke="var(--color-border)" />
      <rect x="4" y="4" width="28" height="28" rx="8.5" stroke="var(--glass-inset)" strokeOpacity="0.35" />
      <path
        d="M11.5 25.5V11.5H19.5C22.7 11.5 25.2 14 25.2 17.2C25.2 20.4 22.7 22.9 19.5 22.9H14.2"
        stroke="url(#relay-mark-gradient)"
        strokeWidth="2.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M20.2 22.9L25.4 27.4"
        stroke="url(#relay-mark-gradient)"
        strokeWidth="2.35"
        strokeLinecap="round"
      />
      <circle cx="11.5" cy="25.5" r="2.1" fill="var(--color-primary)" stroke="var(--color-background)" strokeWidth="0.8" />
      <circle cx="25.4" cy="27.4" r="2.1" fill="var(--color-secondary)" stroke="var(--color-background)" strokeWidth="0.8" />
    </svg>
  )
}

export function RelayLogo({
  className,
  compact = false,
}: {
  className?: string
  compact?: boolean
}) {
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <RelayMark />
      {!compact ? (
        <span className="text-[17px] font-semibold tracking-[-0.045em] text-foreground">
          Relay
        </span>
      ) : null}
    </span>
  )
}
