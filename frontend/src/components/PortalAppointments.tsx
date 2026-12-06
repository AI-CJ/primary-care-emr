import { useEffect, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { AppointmentChangeRequest, PortalAppointmentSummary } from '../types'
import { requestableAppointments } from '../appointmentChangeRequests'
import { AppointmentChangeForm, AppointmentRequestHistory } from './PortalAppointmentChangeRequests'
import { useInlineEditorFocus } from '../useInlineEditorFocus'
import { localDate } from '../date'
import { useResource } from '../useResource'
import { groupPortalAppointments, formatPortalAppointment } from '../portalAppointments'

type PortalAppointmentsProps = {
  patientId?: number
  active?: boolean
}

function PortalAppointments({ patientId, active = true }: PortalAppointmentsProps) {
  const [refreshCount, setRefreshCount] = useState(0)
  const path = patientId === undefined ? '/portal/appointments' : `/patients/${patientId}/portal-preview/appointments`
  const { data: appointments, error } = useResource<PortalAppointmentSummary[]>(path, refreshCount, 'Appointments could not be loaded.', active, { keepDataOnError: true })
  const isLoading = appointments === null && !error

  const [requests, setRequests] = useState<AppointmentChangeRequest[] | null>(null)
  const [requestError, setRequestError] = useState('')
  const [draft, setDraft] = useState<{ id: number; kind: AppointmentChangeRequest['kind'] } | null>(null)
  const [notice, setNotice] = useState('')
  const { containerRef, rememberTrigger } = useInlineEditorFocus(draft !== null)
  useEffect(() => {
    if (patientId !== undefined || !active) return
    const controller = new AbortController()
    async function load() {
      try {
        const response = await apiFetch(API_BASE_URL + '/portal/appointment-change-requests', { signal: controller.signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const rows: AppointmentChangeRequest[] = await response.json()
        if (!controller.signal.aborted) {
          setRequests(rows)
          setRequestError('')
        }
      } catch (reason) {
        if (!controller.signal.aborted) setRequestError(reason instanceof Error ? reason.message : 'Appointment requests could not be loaded.')
      }
    }
    void load()
    return () => controller.abort()
  }, [active, patientId, refreshCount])

  const { todayOpen, upcoming, earlierOpen, history } = groupPortalAppointments(appointments ?? [], localDate())

  const eligible = new Set(requestableAppointments(appointments ?? [], requests ?? [], localDate()).map(visit => visit.id))
  const pending = new Map(requests?.filter(request => request.status === 'pending').map(request => [request.appointment_id, request]))
  if (draft && appointments !== null && requests !== null && !eligible.has(draft.id)) {
    setDraft(null)
    setNotice('This visit is no longer available for a change request. The schedule and request status have been updated.')
  }
  const showRequests = patientId === undefined && requests !== null
  function changeVisit(visit: PortalAppointmentSummary) {
    if (!showRequests) return null
    const request = pending.get(visit.id)
    if (request) return <span className="portal-request-status">{request.kind === 'cancel' ? 'Cancellation' : 'Rescheduling'} requested · Awaiting review</span>
    if (!eligible.has(visit.id)) return null
    return draft?.id === visit.id ? <AppointmentChangeForm visit={visit} kind={draft.kind}
      onKindChange={kind => setDraft({ id: visit.id, kind })} onClose={() => setDraft(null)}
      onUnavailable={message => { setDraft(null); setNotice(message); setRefreshCount(n => n + 1) }}
      onSaved={submitted => {
        setRequests(current => [submitted, ...(current ?? []).filter(row => row.id !== submitted.id)])
        setRefreshCount(n => n + 1)
        setDraft(null)
        setNotice('Your request is awaiting review. Your appointment remains scheduled.')
      }} /> : <button className="secondary-action-button" type="button" data-editor-trigger={visit.id} disabled={draft !== null}
        onClick={() => { rememberTrigger(String(visit.id)); setNotice(''); setDraft({ id: visit.id, kind: 'reschedule' }) }}>Request change</button>
  }

  return (
    <section ref={containerRef} className="portal-card" aria-labelledby="portal-appointments">
      <h2 id="portal-appointments">My appointments</h2>
      <p className="portal-help">View your schedule and the status of each visit.</p>

      {notice && <p className="portal-confirmation" role="status">{notice}</p>}
      {requestError && <p role="alert">Change requests could not be loaded.{requests !== null && ' Showing the last loaded requests.'} <button type="button" onClick={() => setRefreshCount(n => n + 1)}>Try again</button></p>}
      {isLoading && <p role="status">Loading appointments...</p>}
      {error && (
        <div>
          <p role="alert">{error}{appointments !== null && ' Showing the last loaded schedule.'}</p>
          <button
            type="button"
            className="secondary-action-button"
            onClick={() => setRefreshCount((count) => count + 1)}
          >
            Try Again
          </button>
        </div>
      )}
      {appointments !== null && todayOpen.length === 0 && upcoming.length === 0 && (
        <p>No upcoming appointments are listed in your chart.</p>
      )}
      {appointments !== null && [
        { title: 'Today', visits: todayOpen },
        { title: 'Future appointments', visits: upcoming },
        { title: 'Earlier appointments still marked open', visits: earlierOpen, note: 'The clinic has not recorded a final status for these visits.' },
      ].filter(group => group.visits.length).map(group => (
        <div key={group.title} className="portal-lab-group"><h3>{group.title}</h3>
          {group.note && <p className="portal-help">{group.note}</p>}
          <ul className="portal-records">{group.visits.map(visit => <li key={visit.id}>
            <strong>{visit.reason_for_visit}</strong>
            <time dateTime={visit.scheduled_date + 'T' + visit.start_time}>{formatPortalAppointment(visit)}</time>
            <span className="portal-record-status">{visit.status === 'checked_in' ? 'Checked in' : 'Scheduled'}</span>
            {changeVisit(visit)}
          </li>)}</ul>
        </div>
      ))}
      {showRequests && <AppointmentRequestHistory requests={requests} appointments={appointments ?? []} />}
      {patientId === undefined && requests && <button type="button" className="secondary-action-button" onClick={() => { setNotice(''); setRefreshCount(n => n + 1) }}>Refresh requests</button>}
      {appointments !== null && history.length > 0 && (
        <details>
          <summary>Appointment history ({history.length})</summary>
          <ul className="portal-records">
            {history.map((appointment) => (
              <li key={appointment.id}>
                <strong>{appointment.reason_for_visit}</strong>
                <time dateTime={`${appointment.scheduled_date}T${appointment.start_time}`}>
                  {formatPortalAppointment(appointment)}
                </time>
                <span>
                  Recorded status: {appointment.status === 'no_show'
                    ? 'No-show' : appointment.status === 'cancelled'
                      ? 'Cancelled' : 'Completed'}
                </span>
                {changeVisit(appointment)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}

export default PortalAppointments
