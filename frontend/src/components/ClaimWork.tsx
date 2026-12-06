import PatientDob from './PatientDob'
import { useRef, useState, type FormEvent } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { money, useBillingRead } from '../billingData'
import { formatPortalDate } from '../portalAppointments'

const stages = {
  review: 'Charge review', submitted: 'Submitted', denied: 'Denial follow-up',
  resubmitted: 'Resubmitted', settled: 'Remittance posted',
}
type Stage = keyof typeof stages
type ClaimEvent = { stage: Exclude<Stage, 'review'>; at: string; operator: string; note?: string;
  amount_cents?: number; payer?: string; payer_cents?: number; adjustment_cents?: number }
type Visit = { id: number; patient: string; date_of_birth: string; patient_id: number; service_on: string; reason: string;
  payer: string | null; stage: Stage; history: ClaimEvent[] }

function ClaimDetail({ visit, refresh }: { visit: Visit; refresh: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [mode, setMode] = useState('settled')
  const retry = useRef({ body: '', reference: '' })
  const submitted = visit.history[0]
  const stage = visit.stage === 'review' ? 'submitted' : visit.stage === 'denied' ? 'resubmitted' : mode
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const cents = (key: string) => Math.round(Number(form.get(key)) * 100)
    const fields = stage === 'submitted' ? { payer: form.get('payer'), amount_cents: cents('charge') }
      : stage === 'settled' ? { note: form.get('note'), payer_cents: cents('paid'), adjustment_cents: cents('adjusted') }
      : { note: form.get('note') }
    const action = { revision: visit.history.length, stage, ...fields }
    const body = JSON.stringify(action)
    if (retry.current.body !== body) retry.current = { body, reference: crypto.randomUUID() }
    setBusy(true)
    setError('')
    try {
      const result = await apiFetch(API_BASE_URL + '/admin/billing/claims/' + visit.id, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...action, reference: retry.current.reference }),
      })
      if (!result.ok) throw new Error(await getApiErrorMessage(result))
      refresh()
    } catch (err) { setError(err instanceof Error ? err.message : 'The claim could not be saved.') }
    finally { setBusy(false) }
  }
  return <div className="claim-detail">
    <p>{visit.reason} · Encounter #{visit.id} · Chart #{visit.patient_id}</p>
    {submitted && <p><strong>{money(submitted.amount_cents!)} reviewed charge</strong> · {submitted.payer}</p>}
    {visit.history.length > 0 && <ol aria-label="Claim history">{visit.history.map((entry, index) =>
      <li key={index}><strong>{stages[entry.stage]}</strong> · {entry.operator} · {formatPortalDate(entry.at.slice(0, 10))}
        {entry.note && <div>{entry.note}</div>}
        {entry.stage === 'settled' && <div>Payer {money(entry.payer_cents!)} · Adjustment {money(entry.adjustment_cents!)}
          {' · Patient portion '}{money(submitted.amount_cents! - entry.payer_cents! - entry.adjustment_cents!)}</div>}</li>)}</ol>}
    {visit.stage !== 'settled' && <form className="bill-desk-filters" onSubmit={save}>
      {stage === 'submitted' && <><label>Reviewed charge ($)<input name="charge" type="number" step=".01" min=".01" max="1000000" required /></label>
        <label>Simulated payer<input name="payer" defaultValue={visit.payer ?? ''} maxLength={120} required /></label></>}
      {(visit.stage === 'submitted' || visit.stage === 'resubmitted') && <label>Payer response
        <select value={mode} onChange={e => setMode(e.target.value)}><option value="settled">Remittance</option><option value="denied">Denial</option></select></label>}
      {stage === 'settled' && <><label>Payer payment ($)<input name="paid" type="number" min="0" step=".01" max="1000000" required /></label>
        <label>Contractual adjustment ($)<input name="adjusted" type="number" min="0" step=".01" max="1000000" required /></label></>}
      {stage !== 'submitted' && <label>{stage === 'denied' ? 'Denial reason' : stage === 'resubmitted' ? 'Resubmission details' : 'Remittance reference'}
        <input key={stage} name="note" maxLength={500} required /></label>}
      <button disabled={busy}>{stage === 'submitted' ? 'Submit reviewed claim' : stage === 'denied' ? 'Record denial'
        : stage === 'resubmitted' ? 'Resubmit claim' : 'Post remittance'}</button>
    </form>}
    {error && <p role="alert">{error}</p>}
  </div>
}

export type ClaimLocation = { view: 'claims'; filter?: string; search?: string; page?: number; open?: number | null }

type ClaimPage = { items: Omit<Visit, 'history'>[]; counts: Partial<Record<Stage, number>>; total: number; page: number }

function SelectedClaim({ id, revision, refresh }: { id: number; revision: number; refresh: () => void }) {
  const { data, error } = useBillingRead<Visit>('/admin/billing/claims/' + id, revision)
  if (error) return <p role="alert">{error}</p>
  return data ? <ClaimDetail key={data.history.length} visit={data} refresh={refresh} /> : <p role="status">Loading claim history…</p>
}

export default function ClaimWork({ revision, location, onNavigate, refresh, onOpenAccount }: {
  revision: number; location: ClaimLocation; onNavigate: (next: ClaimLocation) => void
  refresh: () => void; onOpenAccount: (id: number) => void
}) {
  const { filter = '', search = '', page = 0, open = null } = location
  const query = new URLSearchParams({ stage: filter, search, page: String(page) })
  const { data, error } = useBillingRead<ClaimPage>('/admin/billing/claims/page?' + query, revision)
  const rows = data?.items ?? []
  const current = data?.page ?? page
  const total = data?.total ?? 0
  return <section className="billing-panel" aria-label="Encounter claims"><h2>Encounter claims</h2>
    {data && <div className="claim-lanes" role="group" aria-label="Claim workflow filters">
      {(['review', 'submitted', 'denied', 'resubmitted', 'settled'] as Stage[]).map(stage => <button key={stage} data-stage={stage}
        aria-pressed={filter === stage} onClick={() => onNavigate({ ...location, filter: filter === stage ? '' : stage, page: 0 })}>
        <span>{stages[stage]}</span><b>{data.counts[stage] ?? 0}</b></button>)}</div>}
    <div className="bill-desk-filters"><label>Patient, chart or visit reason<input type="search" value={search}
      onChange={e => onNavigate({ ...location, search: e.target.value, page: 0 })} /></label>
      <label>Claim status<select value={filter} onChange={e => onNavigate({ ...location, filter: e.target.value, page: 0 })}>
        <option value="">All statuses</option>{Object.entries(stages).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label></div>
    {error && <p role="alert">{error}</p>}
    <p role="status">{data ? total + ' matching encounters' : !error ? 'Loading signed encounters…' : ''}</p>
    <ul className="claim-list">{rows.map(v => <li key={v.id}>
      <button className="claim-toggle" aria-expanded={open === v.id} onClick={() => onNavigate({ ...location, open: open === v.id ? null : v.id })}>
        <span>
          <span className="claim-patient"><strong>{v.patient}</strong><span className="claim-status" data-stage={v.stage}>{stages[v.stage]}</span></span>
          <small><PatientDob value={v.date_of_birth} id={'claim-dob-' + v.id} /></small>
          <small>{v.reason} · {formatPortalDate(v.service_on, true)}</small>
        </span>
      </button>
      {open === v.id && <><SelectedClaim key={v.id} id={v.id} revision={revision} refresh={refresh} />
        <button className="claim-account-link" aria-describedby={'claim-dob-' + v.id} onClick={() => onOpenAccount(v.patient_id)}>Open billing account for {v.patient}</button></>}</li>)}</ul>
    {total > 8 && <nav className="bill-actions" aria-label="Claim pages"><button disabled={!current} onClick={() => onNavigate({ ...location, page: current - 1 })}>Previous</button>
      <span>Page {current + 1} of {Math.ceil(total / 8)}</span><button disabled={(current + 1) * 8 >= total}
        onClick={() => onNavigate({ ...location, page: current + 1 })}>Next</button></nav>}
  </section>
}
