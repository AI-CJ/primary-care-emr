import clinicWelcome from '../assets/practice-welcome.webp'
import { useResource } from '../useResource'
import { groupPortalLabOrders, reportDay } from '../portalLabGroups'
import { useEffect, useId, useState } from 'react'
import { apiFetch, API_BASE_URL } from '../api'
import { localDate } from '../date'
import { groupPortalAppointments, formatPortalTime, formatPortalDate } from '../portalAppointments'
import type { PortalAppointmentSummary, PortalLabOrder } from '../types'
import type { PortalSection } from '../portalNavigation'
import { WorkspaceIcon, type WorkspaceIconName } from './WorkspaceIcon'

type AppointmentState = { status: 'loading' | 'error' } | { status: 'ready'; appointments: PortalAppointmentSummary[] }
const actions: { section: PortalSection; title: string; description: string; icon: WorkspaceIconName }[] = [
  { section: 'visits', title: 'Appointments & visits', description: 'Review appointments and visit instructions', icon: 'calendar' },
  { section: 'results', title: 'Test results & referrals', description: 'See released results and referral information', icon: 'results' },
  { section: 'health', title: 'My health', description: 'Medications, conditions, allergies and vital signs', icon: 'health' },
  { section: 'messages', title: 'Messages', description: 'Write to your provider, office staff or billing', icon: 'messages' },
  { section: 'documents', title: 'Documents', description: 'Find documents and submit outside records', icon: 'documents' },
  { section: 'immunizations', title: 'Vaccinations', description: 'Review your recorded vaccines and dates', icon: 'audit' },
  { section: 'care', title: 'Care plan', description: 'Review your health goals and progress', icon: 'heart' },
  { section: 'billing', title: 'Billing', description: 'Balance, insurance, statements and financial assistance', icon: 'billing' },
  { section: 'preferences', title: 'Settings', description: 'Choose how you receive clinic updates', icon: 'settings' },
]

function LatestSharedResult({ patientId, onOpen }: { patientId?: number; onOpen: (id?: number) => void }) {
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
        const shared = groupPortalLabOrders(orders).recent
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
      <p>Reported <time dateTime={latest.result.reported_at}>{formatPortalDate(reportDay(latest.result.reported_at))}</time></p>
    </> : <p>{status === 'loading' ? 'Loading shared results…' : status === 'error' ? 'Results could not be loaded.' : 'No results have been shared yet.'}</p>}
    <button type="button" className="secondary-action-button" onClick={() => onOpen(latest?.id)}>{latest?.result ? 'View this result' : 'View test results'}</button>
  </section>
}

export default function PortalHome({ onNavigate, onReport, onThread, patientId, active = true }: { onNavigate: (section: PortalSection) => void; onReport: (id?: number) => void; onThread?: (id: number) => void; patientId?: number; active?: boolean }) {
  const taskId = useId()
  const inbox = useResource<{ id: number; subject: string; awaiting_staff: boolean }[]>('/portal/messages', 0, 'Messages could not be loaded.', active && patientId === undefined)
  const reply = inbox.data?.find(thread => !thread.awaiting_staff)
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
        if (!controller.signal.aborted) setResult({ status: 'ready', appointments: records })
      } catch {
        if (!controller.signal.aborted) setResult({ status: 'error' })
      }
    }
    void load()
    return () => controller.abort()
  }, [patientId, active, refresh])

  const { todayOpen, upcoming } = groupPortalAppointments(result.status === 'ready' ? result.appointments : [], localDate())
  const next = upcoming[0]
  const first = todayOpen[0] ?? next

  return <>
    <div className="portal-home">
    <div className="portal-feed">
    <section className="portal-next-visit" aria-labelledby="portal-next-visit-title">
      <div>{first && <div className="visit-date-tile" aria-hidden="true">
          <span>{new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' }).format(new Date(first.scheduled_date + 'T12:00:00Z'))}</span>
          <strong>{Number(first.scheduled_date.slice(-2))}</strong></div>}
        <h2 id="portal-next-visit-title"><WorkspaceIcon name="calendar" size={20} /> Your appointments</h2>
        {result.status === 'loading' && <p role="status">Loading appointments…</p>}
        {result.status === 'error' && <><p role="alert">We couldn't load your appointments.</p><button type="button" onClick={() => setRefresh(n => n + 1)}>Try again</button></>}
        {todayOpen.length > 0 && <div className="home-visit-group"><h3>Today</h3>
          {todayOpen.map(visit => <div key={visit.id}><p className="next-visit-date">
            <time dateTime={visit.scheduled_date + 'T' + visit.start_time}>{formatPortalTime(visit.start_time)}</time></p>
            <p>{visit.reason_for_visit} · {visit.status === 'checked_in' ? 'Checked in' : 'Scheduled'}</p></div>)}
        </div>}
        {next && <div className="home-visit-group"><h3>Next scheduled visit</h3><p className="next-visit-date">
          <time dateTime={next.scheduled_date + 'T' + next.start_time}>{formatPortalDate(next.scheduled_date, true)} · {formatPortalTime(next.start_time)}</time></p>
          <p>{next.reason_for_visit}</p></div>}
        {result.status === 'ready' && !next && !todayOpen.length && <p>No upcoming appointments are listed.</p>}
      </div>
      <button className="next-visit-action" type="button" onClick={() => onNavigate('visits')}>View appointments <span aria-hidden="true">→</span></button>
    </section>
    {onThread && reply && <button type="button" className="portal-reply-shortcut"
      onClick={() => onThread(reply.id)}>Care team replied · {reply.subject}</button>}
    {patientId === undefined && <nav className="portal-shortcuts" aria-label="Patient shortcuts">
      {actions.filter(action => ['messages', 'documents', 'billing'].includes(action.section)).map(action =>
        <button key={action.section} type="button" aria-label={'Open ' + action.title} onClick={() => onNavigate(action.section)}>
          <WorkspaceIcon name={action.icon} size={21} />{action.title}
        </button>)}
    </nav>}
    {patientId === undefined && <img className="portal-home-photo" src={clinicWelcome} alt="" loading="lazy" />}
    {active && <LatestSharedResult key={patientId ?? 'self'} patientId={patientId} onOpen={onReport} />}
    </div>
    <div className="portal-directory"><h2 className="portal-home-heading">Explore your portal</h2>
    <nav className="portal-task-grid" aria-label={patientId === undefined ? 'Patient portal sections' : 'Patient portal preview sections'}>{actions.filter(action => patientId === undefined || !['preferences', 'billing', 'messages'].includes(action.section)).map(action =>
      <button className="portal-task" type="button" key={action.section}
        aria-labelledby={taskId + action.section + "-title"} aria-describedby={taskId + action.section + "-description"}
        onClick={() => onNavigate(action.section)}>
        <span className="portal-task-icon"><WorkspaceIcon name={action.icon} size={26} /></span>
        <span><strong id={taskId + action.section + "-title"}>{action.title}</strong><small id={taskId + action.section + "-description"}>{action.description}</small></span><span className="portal-task-arrow" aria-hidden="true">›</span>
      </button>)}</nav></div>
    </div>
  </>
}
