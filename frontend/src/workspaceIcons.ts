import type { StaffDestination } from './workspaceNavigation'
import type { WorkspaceIconName } from './components/WorkspaceIcon'

const destinationIcons: Record<StaffDestination, WorkspaceIconName> = {
  records: 'history', messages: 'messages', dashboard: 'dashboard', patients: 'patients', schedule: 'calendar', past: 'history',
  requests: 'requests', desk: 'labs', checkout: 'followups', results: 'results', referrals: 'referrals',
  goals: 'goals', followups: 'followups', billing: 'billing', audit: 'audit',
}

export function destinationIcon(destination: StaffDestination): WorkspaceIconName {
  return destinationIcons[destination]
}
