import { useId, useState, type FormEvent } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { FollowUpTask } from '../types'

type Assignment = Pick<FollowUpTask, 'team' | 'priority'>
type Change = Assignment & { previous_team: Assignment['team']; previous_priority: string; actor: string; changed_at: string }

export function TeamSelect({ value }: { value: Assignment['team'] }) {
  const id = useId()
  return <div className="form-field"><label htmlFor={id}>Assigned team</label><select id={id} name="team" defaultValue={value ?? ''}>
    <option value="">Unassigned</option><option value="clinical">Clinical team</option>
    <option value="front_desk">Front desk</option>
  </select></div>
}

export function PrioritySelect({ value }: { value: Assignment['priority'] }) {
  const id = useId()
  return <div className="form-field"><label htmlFor={id}>Priority</label><select id={id} name="priority" defaultValue={value}>
    <option value="routine">Routine</option><option value="urgent">Urgent</option>
  </select></div>
}

export default function TaskAssignment({ task, onSaved }: { task: FollowUpTask; onSaved: () => void }) {
  const [changes, setChanges] = useState<Change[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const path = API_BASE_URL + '/follow-up-tasks/' + task.id
  async function history() {
    setError('')
    try {
      const response = await apiFetch(path + '/assignment-history')
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      setChanges(await response.json())
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Assignment history unavailable.')
    }
  }
  async function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch(path + '/assignment', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ team: data.get('team') || null, priority: data.get('priority'),
          previous_team: task.team, previous_priority: task.priority }),
      })
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      onSaved()
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Could not update assignment.')
    } finally {
      setBusy(false)
    }
  }
  return <details onToggle={event => { if (event.currentTarget.open) void history() }}>
    <summary>Assignment and priority</summary>
    {task.status === 'open' && <form onSubmit={update}><fieldset disabled={busy}>
      <TeamSelect value={task.team}/><PrioritySelect value={task.priority}/>
      <button type="submit">Save assignment</button>
    </fieldset></form>}
    {error && <p role="alert">{error}</p>}
    {changes?.length === 0 && <p>No assignment changes recorded.</p>}
    {changes && changes.length > 0 && <ol>{changes.map((change, index) => <li key={index}>
      <time dateTime={change.changed_at}>{new Date(change.changed_at).toLocaleString()}</time> · {change.actor}
      {' · '}{change.previous_team?.replace('_', ' ') ?? 'unassigned'} ({change.previous_priority})
      {' → '}{change.team?.replace('_', ' ') ?? 'unassigned'} ({change.priority})
    </li>)}</ol>}
  </details>
}
