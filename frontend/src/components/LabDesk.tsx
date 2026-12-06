import PatientDob from './PatientDob'
import { formatPortalDate } from '../portalAppointments'
import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'

type Draw = { order_id: number; test: string; priority: string; due_on: string | null; collected_on: string | null }
type Patient = { patient_id: number; name: string; birth_date: string; visit_id: number | null; checked_in_at: string | null; orders: Draw[] }

function readyForCheckout(patient: Patient) {
  return patient.visit_id !== null && patient.orders.length > 0 && patient.orders.every(order => order.collected_on !== null)
}

type Props = { checkoutOnly: boolean; onOpenChart: (patientId: number) => void; chartError: string | null }

export default function LabDesk({ checkoutOnly, onOpenChart, chartError }: Props) {
  const [patients, setPatients] = useState<Patient[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [readError, setReadError] = useState('')
  const action = useRef(false)
  useEffect(() => {
    const controller = new AbortController()
    async function readQueue() {
      try {
        const response = await apiFetch(API_BASE_URL + '/lab-desk/queue', { signal: controller.signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const records: Patient[] = await response.json()
        if (!controller.signal.aborted) { setPatients(records); setReadError('') }
      } catch (err) {
        if (!controller.signal.aborted) setReadError(err instanceof Error ? err.message : 'Lab queue unavailable.')
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }
    void readQueue()
    return () => controller.abort()
  }, [revision])

  function refresh() {
    setLoading(true)
    setRevision(current => current + 1)
  }

  async function update(path: string, confirmation: string) {
    if (action.current) return
    action.current = true
    setBusy(true); setError(''); setMessage('')
    try {
      const response = await apiFetch(API_BASE_URL + '/lab-desk/' + path, { method: 'POST' })
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      setMessage(confirmation)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Lab visit could not be updated.')
    } finally {
      action.current = false
      setBusy(false)
      refresh()
    }
  }
  const needle = query.trim().toLowerCase()
  const waiting = patients.filter(p => p.visit_id !== null && !readyForCheckout(p))
  const ready = patients.filter(readyForCheckout)
  const matches = (checkoutOnly ? ready : patients).filter(p =>
    (p.name + ' ' + p.birth_date).toLowerCase().includes(needle))

  function patientRow(p: Patient) {
    const identityId = 'draw-identity-' + p.patient_id
    return <article key={p.patient_id} className="draw-patient">
      <header>
        <div id={identityId}><h3>{p.name}</h3><p><PatientDob value={p.birth_date} /> · Chart #{p.patient_id}</p></div>
        {p.visit_id && <span className="draw-status">{readyForCheckout(p) ? 'Ready for checkout' : 'Checked in'}</span>}
      </header>
      <ul aria-label="Specimens">{p.orders.map(o => <li key={o.order_id}>
        <div><strong>{o.test}</strong> · <span className={o.priority === 'urgent' ? 'urgent-draw' : undefined}>{o.priority === 'urgent' ? 'Urgent' : 'Routine'}</span>
          {o.due_on && <> · Due <time dateTime={o.due_on}>{formatPortalDate(o.due_on, true)}</time></>}</div>
        {o.collected_on ? <span>Collected <time dateTime={o.collected_on}>{formatPortalDate(o.collected_on, true)}</time></span>
          : p.visit_id && <button type="button" className="secondary-action-button" aria-describedby={identityId}
            disabled={busy || loading} onClick={() => void update('visits/' + p.visit_id + '/orders/' + o.order_id + '/collect', o.test + ' collected for ' + p.name + '. DOB ' + p.birth_date)}>Record collection</button>}
      </li>)}</ul>
      {p.visit_id && <p className="specimen-summary">{p.orders.some(o => !o.collected_on) ? 'Undrawn requests remain available for a later visit.' : 'All listed specimens collected.'}</p>}
      <footer>
        {p.visit_id
          ? <button type="button" className="secondary-action-button draw-action" aria-describedby={identityId} disabled={busy || loading}
              onClick={() => void update('visits/' + p.visit_id + '/check-out', p.name + ' checked out. DOB ' + p.birth_date)}>Check out</button>
          : <button type="button" className="secondary-action-button draw-action" aria-describedby={identityId} disabled={busy || loading}
              onClick={() => void update('patients/' + p.patient_id + '/check-in', p.name + ' checked in. DOB ' + p.birth_date)}>Check in</button>}
        <button type="button" className="secondary-action-button" aria-describedby={identityId} disabled={busy} onClick={() => onOpenChart(p.patient_id)}>Open chart</button>
      </footer>
    </article>
  }

  return <main className="search-page lab-desk"><section className="search-panel">
    <header className="search-panel-header"><div><p className="workspace-eyebrow">Phlebotomy</p><h1>{checkoutOnly ? 'Lab checkout' : 'Lab desk'}</h1>
      <p>{checkoutOnly ? 'Confirm the patient and collected specimens before checkout.' : 'Find an arriving patient, record a draw, or check out a patient below.'}</p></div>
      <button type="button" className="secondary-action-button" disabled={busy || loading} onClick={refresh}>Refresh</button></header>
    <label className="form-field"><span>{checkoutOnly ? 'Find a patient in checkout' : 'Find a patient for a draw'}</span><input type="search" value={query} onChange={e => setQuery(e.target.value)} /></label>
    {chartError && <p role="alert">{chartError}</p>}
    {message && <p role="status">{message}</p>}{(error || readError) && <p role="alert">{error || readError}</p>}
    {loading && <p role="status">Loading lab desk…</p>}
    {needle ? <section aria-label="Matching patients"><h2>Matching patients</h2>
      {!loading && !readError && !matches.length && <p>No matching patients in this queue.</p>}
      {matches.map(patientRow)}</section> : <>
      <section aria-labelledby="ready-for-checkout"><h2 id="ready-for-checkout">Ready for checkout</h2>
        {!loading && !readError && !ready.length && <p>No patients are ready for checkout.</p>}
        {ready.map(patientRow)}
      </section>
      {!checkoutOnly && <section aria-labelledby="awaiting-collection"><h2 id="awaiting-collection">Awaiting collection</h2>
        {!loading && !readError && !waiting.length && <p>No checked-in patients are waiting for a draw.</p>}
        {waiting.map(patientRow)}
      </section>}
    </>}
  </section></main>
}
