import PatientDob from './PatientDob'
import { useEffect, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import { localDate } from '../date'
import type { StaffDestination } from '../workspaceNavigation'
import type { DailyScheduleEntry } from '../types'
import { WorkspaceIcon } from './WorkspaceIcon'
import { destinationIcon } from '../workspaceIcons'
import { formatPortalDate, formatPortalTime } from '../portalAppointments'
import { formatWorkQueueCount } from '../workQueueCount'

const queues = {
  messages: { title: 'Messages awaiting reply', description: 'Open conversations waiting for your team' },
  records: { title: 'Submitted records', description: 'Review records sent by patients' },
  requests: { title: 'Appointment requests', description: 'Review requested changes' },
  results: { title: 'Lab results to review', description: 'Review returned results and release them to patients' },
  followups: { title: 'Open follow-ups', description: 'Review outstanding care tasks' },
  checkout: { title: 'Lab checkout', description: 'Check patients out after all specimens are collected' },
  referrals: { title: 'Pending referrals', description: 'Review specialist referrals' },
  goals: { title: 'Active care goals', description: 'Review ongoing care plans' },
} as const
type QueueId = keyof typeof queues
type QueueSummary = Record<QueueId, number> & { checkout_patients?: { name: string; date_of_birth: string }[] }
const deskQueues: QueueId[] = ['checkout', 'requests', 'messages', 'records']
const followUpQueues: QueueId[] = ['results', 'followups', 'referrals', 'goals']
const adminQueues = [...deskQueues, ...followUpQueues]
const clinicalInbox: QueueId[] = ['results', 'messages', 'records']
const careQueues: QueueId[] = ['followups', 'referrals', 'goals', 'requests']
const clinicianQueues = [...clinicalInbox, ...careQueues]
const previewLimit = 3
type LoadState<T> = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; data: T }

async function loadRows<T>(path: string, signal: AbortSignal): Promise<T[]> {
  const response = await apiFetch(API_BASE_URL + path, { signal })
  if (!response.ok) throw new Error(await getApiErrorMessage(response))
  const data: unknown = await response.json()
  if (!Array.isArray(data)) throw new Error('Unexpected record format.')
  return data as T[]
}

type DashboardProps = {
  isAdmin: boolean
  onNavigate: (destination: StaffDestination) => void
  onOpenVisit: (patientId: number, appointmentId: number) => void
  chartError: string | null
}

export default function StaffDashboard({ onNavigate, onOpenVisit, chartError, isAdmin }: DashboardProps) {
  const [day, setDay] = useState(localDate)
  const [revision, setRevision] = useState(0)
  const [schedule, setSchedule] = useState<LoadState<DailyScheduleEntry[]>>({ status: 'loading' })
  const [counts, setCounts] = useState<LoadState<QueueSummary>>({ status: 'loading' })
  const visibleQueues = isAdmin ? adminQueues : clinicianQueues
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    async function refreshSchedule() {
      try {
        const data = await loadRows<DailyScheduleEntry>('/schedule?day=' + encodeURIComponent(day), signal)
        if (!signal.aborted) setSchedule({ status: 'ready', data })
      } catch (reason) {
        if (!signal.aborted) setSchedule({ status: 'error', message: reason instanceof Error ? reason.message : 'Could not load schedule.' })
      }
    }
    async function refreshCounts() {
      try {
        const response = await apiFetch(API_BASE_URL + (isAdmin ? '/admin/worklists/counts' : '/worklists/counts'), { signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const data: unknown = await response.json()
        if (data === null || typeof data !== 'object' || !visibleQueues.every(id => {
          const count = (data as Record<string, unknown>)[id]
          return typeof count === 'number' && Number.isSafeInteger(count) && count >= 0
        })) throw new Error('Unexpected work-queue summary.')
        const summary = data as QueueSummary
        if (isAdmin && (!Array.isArray(summary.checkout_patients) || summary.checkout_patients.length !== Math.min(2, summary.checkout) ||
            !summary.checkout_patients.every(p => p && typeof p.name === 'string' && typeof p.date_of_birth === 'string'))) throw new Error('Unexpected checkout summary.')
        if (!signal.aborted) setCounts({ status: 'ready', data: summary })
      } catch (reason) {
        if (!signal.aborted) setCounts({ status: 'error', message: reason instanceof Error ? reason.message : 'Could not load work queues.' })
      }
    }
    void refreshSchedule()
    void refreshCounts()
    return () => controller.abort()
  }, [day, revision, visibleQueues, isAdmin])

  function refresh() {
    setSchedule({ status: 'loading' })
    setCounts({ status: 'loading' })
    setDay(localDate())
    setRevision(current => current + 1)
  }
  const entries = schedule.status === 'ready' ? schedule.data : []
  const scheduled = entries.filter(entry => entry.appointment.status === 'scheduled').length
  const checkedIn = entries.filter(entry => entry.appointment.status === 'checked_in').length
  const [arrivalFilter, setArrivalFilter] = useState<'all' | 'checked_in'>('all')
  const [periodFilter, setPeriodFilter] = useState('')
  const roster = entries.filter(({appointment}) =>
    (arrivalFilter === 'all' || appointment.status === 'checked_in') &&
    (!periodFilter || (appointment.start_time < '12:00' ? 'Morning' : 'Afternoon') === periodFilter))
  const openVisits = roster.filter(({ appointment }) => ['checked_in', 'scheduled'].includes(appointment.status))
  const preview = openVisits.length ? openVisits.slice(0, previewLimit) : roster.slice(-previewLimit)
  const dayLoad = [
    { label: 'Morning', count: entries.filter(({ appointment }) => appointment.start_time < '12:00').length },
    { label: 'Afternoon', count: entries.filter(({ appointment }) => appointment.start_time >= '12:00').length },
  ]
  function queueGroup(title: string, ids: QueueId[], className: string) {
    return <section className={'queue-section ' + className} aria-label={title}>
      <h2 className="dashboard-section-title">{title}</h2>
      {counts.status === 'error' && <p role="alert">Work-queue counts unavailable. {counts.message} Refresh the dashboard to retry.</p>}
      <div className="dashboard-queue-grid">{ids.map(id => {
        let description: React.ReactNode = queues[id].description
        if (counts.status === 'error') description = 'Open queue to review its records'
        if (id === 'checkout' && counts.status === 'ready') {
          const patients = counts.data.checkout_patients ?? []
          const more = counts.data.checkout - patients.length
          description = patients.length ? <span className="checkout-identities">
            {patients.map((patient, slot) => <span key={slot}>{patient.name} <PatientDob value={patient.date_of_birth} /></span>)}
            {more > 0 && <span>{more} more</span>}</span> : 'No patients ready for checkout'
        }
        return <button className="dashboard-queue" key={id} type="button" onClick={() => onNavigate(id)}>
          <span className="queue-heading"><span className="queue-icon"><WorkspaceIcon name={destinationIcon(id)} size={22} /></span><span>{queues[id].title}</span><WorkspaceIcon name="arrow" size={15} /></span>
          <strong className={counts.status === 'ready' ? 'queue-count' : 'queue-count queue-count-unavailable'}>{counts.status === 'ready' ? formatWorkQueueCount(counts.data[id]) : counts.status === 'error' ? 'Unavailable' : 'Loading…'}</strong>
          <span className={id === 'checkout' ? 'checkout-description' : 'queue-description'}>{description}</span>
        </button>
      })}</div>
    </section>
  }
  return <main className="staff-dashboard">
    <header className="dashboard-heading">
      <div className="role-heading"><span className="role-heading-icon"><WorkspaceIcon name={isAdmin ? 'audit' : 'clinician'} size={27} /></span>
        <div><p className="workspace-eyebrow"><time dateTime={day}>{formatPortalDate(day)}</time></p><h1>Dashboard</h1></div></div>
      <button type="button" className="secondary-action-button" onClick={refresh}>Refresh dashboard</button>
    </header>
    <div className="dashboard-columns">
    {isAdmin ? queueGroup('Front desk', deskQueues, 'front-desk-queues') : queueGroup('Clinical work queues', clinicalInbox, 'clinical-inbox')}
    <section className="dashboard-schedule" aria-labelledby="dashboard-schedule-title">
      <div><h2 id="dashboard-schedule-title">Today's schedule</h2>
        {schedule.status === 'loading' && <p role="status">Loading schedule…</p>}
        {schedule.status === 'error' && <p role="alert">Schedule unavailable. {schedule.message}</p>}
        {schedule.status === 'ready' && <dl className="dashboard-metrics">
          <div><dt>Appointments</dt><dd>{entries.length}</dd></div>
          <div><dt>Scheduled</dt><dd>{scheduled}</dd></div>
          <div><dt>Checked in</dt><dd>{checkedIn}</dd></div>
        </dl>}
      </div>
      <div className="dashboard-actions">
        {isAdmin && <button type="button" onClick={() => onNavigate('desk')}>Lab check-in and collection <span aria-hidden="true">→</span></button>}
        <button type="button" onClick={() => onNavigate('patients')}>Find a patient <span aria-hidden="true">→</span></button></div>
      {schedule.status === 'ready' && entries.length > 0 && <div className="clinic-day-load" aria-label="Appointments by time of day" role="group">
        {dayLoad.map(period => <button type="button" key={period.label} aria-pressed={periodFilter === period.label}
          aria-label={period.label + ' appointments, ' + period.count} onClick={() => setPeriodFilter(periodFilter === period.label ? '' : period.label)}>
          <span>{period.label}</span><meter aria-hidden="true" min={0} max={entries.length} value={period.count} aria-label={period.label + ' appointments'} /><strong>{period.count}</strong>
        </button>)}
      </div>}
      {chartError && <p role="alert">{chartError}</p>}
      {schedule.status === 'ready' && <div className="roster">
        <div className="roster-filter" role="group" aria-label="Appointment status">
          <button type="button" aria-pressed={arrivalFilter === 'all' && !periodFilter} onClick={() => { setArrivalFilter('all'); setPeriodFilter('') }}>All visits</button>
          <button type="button" aria-pressed={arrivalFilter === 'checked_in'} onClick={() => setArrivalFilter('checked_in')}>Checked in</button>
        </div>
        {roster.length ? <table aria-label="Today's appointments">
          <thead><tr><th scope="col">Time</th><th scope="col">Patient / visit</th><th scope="col">Status</th></tr></thead>
          <tbody>{preview.map(({ appointment, patient }) => <tr key={appointment.id} data-status={appointment.status}>
            <td><time dateTime={appointment.start_time}>{formatPortalTime(appointment.start_time)}</time></td>
            <td><button type="button" className="roster-patient" aria-describedby={'roster-dob-' + appointment.id} onClick={() => onOpenVisit(patient.id, appointment.id)}>
              {patient.preferred_name || patient.first_name} {patient.last_name}</button>
              <small><PatientDob value={patient.date_of_birth} id={'roster-dob-' + appointment.id} /></small>
              <small>{appointment.reason_for_visit}</small></td>
            <td><span className={'roster-status status-' + appointment.status}>{{
              scheduled: 'Scheduled', checked_in: 'Checked in', completed: 'Completed', cancelled: 'Cancelled', no_show: 'No-show',
            }[appointment.status]}</span></td>
          </tr>)}</tbody>
        </table> : <p>{periodFilter ? 'No matching appointments for this part of the day.' : arrivalFilter === 'all' ? 'No appointments scheduled today.' : 'No patients are currently checked in.'}</p>}
      </div>}
      <div className="dashboard-actions roster-all"><button type="button" onClick={() => onNavigate('schedule')}>
        Open clinic schedule{schedule.status === 'ready' && entries.length > 0 ? ' (' + entries.length + ')' : ''} <span aria-hidden="true">→</span>
      </button></div>
    </section>
    {isAdmin ? queueGroup('Clinical follow-up', followUpQueues, 'follow-up-queues') : queueGroup('Care follow-up', careQueues, 'follow-up-queues')}
    </div>
  </main>
}
