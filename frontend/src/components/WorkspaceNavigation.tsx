import { type StaffDestination, staffDestinationLabels } from '../workspaceNavigation'
import { WorkspaceIcon } from './WorkspaceIcon'
import { destinationIcon } from '../workspaceIcons'

const groups: { label: string; destinations: StaffDestination[] }[] = [
  { label: 'Clinical', destinations: ['dashboard', 'patients', 'schedule', 'past', 'desk', 'checkout'] },
  { label: 'Work queues', destinations: ['messages', 'records', 'requests', 'results', 'referrals', 'goals', 'followups'] },
  { label: 'Administration', destinations: ['billing', 'audit'] },
]

type Props = {
  current: StaffDestination
  chartLabel: string | null
  isAdmin: boolean
  onNavigate: (destination: StaffDestination) => void
}

export default function WorkspaceNavigation({ current, chartLabel, isAdmin, onNavigate }: Props) {
  const visible = groups.map(group => ({
    ...group,
    destinations: group.destinations.filter(id => isAdmin || !['desk', 'checkout', 'billing', 'audit'].includes(id)),
  })).filter(group => group.destinations.length > 0)
  return (
    <aside className="workspace-sidebar">
      <div className="workspace-sidebar-heading">{isAdmin ? 'Practice support' : 'Care team'}</div>
      <nav className="workspace-nav" aria-label="Staff workspace">
        {visible.map((group) => (
          <div className="workspace-nav-group" key={group.label}>
            <p>{group.label}</p>
            {group.destinations.map((destination) => (
              <button key={destination} type="button"
                aria-current={current === destination ? 'page' : undefined}
                onClick={() => onNavigate(destination)}>
                <WorkspaceIcon name={destinationIcon(destination)} size={18} />
                <span>{staffDestinationLabels[destination]}</span>
              </button>
            ))}
          </div>
        ))}
      </nav>
      <label className="workspace-mobile-nav">
        <span>Workspace</span>
        <select aria-label="Staff workspace" value={chartLabel ? 'chart' : current}
          onChange={(event) => onNavigate(event.target.value as StaffDestination)}>
          {chartLabel && <option value="chart" disabled>{chartLabel}</option>}
          {visible.map((group) => (
            <optgroup key={group.label} label={group.label}>
              {group.destinations.map((destination) => <option key={destination} value={destination}>{staffDestinationLabels[destination]}</option>)}
            </optgroup>
          ))}
        </select>
      </label>
    </aside>
  )
}
