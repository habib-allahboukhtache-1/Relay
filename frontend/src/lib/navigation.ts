export interface NavItem {
  label: string
  href: string
  available: boolean
}

export const navigation: NavItem[] = [
  { label: 'Overview', href: '/', available: true },
  { label: 'Queues', href: '/queues', available: true },
  { label: 'Jobs', href: '/jobs', available: true },
  { label: 'Workers', href: '/workers', available: true },
  { label: 'Workflows', href: '/workflows', available: true },
  { label: 'Schedules', href: '/schedules', available: true },
  { label: 'Analytics', href: '/analytics', available: true },
  { label: 'Logs', href: '/observability/logs', available: true },
  { label: 'Settings', href: '/settings', available: true },
]
