import { formatTimestamp } from '../date'
import { formatPortalAppointment } from '../portalAppointments'
import './WorklistControls.css'
import PatientDob from './PatientDob'
import { useEffect, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import type { StaffAppointmentChangeRequest } from '../types'

type Props = {
  onBack: () => void
  onOpenPatient: (patientId: number, appointmentId: number) => void
  patientError: string | null
}

export default function AppointmentChangeRequestsWorklist({
  onBack, onOpenPatient, patientError,
}: Props) {
  const [requests, setRequests] = useState<StaffAppointmentChangeRequest[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [reviewingId, setReviewingId] = useState<number | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    queueMicrotask(() => {
      if (!controller.signal.aborted) { setRequests(null); setError(null) }
    })
    async function load() {
      try {
        const response = await apiFetch(
          API_BASE_URL + '/worklists/appointment-change-requests', { signal: controller.signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const records: StaffAppointmentChangeRequest[] = await response.json()
        if (!controller.signal.aborted) setRequests(records)
      } catch (reason) {
        if (!controller.signal.aborted) setError(reason instanceof TypeError
          ? 'Unable to reach the server. Try again.'
          : reason instanceof Error ? reason.message : 'Unable to load requests.')
      }
    }
    void load()
    return () => controller.abort()
  }, [refresh])

  async function review(request: StaffAppointmentChangeRequest) {
    if (reviewingId !== null || !window.confirm(
      'Mark request #' + request.id + ' for ' + request.patient_name + ' (DOB ' + request.date_of_birth + ') reviewed? This only acknowledges it. ' +
      'It does NOT change the appointment. Make any scheduling change separately in the chart.'
    )) return
    setReviewingId(request.id)
    setActionError(null)
    setNotice(null)
    try {
      const response = await apiFetch(
        API_BASE_URL + '/appointment-change-requests/' + request.id + '/review',
        { method: 'POST' })
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      setRequests((current) => current?.filter((item) => item.id !== request.id) ?? null)
      setNotice('Request #' + request.id + ' acknowledged. Verify the schedule separately.')
    } catch (reason) {
      setActionError(reason instanceof TypeError ? 'Unable to reach the server. Try again.'
        : reason instanceof Error ? reason.message : 'Unable to review the request.')
    } finally {
      setReviewingId(null)
    }
  }

  return (
    <main className="search-page">
      <section className="search-panel schedule-panel clinical-worklist" aria-labelledby="change-worklist-heading">
        <div className="search-panel-header">
          <div>
            <h1 id="change-worklist-heading">Appointment change requests</h1>
            <p className="pending-lab-intro">Open the appointment to make a scheduling change.</p>
          </div>
          <button type="button" className="secondary-action-button"
            disabled={reviewingId !== null}
            onClick={() => { setNotice(null); setActionError(null); setRefresh((value) => value + 1) }}>
            Refresh
          </button>
        </div>
        {patientError && <p role="alert" className="form-error">{patientError}</p>}
        {actionError && <p role="alert" className="form-error">{actionError}</p>}
        {notice && <p role="status">{notice}</p>}
        {!requests && !error && <p role="status">Loading appointment requests...</p>}
        {error && <div>
          <p role="alert" className="form-error">{error}</p>
          <button type="button" className="secondary-action-button"
            onClick={() => setRefresh((value) => value + 1)}>Try Again</button>
        </div>}
        {requests && <>
          <p role="status" className="schedule-count">
            {requests.length} pending request{requests.length === 1 ? '' : 's'}
          </p>
          {requests.length === 0 ? <p>No pending appointment change requests.</p> : (
            <ol className="pending-lab-list">
              {requests.map((request) => <li key={request.id} className="pending-lab-row">
                <div>
                  <div className="worklist-identity">
                    <strong>{request.patient_name}</strong>
                    <PatientDob value={request.date_of_birth} id={'request-dob-' + request.id} />
                  </div>
                  <p className="pending-lab-meta"><strong>{request.reason_for_visit}</strong> · {formatPortalAppointment(request)}</p>
                  <p className="pending-lab-meta">
                    <span>{request.kind === 'cancel' ? 'Cancellation request' : 'Rescheduling request'}</span>
                    {' · '}Sent <time dateTime={request.created_at}>{formatTimestamp(request.created_at)}</time>
                  </p>
                </div>
                <div className="pending-lab-patient">
                  <button type="button" className="secondary-action-button"
                    aria-describedby={'request-dob-' + request.id} onClick={() => onOpenPatient(request.patient_id, request.appointment_id)}>
                    Open appointment in chart
                  </button>
                  <button type="button" className="secondary-action-button"
                    disabled={reviewingId !== null} onClick={() => void review(request)}>
                    {reviewingId === request.id ? 'Recording...' : 'Mark reviewed'}
                  </button>
                </div>
              </li>)}
            </ol>
          )}
        </>}
        {requests && requests.length > 0 && <p className="pending-lab-disclaimer">Mark reviewed acknowledges a request. Scheduling changes are made in the chart.</p>}
        <button type="button" className="back-button" onClick={onBack}>
          Patient directory
        </button>
      </section>
    </main>
  )
}
