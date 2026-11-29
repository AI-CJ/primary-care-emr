import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { localDate } from '../date'
import { formatPortalDate } from '../portalAppointments'
import './Billing.css'

type Insurance = { payer: string; member_id: string; group_number: string; subscriber: string; relationship: string; effective_on: string; revision: number }
type Application = { id: number; submitted_on: string; household_size: number; annual_income: number; note: string; status: string; decision_note: string | null; award_cents: number }
type Document = { kind: string; id: number; day: string; title: string; fields: Record<string,string> }
type Posting = { id: number; type: string; description: string; posted_on: string; service_on: string; change_cents: number; balance_cents: number }
type Account = { activity: Posting[]; patient_id: number; patient_name: string; balance_cents: number | null; insurance: Insurance | null; documents: Document[]; applications: Application[] }
type QueueItem = { id: number; patient_id: number; patient_name: string; submitted_on: string }
type Save = (url: string, method: string, payload: object, notice: string) => Promise<boolean>
const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const money = (cents: number) => currency.format(cents / 100)
const cents = (value: FormDataEntryValue | null) => Math.round(Number(value) * 100)

function useRead<T>(path: string, revision: number, active = true) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    async function read() {
      try {
        const res = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!res.ok) throw new Error(await getApiErrorMessage(res))
        const value = await res.json() as T
        if (!controller.signal.aborted) { setData(value); setError('') }
      } catch (err) {
        if (!controller.signal.aborted) { setData(null); setError(err instanceof Error ? err.message : 'Billing could not be loaded.') }
      }
    }
    void read()
    return () => controller.abort()
  }, [path, revision, active])
  return { data, error }
}

function download(doc: Document, account: Account) {
  const body = ['Primary Care EMR · Patient accounts', 'Fictional demonstration record', doc.title,
    account.patient_name + ' · Chart #' + account.patient_id, formatPortalDate(doc.day), '',
    ...Object.entries(doc.fields).map(([name,value]) => name + ': ' + value)].join('\r\n')
  const url = URL.createObjectURL(new Blob([body], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = doc.kind.toLowerCase().replaceAll(' ', '-') + '-' + doc.id + '.txt'
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const rowsPerPage = 6

function YearFilter({ label, dates, value, onChange }: {
  label: string; dates: string[]; value: string; onChange: (year: string) => void
}) {
  const years = [...new Set(dates.map(day => day.slice(0, 4)))].sort().reverse()
  if (years.length < 2) return null
  return <label>{label}<select value={value} onChange={event => onChange(event.target.value)}>
    <option value="">All years</option>{years.map(year => <option key={year}>{year}</option>)}
  </select></label>
}

function AccountActivity({ activity }: { activity: Posting[] }) {
  const [year, setYear] = useState('')
  const [limit, setLimit] = useState(rowsPerPage)
  const filtered = activity.filter(row => row.posted_on.startsWith(year))
  return <section className="billing-panel" aria-label="Account activity">
    <header><h3>Account activity</h3><YearFilter label="Posting year" dates={activity.map(row => row.posted_on)}
      value={year} onChange={next => { setYear(next); setLimit(rowsPerPage) }} /></header>
    {filtered.length === 0 ? <p>No transactions have posted.</p> :
      <ul className="bill-postings">{filtered.slice(0, limit).map(row => <li key={row.id}>
        <div><strong>{row.type}</strong><span>{money(row.change_cents)}</span></div>
        <p>{row.description}</p>
        <small>Posted {formatPortalDate(row.posted_on)}{row.service_on !== row.posted_on && <> · Service {formatPortalDate(row.service_on)}</>}</small>
        <small>{row.balance_cents < 0 ? 'Credit after posting' : 'Balance after posting'} {money(Math.abs(row.balance_cents))}</small>
      </li>)}</ul>}
    {filtered.length > limit && <button type="button" onClick={() => setLimit(limit + rowsPerPage)}>Show older transactions</button>}
  </section>
}

function BillingDocuments({ account }: { account: Account }) {
  const [filter, setFilter] = useState('')
  const [year, setYear] = useState('')
  const [limit, setLimit] = useState(rowsPerPage)
  const [printDocument, setPrintDocument] = useState<Document | null>(null)
  useEffect(() => {
    if (!printDocument) return
    function finish() { setPrintDocument(null) }
    window.addEventListener('afterprint', finish)
    window.print()
    return () => window.removeEventListener('afterprint', finish)
  }, [printDocument])
  const visible = account.documents.filter(d => (!filter || d.kind === filter) && d.day.startsWith(year))
  return <section className="billing-panel"><header><h3>Statements, receipts and tax records</h3>
    <div className="bill-document-filters"><YearFilter label="Document year" dates={account.documents.map(doc => doc.day)}
      value={year} onChange={next => { setYear(next); setLimit(rowsPerPage) }} />
    <label>Document type<select value={filter} onChange={e => { setFilter(e.target.value); setLimit(rowsPerPage) }}>
      <option value="">All documents</option>{['Billing statement','Itemized receipt','Annual payment summary','Shared document'].map(t => <option key={t} value={t}>{t === 'Annual payment summary' ? 'Annual tax records' : t}</option>)}
    </select></label></div></header>
    {visible.length === 0 && <p>No documents in this category.</p>}
    {visible.slice(0, limit).map(d => <details key={d.kind + d.id} className="bill-document"><summary><strong>{d.title}</strong><small>{formatPortalDate(d.day)}</small></summary>
      <dl>{Object.entries(d.fields).map(([label,value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <div className="bill-actions"><button type="button" onClick={() => setPrintDocument(d)}>Print or save PDF</button>
        <button type="button" onClick={() => download(d, account)}>Download text copy</button></div>
    </details>)}
    {visible.length > limit && <button type="button" onClick={() => setLimit(limit + rowsPerPage)}>Show more documents</button>}
    {printDocument && createPortal(<article className="billing-printout">
      <p>Primary Care EMR · Patient accounts</p><h1>{printDocument.title}</h1>
      <p>{account.patient_name} · Chart #{account.patient_id}<br/>{formatPortalDate(printDocument.day)}</p>
      <dl>{Object.entries(printDocument.fields).map(([label,value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <p>Fictional demonstration record</p>
    </article>, document.body)}
  </section>
}

function Coverage({ insurance, name, save, editable, busy }: { insurance: Insurance | null; name: string; editable: boolean; busy: boolean; save: Save }) {
  // Keep the version that the patient opened until they save or discard their edits.
  const [original, setOriginal] = useState<Insurance | null | undefined>(undefined)
  const editing = original !== undefined
  const [dirty, setDirty] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const fields = Object.fromEntries(new FormData(e.currentTarget))
    if (await save('/portal/billing/insurance', 'PUT', {...fields, revision: original?.revision ?? 0}, 'Insurance information saved.')) {
      setOriginal(undefined); setDirty(false)
    }
  }
  return <section className="billing-panel"><header><h3>Insurance</h3>
    {editable && !editing && <button type="button" onClick={() => setOriginal(insurance)}>{insurance ? 'Update insurance' : 'Add insurance'}</button>}</header>
    {editing && original?.revision !== insurance?.revision && <p role="status">Your saved coverage changed while you were editing. Cancel to open the latest version.</p>}
    {editing ? <form data-unsaved={dirty || undefined} onChange={() => setDirty(true)} onSubmit={submit}><fieldset disabled={busy}>
      <label>Insurance company<input name="payer" maxLength={120} required defaultValue={original?.payer}/></label>
      <label>Member ID<input name="member_id" maxLength={80} required defaultValue={original?.member_id}/></label>
      <label>Group number (optional)<input name="group_number" maxLength={80} defaultValue={original?.group_number}/></label>
      <label>Policyholder name<input name="subscriber" maxLength={120} required defaultValue={original?.subscriber ?? name}/></label>
      <label>Relationship to policyholder<select name="relationship" defaultValue={original?.relationship ?? 'self'}>{['self','spouse','dependent','other'].map(r => <option key={r}>{r}</option>)}</select></label>
      <label>Coverage effective date<input type="date" name="effective_on" max={localDate()} defaultValue={original?.effective_on} required/></label>
      <div className="bill-actions"><button>Save insurance</button><button type="button" onClick={() => { setOriginal(undefined); setDirty(false) }}>Cancel</button></div>
    </fieldset></form> : insurance ? <><h4>{insurance.payer}</h4><dl>
      <div><dt>Member ID</dt><dd>{insurance.member_id}</dd></div>{insurance.group_number && <div><dt>Group</dt><dd>{insurance.group_number}</dd></div>}
      <div><dt>Policyholder</dt><dd>{insurance.subscriber} ({insurance.relationship})</dd></div><div><dt>Effective</dt><dd>{formatPortalDate(insurance.effective_on)}</dd></div></dl></> : <p>No current insurance on file.</p>}
  </section>
}

function Assistance({ account, staff, busy, archived, save, base }: { account: Account; staff: boolean; archived: boolean; busy: boolean; save: Save; base: string }) {
  const [applying, setApplying] = useState(false)
  const [dirty, setDirty] = useState(false)
  async function apply(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    if (await save('/portal/billing/assistance','POST',{ household_size: Number(data.get('household')), annual_income: Number(data.get('income')), note: data.get('note') }, 'Application sent to patient accounts.')) {
      setApplying(false); setDirty(false)
    }
  }
  return <section className="billing-panel"><h3>Financial assistance</h3>
    {!staff && !applying && !account.applications.some(a => a.status === 'pending') && <>
      <p>Request help with your visit costs. Patient accounts will review your application.</p>
      <button onClick={() => setApplying(true)}>Apply for assistance</button></>}
    {applying && <form onSubmit={apply} onChange={() => setDirty(true)} data-unsaved={dirty || undefined}><fieldset disabled={busy}>
      <label>People in household<input type="number" name="household" required min="1" max="100"/></label>
      <label>Annual household income before taxes ($)<input type="number" name="income" required min="0" max="100000000" step="1"/></label>
      <label>Anything else to consider? (optional)<textarea name="note" maxLength={1000}/></label>
      <div className="bill-actions"><button>Submit application</button><button type="button" onClick={() => { setApplying(false); setDirty(false) }}>Cancel</button></div>
    </fieldset></form>}
    {account.applications.map(a => <article key={a.id} className="bill-application"><h4>Application · {formatPortalDate(a.submitted_on)}</h4>
      <p>{a.status === 'pending' ? 'Awaiting review' : a.status === 'approved' ? 'Approved · ' + money(a.award_cents) + ' credited' : 'Declined'}</p>
      {staff && <p>Household of {a.household_size} · Annual income {money(a.annual_income * 100)}</p>}
      {a.note && <p>{a.note}</p>}{a.decision_note && <p>{a.decision_note}</p>}
      {staff && !archived && a.status === 'pending' && <DecisionForm path={base + '/applications/' + a.id + '/decision'} balance={account.balance_cents ?? 0} busy={busy} save={save}/>}
    </article>)}
    {staff && !account.applications.length && <p>No applications on this account.</p>}
  </section>
}

function DecisionForm({ path, balance, busy, save }: { path: string; balance: number; busy: boolean; save: Save }) {
  const [decision,setDecision] = useState('')
  return <form onSubmit={e => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    void save(path,'POST',{status: decision, decision_note: data.get('note'), award_cents: decision === 'approved' ? cents(data.get('award')) : 0},'Decision recorded.')
  }}><fieldset disabled={busy}>
    <label>Decision<select value={decision} required onChange={e => setDecision(e.target.value)}><option value="">Select decision</option><option value="approved" disabled={balance <= 0}>Approve credit</option><option value="declined">Decline</option></select></label>
    {decision === 'approved' && <label>Credit amount ($)<input type="number" name="award" min=".01" max={balance/100} step=".01" required/></label>}
    <label>Explanation for patient<textarea name="note" maxLength={500} required/></label><button>Record decision</button>
  </fieldset></form>
}

function EntryForm({ base, busy, save }: { base: string; busy: boolean; save: Save }) {
  const reference = useRef('')
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const data = new FormData(form)
    reference.current ||= crypto.randomUUID()
    if (await save(base + '/entries', 'POST', {kind: data.get('kind'), service_on: data.get('service'), description: data.get('description'),
      amount_cents: cents(data.get('amount')), reference: reference.current}, 'Transaction posted.')) {
      reference.current = ''; form.reset()
    }
  }
  return <details className="billing-panel"><summary>Post an account transaction</summary><form onSubmit={submit}><fieldset disabled={busy}>
    <label>Transaction type<select name="kind"><option value="charge">Charge</option><option value="payment">Patient payment received</option><option value="insurance">Insurance payment</option><option value="adjustment">Plan adjustment</option></select></label>
    <label>Service date<input name="service" type="date" required max={localDate()} defaultValue={localDate()}/></label>
    <label>Item or service<input name="description" maxLength={200} required/></label>
    <label>Amount ($)<input name="amount" type="number" min=".01" step=".01" max="1000000" required/></label>
    <button>Post transaction</button></fieldset></form></details>
}

export default function Billing({ patientId, archived = false, active = true }: { patientId?: number; archived?: boolean; active?: boolean }) {
  const base = patientId === undefined ? '/portal/billing' : '/patients/' + patientId + '/billing'
  const [revision, setRevision] = useState(0)
  const {data: account, error} = useRead<Account>(base, revision, active)
  const [busy, setBusy] = useState(false)
  const running = useRef(false)
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const save: Save = async (url,method,payload,message) => {
    if (running.current) return false
    running.current = true; setBusy(true); setNotice(''); setActionError('')
    try {
      const res = await apiFetch(API_BASE_URL + url, {method,headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
      if (!res.ok) throw new Error(await getApiErrorMessage(res))
      setNotice(message); setRevision(n => n+1); return true
    } catch (err) { setActionError(err instanceof Error ? err.message : 'Unable to save.'); return false }
    finally { running.current = false; setBusy(false) }
  }
  return <section className="billing" aria-label="Billing account">
    {error && <p role="alert">{error} <button onClick={() => setRevision(n => n+1)}>Retry billing</button></p>}
    {!account && !error && <p role="status">Loading account…</p>}
    {notice && <p role="status">{notice}</p>}{actionError && <p role="alert">{actionError} <button type="button" onClick={() => { setActionError(''); setRevision(n => n + 1) }}>Refresh billing</button></p>}
    {account && <><div className="bill-balance"><div><small>Patient accounts</small><h3>{(account.balance_cents ?? 0) < 0 ? 'Account credit' : 'Current amount owed'}</h3></div>
      <strong>{account.balance_cents === null ? 'No posted activity' : money(Math.abs(account.balance_cents))}</strong></div>
      <div className="bill-columns"><div><AccountActivity activity={account.activity}/><BillingDocuments account={account}/>{patientId !== undefined && !archived && <EntryForm base={base} busy={busy} save={save}/>}</div><div>
        <Coverage insurance={account.insurance} name={account.patient_name} editable={patientId === undefined} busy={busy} save={save}/>
        <Assistance account={account} staff={patientId !== undefined} archived={archived} busy={busy} base={base} save={save}/>
      </div></div></>}
  </section>
}

export function BillingQueue({ onOpen, chartError }: { onOpen: (id: number) => void; chartError: string | null }) {
  const [revision,setRevision] = useState(0)
  const {data,error} = useRead<QueueItem[]>('/admin/billing/applications',revision)
  return <main className="search-page"><section className="search-panel billing"><header className="search-panel-header">
    <div><p className="workspace-eyebrow">Patient accounts</p><h1>Billing</h1><p>Review assistance applications. Open a patient’s Billing tab to manage their account.</p></div>
    <button onClick={() => setRevision(n => n+1)}>Refresh</button></header><h2>Assistance applications</h2>
    {error && <p role="alert">{error}</p>}{chartError && <p role="alert">{chartError}</p>}
    {!error && !data && <p role="status">Loading applications…</p>}
    {data?.length === 0 && <p>No applications awaiting review.</p>}
    {data?.map(a => <div className="bill-queue-row" key={a.id}><button onClick={() => onOpen(a.patient_id)}>{a.patient_name}</button><span>Submitted {formatPortalDate(a.submitted_on)}</span></div>)}
  </section></main>
}
