import { formatTimestamp } from '../date'
import type { Renewal } from './MedicationRenewal'
import { reportDay } from '../portalLabGroups'
import type { MessageLocation, ReportContext } from '../portalNavigation'
import PatientDob from './PatientDob'
import { useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { usePostingReference } from '../billingData'
import { useResource } from '../useResource'
import PracticeContacts from './PracticeContacts'
import './Communication.css'

const teams = { office: 'Office staff', provider: 'Your provider', billing: 'Billing' }
type Team = keyof typeof teams
type Thread = { id: number; subject: string; patient: string; date_of_birth: string; recipient: Team; awaiting_staff: boolean; updated_at: string }
type SharedReport = { kind: 'lab_report'; order_id: number; test_name: string; reported_at: string; collected_on: string; result_text: string }
type Item = { renewal?: Renewal; report?: SharedReport | null; id: number; author?: string; patient_sender: boolean; sent_at: string; body: string }

function Composer({base, thread, report, subject, reviewRenewal, onSent, onCancel}: {base: string; report?: ReportContext; subject?: string; reviewRenewal?: boolean; thread?: Thread; onSent: (id: number) => void; onCancel?: () => void}) {
  const [busy, setBusy] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [error, setError] = useState('')
  const running = useRef(false)
  const reference = usePostingReference()
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (running.current) return
    const form = event.currentTarget
    const fields = new FormData(form)
    const body = String(fields.get('body')).trim()
    const data = thread ? {thread_id: thread.id, body} : {recipient: report ? 'provider' : fields.get('recipient'), report: report ? { kind: 'lab_report', order_id: report.orderId } : undefined, subject: String(fields.get('subject')).trim(), body}
    running.current = true; setBusy(true); setError('')
    try {
      const response = await apiFetch(API_BASE_URL + base + (thread ? '/reply' : ''), {method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...data, reference:reference(data)})})
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      const result = await response.json()
      form.reset(); setDirty(false); onSent(result.id)
    } catch (e) { setError(e instanceof Error ? e.message : 'Message could not be sent.') }
    finally { running.current = false; setBusy(false) }
  }
  return <form className="correspondence-form" data-unsaved={dirty || undefined} onChange={() => setDirty(true)} onSubmit={submit}>
    <fieldset disabled={busy}><legend>{thread ? 'Reply to this conversation' : 'New message'}</legend>
      {!thread && <>{report && <p>Attached report: {report.name} · {reportDay(report.reportedAt)}</p>}
        <label>Send to<select name="recipient" required disabled={Boolean(report)} defaultValue={report || subject ? 'provider' : ''}><option value="" disabled>Choose a recipient</option>
        {Object.entries(teams).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label>Subject<input name="subject" defaultValue={report ? ('Question about ' + report.name).slice(0, 120) : subject ?? ''} maxLength={120} required/></label></>}
      <label>{thread ? 'Your reply' : 'Your message'}<textarea name="body" maxLength={4000} rows={4} required/></label>
      <div className="comm-actions"><button>{reviewRenewal ? 'Record renewal review' : thread ? 'Send reply' : 'Send message'}</button>
        {onCancel && <button type="button" onClick={onCancel}>Cancel</button>}</div>
    </fieldset>{error && <p role="alert">{error}</p>}
  </form>
}

function Conversation({base, thread, staff, revision, refresh}: {base: string; thread: Thread; staff: boolean; revision: number; refresh: () => void}) {
  const [sentReplies, setSentReplies] = useState(0)
  const {data, error} = useResource<Item[]>(base + '/thread?thread_id=' + thread.id, revision, 'This conversation could not be loaded.')
  const team = thread.recipient === 'provider' && staff ? 'Provider' : teams[thread.recipient]
  return <article className="conversation" aria-label="Open conversation"><h3 tabIndex={-1}>{thread.subject}</h3><p>{thread.patient} · <PatientDob value={thread.date_of_birth} /> · {team}</p>
    {error && <p role="alert">{error}</p>}{!data && !error && <p role="status">Loading conversation…</p>}
    {data?.[0]?.renewal && <div className="portal-result-text">
      <strong>Renewal · {data[0].renewal.status === 'reviewed' ? 'Reviewed' : 'Awaiting review'}</strong>
      <p>{data[0].renewal.medication}</p>
      <p>This request asks the clinician to review a medication renewal.</p>
    </div>}
    {data?.[0] && 'report' in data[0] && (data[0].report ? <details className="portal-result-text">
      <summary>{data[0].report.test_name} · {reportDay(data[0].report.reported_at)}</summary>
      <p>Collected {data[0].report.collected_on}</p><p>{data[0].report.result_text}</p>
    </details> : <p>The attached report is no longer available.</p>)}
    <ol className="message-history">{data?.map(item => <li key={item.id} data-own={item.patient_sender !== staff}>
      <header><strong>{item.patient_sender ? (staff ? 'Patient' : 'You') : (staff ? item.author ?? team : team)}</strong><time dateTime={item.sent_at}>{formatTimestamp(item.sent_at)}</time></header>
      <p>{item.body}</p></li>)}</ol>
    {data && <Composer key={sentReplies} reviewRenewal={staff && data[0]?.renewal?.status === 'awaiting_review'} base={base} thread={thread} onSent={() => {
      setSentReplies(value => value + 1)
      refresh()
    }}/>}
  </article>
}

export default function MessageCenter({staff = false, admin = false, active = true, initiallyAwaiting = false, location, onNavigate}: {location?: MessageLocation; onNavigate?: (view: MessageLocation, replace: boolean) => void; staff?: boolean; admin?: boolean; active?: boolean; initiallyAwaiting?: boolean}) {
  const base = staff ? '/staff/messages' : '/portal/messages'
  const [revision, setRevision] = useState(0)
  const {data, error} = useResource<Thread[]>(base, revision, 'Messages could not be loaded.', active)
  const [local, setLocal] = useState<MessageLocation>({ thread: null, composing: false })
  const { thread: selected, composing: compose } = location ?? local
  function move(thread: number | null, composing: boolean, replace = false) {
    const next = { thread, composing }
    if (onNavigate) onNavigate(next, replace)
    else setLocal(next)
  }
  const [filter, setFilter] = useState('')
  const [awaiting, setAwaiting] = useState(initiallyAwaiting)
  const [notice, setNotice] = useState('')
  const container = useRef<HTMLDivElement>(null)
  const focusAfterAction = useRef('')
  const previousView = useRef({ selected, compose })
  useLayoutEffect(() => {
    const previous = previousView.current
    previousView.current = { selected, compose }
    if (!active) { focusAfterAction.current = ''; return }
    if (!focusAfterAction.current && (previous.selected !== selected || previous.compose !== compose)) {
      if (compose) focusAfterAction.current = location?.report ? 'textarea[name="body"]' : 'select[name="recipient"]'
      else if (selected !== null) focusAfterAction.current = '.conversation h3'
      else focusAfterAction.current = previous.selected ? '[data-thread-id="' + previous.selected + '"]' : '.new-message'
    }
    if (!focusAfterAction.current) return
    const target = container.current?.querySelector<HTMLElement>(focusAfterAction.current)
    if (target) {
      focusAfterAction.current = ''
      target.focus()
    }
  })
  const thread = data?.find(t => t.id === selected)
  const rows = data?.filter(t => (!filter || t.recipient === filter) && (!awaiting || t.awaiting_staff))
  const refresh = () => setRevision(n => n + 1)
  function open(id: number | null, writing = false) {
    if (id === selected && writing === compose) return
    if (container.current?.querySelector('form[data-unsaved="true"]') && !window.confirm('Discard this message draft?')) return
    if (writing) focusAfterAction.current = 'select[name="recipient"]'
    else if (id !== null) focusAfterAction.current = '.conversation h3'
    else if (selected !== null) focusAfterAction.current = '[data-thread-id="' + selected + '"]'
    else focusAfterAction.current = '.new-message'
    move(id, writing); setNotice('')
  }
  const inner = <div className="comm-workspace" ref={container}>
    {!compose && !(staff && thread) && <div className="comm-toolbar"><div><h3>{staff ? 'Team inbox' : 'Your conversations'}</h3><p>{staff ? (admin ? 'Office and billing messages' : 'Messages to the provider') : 'Send a non-urgent question to the practice.'}</p></div>
      <div className="comm-actions">{!staff && <button className="new-message" onClick={() => open(null,true)}>New message</button>}
        <button onClick={refresh}>Refresh inbox</button></div></div>}
    {error && <p role="alert">{error}</p>}{notice && <p className="comm-notice" role="status" tabIndex={-1}>{notice}</p>}
    {compose ? <Composer key={location?.report?.orderId ?? 'general'} subject={location?.subject} report={location?.report} base={base} onCancel={() => open(null)} onSent={id => {focusAfterAction.current = '.conversation h3';move(id, false, true);setNotice('Message sent.');refresh()}}/> :
      thread ? <><button className="comm-back" onClick={() => open(null)}>← Back to conversations</button>
        <Conversation key={thread.id} base={base} thread={thread} staff={staff} revision={revision} refresh={() => {focusAfterAction.current = '.comm-notice';setNotice('Reply sent.');refresh()}}/></> :
      <><div className="inbox-filters">{staff && <label className="comm-filter">Reply status<select value={awaiting ? 'awaiting' : 'all'}
        onChange={event => setAwaiting(event.target.value === 'awaiting')}>
        <option value="all">All conversations</option><option value="awaiting">Awaiting staff reply</option>
      </select></label>}{admin && <label className="comm-filter">Mailbox<select value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="">Office and billing</option><option value="office">Office staff</option><option value="billing">Billing</option></select></label>}</div>
      {!data && !error && <p role="status">Loading conversations…</p>}
      {rows?.length === 0 && <p>{awaiting ? 'No conversations awaiting a reply.' : 'No conversations in this inbox yet.'}</p>}
      <ul className="comm-list">{rows?.map(t => <li key={t.id}><button data-thread-id={t.id} onClick={() => open(t.id)}>
        <span className="thread-identity">
          {staff && <span className="thread-patient"><strong>{t.patient}</strong> · <PatientDob value={t.date_of_birth} /></span>}
          <strong>{t.subject}</strong>
          <small>{t.recipient === 'provider' && staff ? 'Provider' : teams[t.recipient]}</small>
        </span>
        <span><b className="comm-status" data-waiting={t.awaiting_staff}>{t.awaiting_staff ? 'Awaiting staff reply' : 'Staff replied'}</b>
          <small><time dateTime={t.updated_at}>{formatTimestamp(t.updated_at)}</time></small></span></button></li>)}</ul></>}
  </div>
  return staff ? <main className="search-page"><section className="search-panel"><h1>Patient messages</h1>{inner}</section></main> :
    <>{inner}<PracticeContacts/></>
}
