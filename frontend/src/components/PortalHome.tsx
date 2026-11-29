import { useEffect, useId, useState } from 'react'
import { apiFetch, API_BASE_URL } from '../api'
import { localDate } from '../date'
import { groupPortalAppointments, formatPortalAppointment, formatPortalDate } from '../portalAppointments'
import type { PortalAppointmentSummary, PortalLabOrder } from '../types'
import type { PortalSection } from '../portalNavigation'
import { WorkspaceIcon, type WorkspaceIconName } from './WorkspaceIcon'

type AppointmentState = { status: 'loading' | 'error' } | { status: 'ready'; next: PortalAppointmentSummary | undefined }
const actions: { section: PortalSection; title: string; description: string; icon: WorkspaceIconName }[] = [
  { section: 'visits', title: 'Appointments & visits', description: 'Review appointments and visit instructions', icon: 'calendar' },
  { section: 'results', title: 'Test results & referrals', description: 'See released results and referral information', icon: 'results' },
  { section: 'health', title: 'My health', description: 'Medications, conditions, allergies and vital signs', icon: 'health' },
  { section: 'messages', title: 'Messages', description: 'Write to your provider, office staff or billing', icon: 'messages' },
  { section: 'documents', title: 'Documents', description: 'Find documents and submit outside records', icon: 'history' },
  { section: 'immunizations', title: 'Vaccinations', description: 'Review your recorded vaccines and dates', icon: 'audit' },
  { section: 'care', title: 'Care plan', description: 'Review your health goals and progress', icon: 'heart' },
  { section: 'billing', title: 'Billing', description: 'Balance, insurance, statements and financial assistance', icon: 'billing' },
  { section: 'preferences', title: 'Settings', description: 'Choose how you receive clinic updates', icon: 'settings' },
]

function LatestSharedResult({ patientId, onOpen }: { patientId?: number; onOpen: () => void }) {
  const [latest, setLatest] = useState<PortalLabOrder | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  useEffect(() => {
    const controller = new AbortController()
    const path = patientId === undefined ? '/portal/lab-orders' : '/patients/' + patientId + '/portal-preview/lab-orders'
    async function load() {
      try {
        const response = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!response.ok) throw new Error()
        const orders: PortalLabOrder[] = await response.json()
        const shared = orders.filter(order => order.result !== null)
          .sort((a, b) => b.result!.reported_at.localeCompare(a.result!.reported_at) || b.id - a.id)
        if (!controller.signal.aborted) { setLatest(shared[0] ?? null); setStatus('ready') }
      } catch {
        if (!controller.signal.aborted) setStatus('error')
      }
    }
    void load()
    return () => controller.abort()
  }, [patientId])
  return <section className="portal-latest-result" aria-label="Latest shared result">
    <p className="portal-next-label"><WorkspaceIcon name="results" size={20} /> Latest shared result</p>
    {status === 'ready' && latest?.result ? <>
      <h3>{latest.test_name}</h3>
      <p>Reported <time dateTime={latest.result.reported_at}>{formatPortalDate(latest.result.reported_at.slice(0, 10))}</time></p>
    </> : <p>{status === 'loading' ? 'Loading shared results…' : status === 'error' ? 'Results could not be loaded.' : 'No results have been shared yet.'}</p>}
    <button type="button" className="secondary-action-button" onClick={onOpen}>View test results</button>
  </section>
}

export default function PortalHome({ onNavigate, patientId, active = true }: { onNavigate: (section: PortalSection) => void; patientId?: number; active?: boolean }) {
  const taskId = useId()
  const [result, setResult] = useState<AppointmentState>({ status: 'loading' })
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    async function load() {
      setResult({ status: 'loading' })
      try {
        const path = patientId === undefined ? '/portal/appointments' : '/patients/' + patientId + '/portal-preview/appointments'
        const response = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!response.ok) throw new Error('Appointments unavailable')
        const records: PortalAppointmentSummary[] = await response.json()
        const next = groupPortalAppointments(records, localDate()).upcoming[0]
        if (!controller.signal.aborted) setResult({ status: 'ready', next })
      } catch {
        if (!controller.signal.aborted) setResult({ status: 'error' })
      }
    }
    void load()
    return () => controller.abort()
  }, [patientId, active, refresh])

  const next = result.status === 'ready' ? result.next : undefined
  const dateLabel = next ? formatPortalAppointment(next) : ''

  return <div className="portal-home">
    <div className="portal-feed">
    <section className="portal-next-visit" aria-labelledby="portal-next-visit-title">
      <div>{next && <div className="visit-date-tile" aria-hidden="true">
          <span>{new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' }).format(new Date(next.scheduled_date + 'T12:00:00Z'))}</span>
          <strong>{Number(next.scheduled_date.slice(-2))}</strong></div>}
        <p className="portal-next-label"><WorkspaceIcon name="calendar" size={24} /> Upcoming care</p><h2 id="portal-next-visit-title">Your next appointment</h2>
        {result.status === 'loading' && <p role="status">Loading appointments…</p>}
        {result.status === 'error' && <><p role="alert">We couldn't load your appointments.</p><button type="button" onClick={() => setRefresh(n => n + 1)}>Try again</button></>}
        {result.status === 'ready' && (next ? <><p className="next-visit-date"><time dateTime={next.scheduled_date + 'T' + next.start_time}>{dateLabel}</time></p><p>{next.reason_for_visit}{next.status === 'checked_in' ? ' · Checked in' : ''}</p></> : <p>No upcoming appointments are listed.</p>)}
      </div>
      <button className="next-visit-action" type="button" onClick={() => onNavigate('visits')}>View appointments <span aria-hidden="true">→</span></button>
    </section>
    {active && <LatestSharedResult key={patientId ?? 'self'} patientId={patientId} onOpen={() => onNavigate('results')} />}
    </div>
    <div className="portal-directory"><h2 className="portal-home-heading">Your health at a glance</h2>
    <nav className="portal-task-grid" aria-label={patientId === undefined ? 'Patient portal sections' : 'Patient portal preview sections'}>{actions.filter(action => patientId === undefined || !['preferences', 'billing', 'messages'].includes(action.section)).map(action =>
      <button className="portal-task" type="button" key={action.section}
        aria-labelledby={taskId + action.section + "-title"} aria-describedby={taskId + action.section + "-description"}
        onClick={() => onNavigate(action.section)}>
        <span className="portal-task-icon"><WorkspaceIcon name={action.icon} size={26} /></span>
        <span><strong id={taskId + action.section + "-title"}>{action.title}</strong><small id={taskId + action.section + "-description"}>{action.description}</small></span><span className="portal-task-arrow" aria-hidden="true">›</span>
      </button>)}</nav></div>
  </div>
}
