import { useState, type FormEvent } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import type { AppointmentChangeRequest, PortalAppointmentSummary } from '../types'
import { formatPortalDate } from '../portalAppointments'

export function AppointmentChangeForm({ visit, kind, onKindChange, onSaved, onUnavailable, onClose }: {
  visit: PortalAppointmentSummary
  kind: AppointmentChangeRequest['kind']
  onKindChange: (kind: AppointmentChangeRequest['kind']) => void
  onSaved: (request: AppointmentChangeRequest) => void
  onUnavailable: (message: string) => void
  onClose: () => void
}) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    setSaving(true)
    setError('')
    try {
      const response = await apiFetch(API_BASE_URL + '/portal/appointment-change-requests', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ appointment_id: visit.id, kind }),
      })
      if (response.status === 404 || response.status === 409) {
        onUnavailable(await getApiErrorMessage(response))
        return
      }
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      onSaved(await response.json())
    } catch (reason) {
      setError(reason instanceof TypeError ? 'Unable to reach the server. Try again.'
        : reason instanceof Error ? reason.message : 'Unable to submit the request.')
      setSaving(false)
    }
  }

  return <form aria-label={'Change request for ' + visit.reason_for_visit} className="portal-change-form"
    data-unsaved="true" onSubmit={submit}>
    <label htmlFor={'request-kind-' + visit.id}>Requested change</label>
    <select id={'request-kind-' + visit.id} value={kind} disabled={saving}
      onChange={event => onKindChange(event.target.value as AppointmentChangeRequest['kind'])}>
      <option value="reschedule">Reschedule</option>
      <option value="cancel">Cancel</option>
    </select>
    <p className="portal-help">Your appointment stays scheduled until the clinic confirms the change. Contact the clinic directly for urgent needs.</p>
    {error && <p role="alert">{error}</p>}
    <div className="portal-change-actions">
      <button className="portal-primary-action" type="submit" disabled={saving}>
        {saving ? 'Sending…' : kind === 'cancel' ? 'Request cancellation' : 'Request reschedule'}
      </button>
      <button className="secondary-action-button" type="button" onClick={onClose} disabled={saving}>Close request</button>
    </div>
  </form>
}

export function AppointmentRequestHistory({ requests, appointments }: {
  requests: AppointmentChangeRequest[]
  appointments: PortalAppointmentSummary[]
}) {
  const byId = new Map(appointments.map(visit => [visit.id, visit]))
  return <details className="portal-change-history">
    <summary>My request history ({requests.length})</summary>
    {requests.length === 0 ? <p>No requests submitted yet.</p> : <ul className="portal-records">
      {requests.map(request => <li key={request.id}>
        <strong>{request.kind === 'cancel' ? 'Cancellation' : 'Rescheduling'} request{' - '}
          {byId.get(request.appointment_id)?.reason_for_visit ?? 'Appointment #' + request.appointment_id}</strong>
        <span>Sent <time dateTime={request.created_at}>{formatPortalDate(request.created_at.slice(0, 10))}</time></span>
        <span>{request.status === 'pending' ? 'Awaiting review' : 'Reviewed by staff (change not confirmed)'}</span>
      </li>)}
    </ul>}
  </details>
}
