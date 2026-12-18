export interface NavItem {
  label: string
  href: string
  available: boolean
}

export const navigation: NavItem[] = [
  { label: 'Overview', href: '/', available: true },
  { label: 'Queues', href: '/queues', available: false },
  { label: 'Jobs', href: '/jobs', available: false },
  { label: 'Workers', href: '/workers', available: false },
  { label: 'Workflows', href: '/workflows', available: true },
  { label: 'Schedules', href: '/schedules', available: false },
  { label: 'Analytics', href: '/observability', available: true },
  { label: 'Logs', href: '/observability/logs', available: true },
  { label: 'Settings', href: '/settings', available: false },
]
