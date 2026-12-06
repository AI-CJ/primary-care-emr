import PatientDob from './PatientDob'
import { useState, type FormEvent } from 'react'
import { money, useBillingRead } from '../billingData'
import { localDate } from '../date'
import { formatPortalDate } from '../portalAppointments'
import ClaimWork, { type ClaimLocation } from './ClaimWork'
import './Billing.css'

const ages = ['0-30', '31-60', '61-90', '91+'] as const
type AccountRow = { patient_id: number; patient_name: string; date_of_birth: string; filing_name: string; archived: boolean; has_activity: boolean;
  oldest_posted_on: string | null; balance_cents: number; buckets: Record<typeof ages[number], number> }
type SortField = 'name' | 'oldest' | 'balance' | typeof ages[number]
type Direction = 'asc' | 'desc'
type AccountOrder = { sort: SortField; direction: Direction }
const alphabetical: AccountOrder = { sort: 'name', direction: 'asc' }
const sortFields: { field: SortField; label: string; short: string }[] = [
  { field: 'name', label: 'Patient last name', short: 'Patient' },
  { field: 'oldest', label: 'Oldest open charge', short: 'Oldest open charge' },
  ...ages.map(age => ({ field: age, label: age + ' days', short: age + ' days' })),
  { field: 'balance', label: 'Balance', short: 'Balance' },
]

function orderLabel({ sort, direction }: AccountOrder) {
  if (sort === 'name') return direction === 'asc' ? 'A to Z' : 'Z to A'
  if (sort === 'oldest') return direction === 'asc' ? 'Oldest first' : 'Newest first'
  return direction === 'asc' ? 'Lowest first' : 'Highest first'
}

type Worklist = AccountOrder & { items: AccountRow[]; count: number; page: number; pages: number; as_of: string }
type Report = { start: string; end: string; opening_cents: number; closing_cents: number; receivable_cents: number; credit_cents: number;
  lines: { kind: string; label: string; count: number; amount_cents: number }[] }
type Application = { follow_up: string; due_on: string | null; id: number; patient_id: number; patient_name: string; date_of_birth: string; submitted_on: string }

type Installment = { patient_id: number; patient: string; date_of_birth: string; charge_id: number; due_on: string; due_cents: number; remaining_cents: number; past_due_cents: number }

const defaultFilters = () => ({ search: '', show: 'owed', age: 'all', charts: 'all', as_of: localDate() })
type AccountsLocation = { view: 'accounts'; assistancePage?: number; filter?: ReturnType<typeof defaultFilters>; order?: AccountOrder; page?: number }
type InstallmentsLocation = { view: 'installments'; all?: boolean; page?: number }
export type BillingDeskLocation = AccountsLocation | InstallmentsLocation | ClaimLocation | { view: 'report' }

type Page<T> = { items: T[]; page: number; total: number }
type Overview = { denied: number; past_due: number; assistance: number; receivable_cents: number; credit_cents: number }

function BillingPages({ page, total, onPage, label }: { page: number; total: number; onPage: (page: number) => void; label: string }) {
  if (total <= 8) return null
  return <nav className="bill-actions" aria-label={label}>
    <button disabled={page === 0} onClick={() => onPage(page - 1)}>Previous</button>
    <span>Page {page + 1} of {Math.ceil(total / 8)}</span>
    <button disabled={(page + 1) * 8 >= total} onClick={() => onPage(page + 1)}>Next</button>
  </nav>
}

function Installments({ revision, location, onNavigate, onOpen }: {
  revision: number; location: InstallmentsLocation
  onNavigate: (next: InstallmentsLocation) => void; onOpen: (id: number) => void
}) {
  const { all = false, page = 0 } = location
  const query = new URLSearchParams({ all_plans: String(all), page: String(page) })
  const { data, error } = useBillingRead<Page<Installment>>('/admin/billing/installments/page?' + query, revision)
  return <section className="billing-panel" aria-label="Installment follow-up"><h2>Installment follow-up</h2>
    <div className="bill-actions"><button aria-pressed={!all} onClick={() => onNavigate({ view: 'installments', all: false })}>Past due</button>
      <button aria-pressed={all} onClick={() => onNavigate({ view: 'installments', all: true })}>All open plans</button></div>
    {error && <p role="alert">{error}</p>}
    {data ? <><p role="status">{data.total} matching plans</p><ul className="bill-account-list">
      {data.items.map(row => <li key={row.charge_id}><div><button aria-describedby={'plan-dob-' + row.charge_id} onClick={() => onOpen(row.patient_id)}>{row.patient}</button>
        <small><PatientDob value={row.date_of_birth} id={'plan-dob-' + row.charge_id} /> · Charge #{row.charge_id}</small></div>
        <div className="installment-amount" data-overdue={row.past_due_cents > 0}><strong>{row.past_due_cents ? money(row.past_due_cents) + ' past due' : money(row.due_cents) + ' next installment'}</strong>
        <small>Due {formatPortalDate(row.due_on, true)}</small><small>{money(row.remaining_cents)} remaining</small></div></li>)}</ul>
      <BillingPages label="Installment pages" page={data.page} total={data.total}
        onPage={page => onNavigate({ ...location, page })} /></> : !error && <p>Loading installment plans…</p>}
  </section>
}

const accountDate = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })

function AgingTable({ rows, order, onSort, onOpen }: {
  rows: AccountRow[]; order: AccountOrder; onSort: (field: SortField) => void; onOpen: (id: number) => void
}) {
  if (!rows.length) return <p>No accounts match these filters.</p>
  return <table className="account-aging" aria-label="Patient account aging">
    <thead><tr>{sortFields.map(({ field, label, short }) => {
      const active = field === order.sort
      const direction = order.direction === 'asc' ? 'ascending' : 'descending'
      return <th scope="col" key={field} aria-label={'Sort by ' + label.toLowerCase()} aria-sort={active ? direction : undefined}
        className={ages.some(age => age === field) ? 'aging-bucket' : undefined}>
        <span className="account-column-label">{short}</span>
        <button type="button" aria-label={'Sort by ' + label.toLowerCase()} onClick={() => onSort(field)}>
          {short} <span aria-hidden="true">{active ? (order.direction === 'asc' ? '↑' : '↓') : '↕'}</span>
        </button>
      </th>
    })}</tr></thead>
    <tbody>{rows.map(row => {
      const open = row.balance_cents > 0
      const oldestBucket = ages.filter(age => row.buckets[age] > 0).at(-1)
      const posted = row.oldest_posted_on
      const balance = row.has_activity ? money(Math.abs(row.balance_cents)) + (row.balance_cents < 0 ? ' credit' : ' balance') : 'No posted activity'
      return <tr key={row.patient_id}>
        <th scope="row"><button type="button" aria-label={'Open billing for ' + row.patient_name} aria-describedby={'account-dob-' + row.patient_id}
          onClick={() => onOpen(row.patient_id)}>{row.filing_name}</button>
          <small><PatientDob value={row.date_of_birth} id={'account-dob-' + row.patient_id} /> · Chart #{row.patient_id}{row.archived && ' · Archived'}</small></th>
        <td className="oldest-charge">{posted ? <time dateTime={posted}>{accountDate.format(new Date(posted))}</time> : 'No open charge'}</td>
        {ages.map(age => <td key={age} className="aging-bucket" data-outstanding={row.buckets[age] > 0}>
          {money(row.buckets[age])}</td>)}
        <td className="account-total"><strong>{balance}</strong>
          {open && oldestBucket && <details className="mobile-aging"><summary>Oldest · {oldestBucket} days</summary>
            {posted && <small>Oldest open charge · <time dateTime={posted}>{accountDate.format(new Date(posted))}</time></small>}
            <dl>{ages.map(age => <div key={age}><dt>{age} days</dt><dd>{money(row.buckets[age])}</dd></div>)}</dl>
          </details>}</td>
      </tr>
    })}</tbody>
  </table>
}

function Accounts({ revision, location, onNavigate, onOpen }: {
  revision: number; location: AccountsLocation; onNavigate: (next: AccountsLocation) => void; onOpen: (id: number) => void
}) {
  const { filter = defaultFilters(), order = alphabetical, page = 1 } = location
  const [draft, setDraft] = useState(filter)
  const query = new URLSearchParams({ ...filter, ...order, page: String(page) })
  const {data, error} = useBillingRead<Worklist>('/admin/billing/accounts?' + query, revision)

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onNavigate({ view: 'accounts', page: 1, filter: { ...draft, search: draft.search.trim() }, order })
  }
  function sortBy(field: SortField) {
    const direction = order.sort === field ? (order.direction === 'asc' ? 'desc' : 'asc')
      : (field === 'name' || field === 'oldest' ? 'asc' : 'desc')
    onNavigate({ ...location, order: { sort: field, direction }, page: 1 })
  }
  function reset() {
    setDraft(defaultFilters())
    onNavigate({ view: 'accounts' })
  }
  const balances: Record<string, string> = { owed: 'Amount owed', credit: 'Account credit', settled: 'Zero balance', unposted: 'No posted activity' }
  const applied = [balances[filter.show], filter.age !== 'all' && filter.age + ' days',
    filter.charts !== 'all' && (filter.charts === 'active' ? 'Active charts' : 'Archived charts'),
    filter.as_of !== localDate() && 'As of ' + formatPortalDate(filter.as_of)].filter(Boolean)
  return <section className="billing-panel" aria-label="Patient accounts worklist"><h2>Patient accounts</h2>
    <form data-view-filter className="account-filters" onSubmit={apply}>
      <label className="account-search" htmlFor="billing-account-search"><span>Patient name or chart number</span><input id="billing-account-search" name="search" type="search" value={draft.search}
        maxLength={120} onChange={e => setDraft({ ...draft, search: e.target.value })}/></label>
      <details className="secondary-account-filters"><summary>More filters ({applied.length}<span className="account-active-label"> active</span>)<span className="applied-account-filters">{applied.length ? applied.join(' · ') : 'All accounts'}</span></summary>
        <div className="account-filter-fields">
      <label>Balance filter<select name="show" value={draft.show} onChange={e => setDraft({ ...draft, show: e.target.value })}>
        <option value="owed">Amount owed</option><option value="all">All accounts</option>
        <option value="credit">Account credit</option><option value="settled">Zero balance</option>
        <option value="unposted">No posted activity</option></select></label>
      <label>Aging bucket<select name="age" value={draft.age} onChange={e => setDraft({ ...draft, age: e.target.value })}>
        <option value="all">Any age</option>{ages.map(age => <option key={age} value={age}>{age} days</option>)}</select></label>
      <label>Chart status<select name="charts" value={draft.charts} onChange={e => setDraft({ ...draft, charts: e.target.value })}>
        <option value="all">All charts</option><option value="active">Active</option><option value="archived">Archived</option></select></label>
      <label>Aging date<input type="date" name="as_of" required value={draft.as_of} max={localDate()}
        onChange={e => setDraft({ ...draft, as_of: e.target.value })}/></label>
        </div>
      </details>
      <div className="account-filter-actions"><button type="submit">Find accounts</button>
        <button type="button" onClick={reset}>Reset view</button></div>
    </form>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <p role="status">Loading accounts…</p>}
    {data && <><p role="status">{data.count} matching {data.count === 1 ? 'account' : 'accounts'} · As of {formatPortalDate(data.as_of, true)}
      <span className="account-order-status"> · {sortFields.find(item => item.field === data.sort)?.label}, {orderLabel(data)}</span></p>
      <div className="account-mobile-sort">
        <label><span className="account-sort-label">Sort<span> accounts by</span></span><select aria-label="Sort accounts by" value={order.sort} onChange={e => sortBy(e.target.value as SortField)}>
          {sortFields.map(({ field, label }) => <option key={field} value={field}>{label}</option>)}</select></label>
        <button type="button" aria-label={'Reverse sort order, currently ' + orderLabel(order)}
          onClick={() => sortBy(order.sort)}>{orderLabel(order)} <span aria-hidden="true">⇅</span></button>
      </div>
      <AgingTable rows={data.items} order={data} onSort={sortBy} onOpen={onOpen} />
      {data.pages > 1 && <nav aria-label="Billing accounts pages" className="bill-actions">
        <button disabled={data.page === 1} onClick={() => onNavigate({ ...location, page: data.page - 1 })}>Previous</button>
        <span>Page {data.page} of {data.pages}</span>
        <button disabled={data.page === data.pages} onClick={() => onNavigate({ ...location, page: data.page + 1 })}>Next</button></nav>}
      <details><summary>How aging is calculated</summary><p>Open charges age from their posting dates. Allocated payments apply to the selected charge. Other credits apply to the same service date first, then to the oldest open charges.</p></details>
    </>}
  </section>
}

function Reconciliation({ revision }: { revision: number }) {
  const today = localDate()
  const [period, setPeriod] = useState({start: today.slice(0, 8) + '01', end: today})
  const {data, error} = useBillingRead<Report>('/admin/billing/reconciliation?' + new URLSearchParams(period), revision)
  return <section className="billing-panel" aria-label="Billing reconciliation"><h2>Posting reconciliation</h2>
    <form data-view-filter className="bill-desk-filters" onSubmit={event => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      setPeriod({start: String(form.get('start')), end: String(form.get('end'))})
    }}>
      <label>Period start<input name="start" type="date" required max={today} defaultValue={period.start} /></label>
      <label>Period end<input name="end" type="date" required max={today} defaultValue={period.end} /></label>
      <button>Run report</button>
    </form>
    {error && <p role="alert">{error}</p>}{!data && !error && <p role="status">Calculating totals…</p>}
    {data && <><p className="report-period">Posting period · {formatPortalDate(data.start, true)} to {formatPortalDate(data.end, true)}</p>
      <dl className="reconciliation-lines"><div><dt>Opening net balance</dt><dd>{money(data.opening_cents)}</dd></div>
        {data.lines.map(row => <div key={row.kind}><dt>{row.label} ({row.count})</dt>
          <dd>{money(row.amount_cents)}</dd></div>)}
        <div className="closing-balance"><dt>Closing net balance</dt><dd>{money(data.closing_cents)}</dd></div>
        <div><dt>Outstanding receivables</dt><dd>{money(data.receivable_cents)}</dd></div>
        <div><dt>Patient account credits</dt><dd>{money(data.credit_cents)}</dd></div></dl></>}
  </section>
}

export default function BillingDesk({ onOpen, chartError, location, onNavigate }: {
  onOpen: (id: number, applicationId?: number) => void; chartError: string | null
  location: BillingDeskLocation; onNavigate: (next: BillingDeskLocation) => void
}) {
  const [revision, setRevision] = useState(0)
  const { view } = location
  const today = localDate()
  const {data: totals, error: totalsError} = useBillingRead<Overview>('/admin/billing/overview', revision)
  const assistancePage = location.view === 'accounts' ? location.assistancePage ?? 0 : 0
  const {data, error} = useBillingRead<Page<Application>>('/admin/billing/applications/page?page=' + assistancePage, revision, view === 'accounts')
  return <main className="search-page"><section className="search-panel billing billing-workspace"><header className="billing-desk-masthead">
    <div><p className="workspace-eyebrow">Practice administration</p><h1>Billing</h1></div>
    <select className="billing-mobile-view" aria-label="Billing view" value={view}
      onChange={event => onNavigate({ view: event.target.value as BillingDeskLocation['view'] })}>
      <option value="accounts">Account worklist</option><option value="report">Reconciliation</option>
      <option value="claims">Encounter claims</option><option value="installments">Installments</option>
    </select>
    <button onClick={() => setRevision(n => n + 1)}>Refresh</button></header>
    <div className="bill-actions" role="group" aria-label="Billing views">
      <button aria-pressed={view === 'accounts'} onClick={() => { if (view !== 'accounts') onNavigate({ view: 'accounts' }) }}>Account worklist</button>
      <button aria-pressed={view === 'report'} onClick={() => onNavigate({ view: 'report' })}>Reconciliation</button>
      <button aria-pressed={view === 'claims'} onClick={() => { if (view !== 'claims') onNavigate({ view: 'claims' }) }}>Encounter claims</button>
      <button aria-pressed={view === 'installments'} onClick={() => { if (view !== 'installments') onNavigate({ view: 'installments' }) }}>Installments</button></div>
    <section className="practice-billing-summary" aria-label="Practice billing overview">
      <div className="practice-billing-date"><h2>Practice billing overview</h2><time dateTime={today}>{formatPortalDate(today, true)}</time></div>
      {totals && <dl className="billing-desk-totals">
        <div><dt>Patient receivables</dt><dd>{money(totals.receivable_cents)}</dd></div>
        <div><dt>Account credits</dt><dd>{money(totals.credit_cents)}</dd></div>
      </dl>}
      {totalsError && <p role="alert">{totalsError}</p>}
      {view === 'accounts' && <nav className="bill-priority" aria-label="Billing follow-up">
        <button onClick={() => onNavigate({ view: 'claims', filter: 'denied' })}><b>{totals?.denied ?? '—'}</b>Denials to resolve</button>
        <button onClick={() => onNavigate({ view: 'installments' })}><b>{totals?.past_due ?? '—'}</b>Plans past due</button>
        <button onClick={() => document.getElementById('assistance-review-title')?.focus()}><b>{totals?.assistance ?? '—'}</b>Assistance reviews</button>
      </nav>}
    </section>
    {chartError && <p role="alert">{chartError}</p>}
    {view === 'claims' ? <ClaimWork onOpenAccount={onOpen} revision={revision} location={location} onNavigate={onNavigate} refresh={() => setRevision(n => n + 1)} />
      : view === 'installments' ? <Installments location={location} onNavigate={onNavigate} revision={revision} onOpen={onOpen}/>
      : view === 'report' ? <Reconciliation revision={revision} /> : <><Accounts location={location} onNavigate={onNavigate} revision={revision} onOpen={onOpen} />
      <section className="billing-panel" aria-label="Assistance review"><h2 id="assistance-review-title" tabIndex={-1}>Assistance applications</h2>
        {error && <p role="alert">{error}</p>}{!error && !data && <p role="status">Loading applications…</p>}
        {data?.total === 0 && <p>No applications awaiting review.</p>}
        {data?.items.map(a => <div className="bill-queue-row" key={a.id}><div><button data-chart-link={'application-' + a.id} aria-describedby={'assistance-dob-' + a.id} onClick={() => onOpen(a.patient_id, a.id)}>{a.patient_name}</button>
          <small><PatientDob value={a.date_of_birth} id={'assistance-dob-' + a.id} /></small></div>
          <span>{a.follow_up} · Submitted {formatPortalDate(a.submitted_on)}
            {a.due_on && ' · Reply due ' + formatPortalDate(a.due_on)}</span></div>)}
        {data && <BillingPages label="Assistance pages" page={data.page} total={data.total}
          onPage={assistancePage => onNavigate({ ...location, assistancePage })} />}
      </section></>}
  </section></main>
}
