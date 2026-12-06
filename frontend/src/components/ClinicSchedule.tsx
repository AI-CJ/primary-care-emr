import { appointmentNoteAction } from '../appointmentNote'
import PatientDob from './PatientDob'
import { useEffect, useState } from 'react'
import { localDate } from '../date'
import { formatPortalTime as formatTime } from '../portalAppointments'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { AppointmentStatus, DailyScheduleEntry } from '../types'

type ClinicScheduleProps = {
  day: string
  onDayChange: (day: string) => void
  onBack: () => void
  onOpenPatient: (patientId: number, appointmentId: number) => void
  onStartVisitNote: (patientId: number, appointmentId: number) => void
  onOpenVisitNote: (patientId: number, appointmentId: number, noteId: number) => void
  patientError: string | null
}

const statusLabels: Record<AppointmentStatus, string> = {
  scheduled: 'Scheduled',
  checked_in: 'Checked in',
  completed: 'Completed',
  cancelled: 'Cancelled',
  no_show: 'No-show',
}

function moveDate(day: string, offset: number): string {
  const [year, month, date] = day.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, date + offset))
    .toISOString()
    .slice(0, 10)
}

function ClinicSchedule({
  day,
  onDayChange,
  onBack,
  onOpenPatient,
  onStartVisitNote,
  onOpenVisitNote,
  patientError,
}: ClinicScheduleProps) {
  const [result, setResult] = useState<{
    day: string
    entries: DailyScheduleEntry[]
  } | null>(null)
  const [failure, setFailure] = useState<{
    day: string
    message: string
  } | null>(null)
  const [pendingCheckInId, setPendingCheckInId] = useState<number | null>(null)
  const [pendingCompleteId, setPendingCompleteId] = useState<number | null>(null)
  const [completeError, setCompleteError] = useState<{
    day: string
    message: string
  } | null>(null)
  const [completed, setCompleted] = useState<{
    day: string
    appointmentId: number
    patientName: string
    dateOfBirth: string
  } | null>(null)
  const [checkInError, setCheckInError] = useState<{
    day: string
    message: string
  } | null>(null)
  const [checkedIn, setCheckedIn] = useState<{
    day: string
    appointmentId: number
    patientName: string
    dateOfBirth: string
  } | null>(null)

  async function checkIn(entry: DailyScheduleEntry) {
    const { appointment, patient } = entry
    if (pendingCheckInId !== null || pendingCompleteId !== null ||
        appointment.status !== 'scheduled' ||
        appointment.scheduled_date !== localDate()) return

    const patientName = `${patient.preferred_name || patient.first_name} ${patient.last_name}`
    if (!window.confirm(
      `Confirm ${patientName} (DOB ${patient.date_of_birth}) has arrived for the ${formatTime(appointment.start_time)} appointment? ` +
      'Check-in is recorded in the appointment status history.',
    )) return

    setPendingCheckInId(appointment.id)
    setCheckInError(null)
    setCheckedIn(null)
    setCompleted(null)
    setCompleteError(null)

    try {
      const response = await apiFetch(
        `${API_BASE_URL}/appointments/${appointment.id}/check-in`,
        { method: 'POST' },
      )
      if (!response.ok) {
        setCheckInError({
          day: appointment.scheduled_date,
          message: await getApiErrorMessage(response),
        })
        return
      }

      setResult((current) => current?.day === appointment.scheduled_date
        ? {
            ...current,
            entries: current.entries.map((item) => item.appointment.id === appointment.id
              ? { ...item, appointment: { ...item.appointment, status: 'checked_in' } }
              : item),
          }
        : current)
      setCheckedIn({ day: appointment.scheduled_date, appointmentId: appointment.id, patientName, dateOfBirth: patient.date_of_birth })
    } catch {
      setCheckInError({
        day: appointment.scheduled_date,
        message: 'The appointment could not be checked in. Try again.',
      })
    } finally {
      setPendingCheckInId(null)
    }
  }

  async function completeVisit(entry: DailyScheduleEntry) {
    const { appointment, patient } = entry
    if (pendingCheckInId !== null || pendingCompleteId !== null ||
        appointment.status !== 'checked_in' ||
        appointment.scheduled_date > localDate()) return

    const patientName = `${patient.preferred_name || patient.first_name} ${patient.last_name}`
    if (!window.confirm(
      `Complete the ${appointment.scheduled_date} appointment at ${formatTime(appointment.start_time)} for ${patientName} (DOB ${patient.date_of_birth})? ` +
      'This cannot be undone. Visit note finalization is a separate step.',
    )) return

    setPendingCompleteId(appointment.id)
    setCompleteError(null)
    setCheckInError(null)
    setCheckedIn(null)
    setCompleted(null)

    try {
      const response = await apiFetch(
        `${API_BASE_URL}/appointments/${appointment.id}/complete`,
        { method: 'POST' },
      )
      if (!response.ok) {
        setCompleteError({
          day: appointment.scheduled_date,
          message: await getApiErrorMessage(response),
        })
        return
      }

      setResult((current) => current?.day === appointment.scheduled_date
        ? {
            ...current,
            entries: current.entries.map((item) => item.appointment.id === appointment.id
              ? { ...item, appointment: { ...item.appointment, status: 'completed' } }
              : item),
          }
        : current)
      setCompleted({ day: appointment.scheduled_date, appointmentId: appointment.id, patientName, dateOfBirth: patient.date_of_birth })
    } catch {
      setCompleteError({
        day: appointment.scheduled_date,
        message: 'The appointment could not be completed. Try again.',
      })
    } finally {
      setPendingCompleteId(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()

    async function loadSchedule() {
      try {
        const response = await apiFetch(
          `${API_BASE_URL}/schedule?day=${encodeURIComponent(day)}`,
          { signal: controller.signal },
        )

        if (!response.ok) {
          throw new Error(await getApiErrorMessage(response))
        }

        const entries: DailyScheduleEntry[] = await response.json()
        if (!controller.signal.aborted) {
          setResult({ day, entries })
          setFailure(null)
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setResult(null)
          setFailure({
            day,
            message: requestError instanceof TypeError
              ? 'The server could not be reached. Try again.'
              : requestError instanceof Error
                ? requestError.message
                : 'The schedule could not be loaded.',
          })
        }
      }
    }

    void loadSchedule()
    return () => controller.abort()
  }, [day])

  const entries = result?.day === day ? result.entries : null
  const error = failure?.day === day ? failure.message : null

  return (
    <main className="search-page">
      <section className="search-panel schedule-panel">
        <button className="back-button" type="button" onClick={onBack}>
          Patient directory
        </button>

        <h1>Clinic schedule</h1>

        <div className="schedule-controls">
          <button
            className="secondary-action-button"
            type="button"
            aria-label="Previous day"
            onClick={() => onDayChange(moveDate(day, -1))}
          >
            <span aria-hidden="true">‹</span><span className="schedule-step-label"> Previous day</span>
          </button>
          <label className="schedule-date-field" htmlFor="schedule-day">
            <span>Schedule date</span>
            <input
              id="schedule-day"
              type="date"
              value={day}
              onChange={(event) => {
                if (event.target.value) onDayChange(event.target.value)
              }}
            />
          </label>
          <button
            className="secondary-action-button"
            type="button"
            onClick={() => onDayChange(localDate())}
          >
            Today
          </button>
          <button
            className="secondary-action-button"
            type="button"
            aria-label="Next day"
            onClick={() => onDayChange(moveDate(day, 1))}
          >
            <span className="schedule-step-label">Next day </span><span aria-hidden="true">›</span>
          </button>
        </div>

        {patientError && <p className="form-error" role="alert">{patientError}</p>}
        {checkInError?.day === day && (
          <p className="form-error" role="alert">{checkInError.message}</p>
        )}
        {completeError?.day === day && (
          <p className="form-error" role="alert">{completeError.message}</p>
        )}
        {completed?.day === day && (
          <p className="empty-message" role="status">
            {completed.patientName} completed appointment #{completed.appointmentId}. <PatientDob value={completed.dateOfBirth} />
          </p>
        )}
        {checkedIn?.day === day && (
          <p className="empty-message" role="status">
            {checkedIn.patientName} checked in for appointment #{checkedIn.appointmentId}. <PatientDob value={checkedIn.dateOfBirth} />
          </p>
        )}

        {!entries && !error && (
          <p className="empty-message" role="status">Loading schedule...</p>
        )}
        {error && <p className="form-error" role="alert">{error}</p>}
        {entries && entries.length === 0 && (
          <p className="empty-message">No appointments for this date.</p>
        )}

        {entries && entries.length > 0 && (
          <>
            <p className="schedule-count" role="status">
              {entries.length} appointment{entries.length === 1 ? '' : 's'}
            </p>
            <div className="clinic-schedule-head" aria-hidden="true">
              <span>Time</span><span>Patient / DOB</span><span>Visit</span><span>Status</span><span>Actions</span>
            </div>
            <ol className="clinic-schedule-list">
              {entries.map((entry) => {
                const { appointment, patient } = entry
                return (
                  <li className="clinic-schedule-row" key={appointment.id}>
                    <div className="schedule-time">
                      <time dateTime={`${appointment.scheduled_date}T${appointment.start_time}`}>
                        {formatTime(appointment.start_time)}
                      </time>
                      <span>{appointment.duration_minutes} min</span>
                    </div>
                    <div className="schedule-entry-detail">
                      <button
                        type="button"
                        className="schedule-patient-link"
                        aria-describedby={'schedule-dob-' + appointment.id}
                        onClick={() => onOpenPatient(patient.id, appointment.id)}
                      >
                        {patient.preferred_name || patient.first_name} {patient.last_name}
                      </button>
                      <div><PatientDob value={patient.date_of_birth} id={'schedule-dob-' + appointment.id} /></div>
                    </div>
                    <p className="schedule-reason">{appointment.reason_for_visit}</p>
                    <span className={`appointment-status appointment-status-${appointment.status}`}>
                      {statusLabels[appointment.status]}
                    </span>
                    <div className="schedule-row-actions">
                      {day === localDate() &&
                        (appointment.status === 'scheduled' ||
                          (appointment.status === 'checked_in' &&
                            checkedIn?.appointmentId === appointment.id && checkedIn.day === day)) && (
                        <div className="appointment-actions">
                          <button
                            type="button"
                            className="secondary-action-button"
                            disabled={pendingCheckInId !== null || pendingCompleteId !== null ||
                              appointment.status !== 'scheduled'}
                            aria-label={
                              appointment.status === 'checked_in'
                                ? `${patient.preferred_name || patient.first_name} ${patient.last_name} checked in`
                                : `Check in ${patient.preferred_name || patient.first_name} ${patient.last_name} for the ${formatTime(appointment.start_time)} appointment`
                            }
                            onClick={() => void checkIn(entry)}
                          >
                            {appointment.status === 'checked_in'
                              ? 'Checked In'
                              : pendingCheckInId === appointment.id
                                ? 'Checking in...'
                                : 'Check In'}
                          </button>
                        </div>
                      )}
                      {(appointment.status === 'checked_in' ||
                        appointment.status === 'completed') && (
                        <div className="appointment-actions">
                          {appointment.visit_note_id === null ? (
                            <button
                              type="button"
                              className="secondary-action-button"
                              aria-label={`Start visit note for ${patient.preferred_name || patient.first_name} ${patient.last_name}, ${appointment.scheduled_date} at ${formatTime(appointment.start_time)}`}
                              disabled={pendingCompleteId !== null}
                              onClick={() => onStartVisitNote(patient.id, appointment.id)}
                            >
                              Start visit note
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="secondary-action-button"
                              aria-label={`${appointmentNoteAction(appointment)} #${appointment.visit_note_id} for ${patient.preferred_name || patient.first_name} ${patient.last_name}`}
                              disabled={pendingCompleteId !== null}
                              onClick={() => {
                                if (appointment.visit_note_id !== null) {
                                  onOpenVisitNote(patient.id, appointment.id, appointment.visit_note_id)
                                }
                              }}
                            >
                              {appointmentNoteAction(appointment)}
                            </button>
                          )}
                          {appointment.status === 'checked_in' &&
                            appointment.scheduled_date <= localDate() && (
                            <button
                              type="button"
                              className="secondary-action-button"
                              disabled={pendingCheckInId !== null || pendingCompleteId !== null}
                              aria-label={`Complete appointment for ${patient.preferred_name || patient.first_name} ${patient.last_name}, ${appointment.scheduled_date} at ${formatTime(appointment.start_time)}`}
                              onClick={() => void completeVisit(entry)}
                            >
                              {pendingCompleteId === appointment.id ? 'Completing...' : 'Complete Appointment'}
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </li>
                )
              })}
            </ol>
          </>
        )}
      </section>
    </main>
  )
}

export default ClinicSchedule
