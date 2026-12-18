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
  { label: 'Workflows', href: '/workflows', available: false },
  { label: 'Schedules', href: '/schedules', available: false },
  { label: 'Analytics', href: '/analytics', available: false },
  { label: 'Logs', href: '/logs', available: false },
  { label: 'Settings', href: '/settings', available: false },
]
