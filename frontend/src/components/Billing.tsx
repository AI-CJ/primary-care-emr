import PatientDob from './PatientDob'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { localDate } from '../date'
import { formatPortalDate } from '../portalAppointments'
import { money, useBillingRead, usePostingReference } from '../billingData'
import { Allocate, PaymentPlans, Reverse, type Charge, type Plan, type Save } from './PaymentPlans'
import VisitCosts, { type ChargeCost } from './VisitCosts'
import './Billing.css'

type Insurance = { payer: string; member_id: string; group_number: string; subscriber: string; relationship: string; effective_on: string; revision: number }
type Application = { messages: { body: string; from_staff: boolean; due_on: string | null; sent_on: string; operator?: string }[]; id: number; submitted_on: string; household_size: number; annual_income: number; note: string; status: string; decision_note: string | null; award_cents: number }
type Document = { kind: string; id: number; day: string; title: string; fields: Record<string,string> }
type Posting = { operator?: string; can_reverse?: boolean; target_charge_id?: number | null; id: number; type: string; description: string; posted_on: string; service_on: string; change_cents: number; balance_cents: number }
type Account = { charge_costs: ChargeCost[]; unapplied_credit_cents: number; plans: Plan[]; charges?: Charge[]; activity: Posting[]; patient_id: number; patient_name: string; date_of_birth: string; balance_cents: number | null; insurance: Insurance | null; documents: Document[]; applications: Application[] }
const cents = (value: FormDataEntryValue | null) => Math.round(Number(value) * 100)

function documentIdentity(account: Account) {
  return `${account.patient_name} · DOB ${account.date_of_birth} · Chart #${account.patient_id}`
}

const statementMonth = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' })

function documentTitle(doc: Document) {
  return doc.kind === 'Billing statement'
    ? 'Account statement · ' + statementMonth.format(new Date(doc.day + 'T12:00:00Z'))
    : doc.title
}

function jumpTo(element: HTMLElement | null) {
  if (!element) return
  element.focus({ preventScroll: true })
  element.scrollIntoView({ block: 'start' })
}

function download(doc: Document, account: Account) {
  const body = ['Primary Care EMR · Patient accounts', 'Fictional demonstration record', documentTitle(doc),
    documentIdentity(account), formatPortalDate(doc.day), '',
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

function AccountActivity({ activity, base, save, busy, editable }: { activity: Posting[]; base: string; save: Save; busy: boolean; editable: boolean }) {
  const [year, setYear] = useState('')
  const [limit, setLimit] = useState(rowsPerPage)
  const filtered = activity.filter(row => row.posted_on.startsWith(year))
  return <section className="billing-panel" aria-label="Account activity">
    <header><h3 id="bill-activity" tabIndex={-1}>Account activity</h3><YearFilter label="Posting year" dates={activity.map(row => row.posted_on)}
      value={year} onChange={next => { setYear(next); setLimit(rowsPerPage) }} /></header>
    {filtered.length === 0 ? <p>No transactions have posted.</p> :
      <ul className="bill-postings">{filtered.slice(0, limit).map(row => <li key={row.id}>
        <div><strong>{row.type}</strong><span>{money(row.change_cents)}</span></div>
        <p>{row.description}</p>
        {row.target_charge_id && <small>Applied to charge #{row.target_charge_id}</small>}
        {row.operator && <small>Posted by {row.operator}</small>}
        {editable && row.can_reverse && <Reverse id={row.id} base={base} save={save} busy={busy}/>}
        <small>Posted {formatPortalDate(row.posted_on)}{row.service_on !== row.posted_on && <> · Service {formatPortalDate(row.service_on)}</>}</small>
        <small>{row.balance_cents < 0 ? 'Credit after posting' : 'Balance after posting'} {money(Math.abs(row.balance_cents))}</small>
      </li>)}</ul>}
    {filtered.length > limit && <button type="button" onClick={() => setLimit(limit + rowsPerPage)}>Show older transactions</button>}
  </section>
}

function DocumentDetails({ doc, activity }: { doc: Document; activity: Posting[] }) {
  if (doc.kind !== 'Billing statement') {
    return <dl>{Object.entries(doc.fields).map(([label, value]) =>
      <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  }
  const period = doc.day.slice(0, 7)
  const entries = activity.filter(row => row.posted_on.startsWith(period)).reverse()
  return <>
    <dl className="statement-balances"><div><dt>Opening balance</dt><dd>{doc.fields['Opening balance']}</dd></div></dl>
    <table className="statement-entries" aria-label="Statement transactions">
      <thead><tr><th scope="col">Posted</th><th scope="col">Service</th><th scope="col">Amount</th></tr></thead>
      <tbody>{entries.map(entry => <tr key={entry.id}>
        <td><time dateTime={entry.posted_on}>{formatPortalDate(entry.posted_on, true)}</time></td>
        <td>{entry.description}<small>{entry.type} #{entry.id} · Service {formatPortalDate(entry.service_on, true)}</small></td>
        <td>{money(entry.change_cents)}</td>
      </tr>)}</tbody>
    </table>
    <dl className="statement-balances"><div className="closing-balance"><dt>Closing balance</dt><dd>{doc.fields['Closing balance']}</dd></div></dl>
  </>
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
  return <section className="billing-panel"><header><h3 id="bill-documents" tabIndex={-1}>Statements, receipts and tax records</h3>
    <div className="bill-document-filters"><YearFilter label="Document year" dates={account.documents.map(doc => doc.day)}
      value={year} onChange={next => { setYear(next); setLimit(rowsPerPage) }} />
    <label>Document type<select value={filter} onChange={e => { setFilter(e.target.value); setLimit(rowsPerPage) }}>
      <option value="">All documents</option>{['Billing statement','Itemized receipt','Annual payment summary','Shared document'].map(t => <option key={t} value={t}>{t === 'Annual payment summary' ? 'Annual tax records' : t}</option>)}
    </select></label></div></header>
    {visible.length === 0 && <p>No documents in this category.</p>}
    {visible.slice(0, limit).map(d => <details key={d.kind + d.id} className="bill-document"><summary><strong>{documentTitle(d)}</strong><small>{formatPortalDate(d.day)}</small></summary>
      <p>{documentIdentity(account)}</p>
      <DocumentDetails doc={d} activity={account.activity} />
      <div className="bill-actions"><button type="button" onClick={() => setPrintDocument(d)}>Print or save PDF</button>
        <button type="button" onClick={() => download(d, account)}>Download text copy</button></div>
    </details>)}
    {visible.length > limit && <button type="button" onClick={() => setLimit(limit + rowsPerPage)}>Show more documents</button>}
    {printDocument && createPortal(<article className="billing-printout">
      <p>Primary Care EMR · Patient accounts</p><h1>{documentTitle(printDocument)}</h1>
      <p>{documentIdentity(account)}<br/>{formatPortalDate(printDocument.day)}</p>
      <DocumentDetails doc={printDocument} activity={account.activity} />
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
  return <section className="billing-panel"><header><h3 id="bill-insurance" tabIndex={-1}>Insurance</h3>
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

function Correspondence({application, base, staff, editable, save, busy}: {application: Application; base: string; staff: boolean; editable: boolean; save: Save; busy: boolean}) {
  const reference = usePostingReference()
  const last = application.messages.at(-1)
  return <><ul className="assistance-thread">{application.messages.map((m, i) => <li key={i}>
    <strong>{m.from_staff ? 'Patient accounts' : 'Patient'}</strong> · {formatPortalDate(m.sent_on)}{m.operator && ' · ' + m.operator}
    <p>{m.body}</p>{m.due_on && <small>Reply requested by {formatPortalDate(m.due_on)}</small>}</li>)}</ul>
    {editable && application.status === 'pending' && (staff || last?.from_staff) &&
      <details key={application.messages.length}><summary>{staff ? 'Request information' : 'Reply to patient accounts'}</summary><form onSubmit={async e => {
        e.preventDefault()
        const form = new FormData(e.currentTarget)
        const body = {application_id: application.id, revision: application.messages.length, body: form.get('message'), due_on: form.get('due')}
        await save(base + (staff ? '/assistance/follow-up' : '/assistance/reply'), 'POST', {...body, reference: reference(body)}, 'Message sent.')
      }}><fieldset disabled={busy}><label>Message<textarea name="message" required maxLength={500}/></label>
        {staff && <label>Reply requested by<input type="date" name="due" defaultValue={localDate()} min={localDate()} required/></label>}
        <button>Send message</button></fieldset></form></details>}</>
}

function Assistance({ account, staff, busy, archived, save, base, applicationId }: { account: Account; applicationId: number | null; staff: boolean; archived: boolean; busy: boolean; save: Save; base: string }) {
  const selectedHeading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (applicationId !== null) jumpTo(selectedHeading.current ?? document.getElementById('bill-assistance'))
  }, [applicationId])
  const [applying, setApplying] = useState(false)
  const [dirty, setDirty] = useState(false)
  async function apply(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    if (await save('/portal/billing/assistance','POST',{ household_size: Number(data.get('household')), annual_income: Number(data.get('income')), note: data.get('note') }, 'Application sent to patient accounts.')) {
      setApplying(false); setDirty(false)
    }
  }
  return <section className="billing-panel"><h3 id="bill-assistance" tabIndex={-1}>Financial assistance</h3>
    {!staff && !applying && !account.applications.some(a => a.status === 'pending') && <>
      <p>Request help with your visit costs. Patient accounts will review your application.</p>
      <button onClick={() => setApplying(true)}>Apply for assistance</button></>}
    {applying && <form onSubmit={apply} onChange={() => setDirty(true)} data-unsaved={dirty || undefined}><fieldset disabled={busy}>
      <label>People in household<input type="number" name="household" required min="1" max="100"/></label>
      <label>Annual household income before taxes ($)<input type="number" name="income" required min="0" max="100000000" step="1"/></label>
      <label>Anything else to consider? (optional)<textarea name="note" maxLength={1000}/></label>
      <div className="bill-actions"><button>Submit application</button><button type="button" onClick={() => { setApplying(false); setDirty(false) }}>Cancel</button></div>
    </fieldset></form>}
    {account.applications.map(a => <article key={a.id} className="bill-application"><h4 ref={a.id === applicationId ? selectedHeading : undefined} tabIndex={-1}>Application · {formatPortalDate(a.submitted_on)}</h4>
      {staff && a.id === applicationId && <p>{account.patient_name} · <PatientDob value={account.date_of_birth} /></p>}
      <p>{a.status === 'pending' ? 'Awaiting review' : a.status === 'approved' ? 'Approved · ' + money(a.award_cents) + ' credited' : 'Declined'}</p>
      {staff && <p>Household of {a.household_size} · Annual income {money(a.annual_income * 100)}</p>}
      {a.note && <p>{a.note}</p>}{a.decision_note && <p>{a.decision_note}</p>}
      <Correspondence application={a} base={base} staff={staff} editable={!archived} busy={busy} save={save}/>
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

export default function Billing({ patientId, applicationId = null, archived = false, active = true }: { patientId?: number; applicationId?: number | null; archived?: boolean; active?: boolean }) {
  const base = patientId === undefined ? '/portal/billing' : '/patients/' + patientId + '/billing'
  const [revision, setRevision] = useState(0)
  const {data: account, error} = useBillingRead<Account>(base, revision, active)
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
  const staff = patientId !== undefined
  return <section className="billing" aria-label="Billing account">
    {error && <p role="alert">{error} <button onClick={() => setRevision(n => n+1)}>Retry billing</button></p>}
    {!account && !error && <p role="status">Loading account…</p>}
    {notice && <p role="status">{notice}</p>}{actionError && <p role="alert">{actionError} <button type="button" onClick={() => { setActionError(''); setRevision(n => n + 1) }}>Refresh billing</button></p>}
    {account && <>
      <div className={staff ? 'staff-billing-overview' : 'patient-billing-overview'}>
        <div className="bill-balance">
          <div>{staff && <small>{account.patient_name} · <PatientDob value={account.date_of_birth} /></small>}
            <h3>{(account.balance_cents ?? 0) < 0 ? 'Account credit' : 'Current amount owed'}</h3></div>
          <strong>{account.balance_cents === null ? 'No posted activity' : money(Math.abs(account.balance_cents))}</strong>
          <nav className="account-jumps" aria-label="Billing account sections">
            {[['activity', 'Activity'], ['documents', 'Statements'], ['insurance', 'Insurance'], ['assistance', 'Financial assistance']].map(([id, label]) =>
              <button type="button" key={id} onClick={() => jumpTo(document.getElementById('bill-' + id))}>{label}</button>)}
          </nav>
        </div>
        {staff && !archived && <div className="staff-posting-actions">
          <EntryForm base={base} busy={busy} save={save}/>
          <Allocate charges={account.charges ?? []} plans={account.plans} base={base} save={save} busy={busy}/>
        </div>}
        <VisitCosts charges={account.charge_costs} unapplied={account.unapplied_credit_cents} />
      </div>
      <div className="bill-columns"><div>
        <AccountActivity activity={account.activity} base={base} save={save} busy={busy} editable={staff && !archived}/>
        <PaymentPlans plans={account.plans}/><BillingDocuments account={account}/>
      </div><div>
        <Coverage insurance={account.insurance} name={account.patient_name} editable={!staff} busy={busy} save={save}/>
        <Assistance account={account} staff={staff} applicationId={applicationId} archived={archived} busy={busy} base={base} save={save}/>
      </div></div></>}
  </section>
}
