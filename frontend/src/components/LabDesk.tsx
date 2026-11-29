import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { formatPortalDate } from '../portalAppointments'

type Draw = { order_id: number; test: string; priority: string; due_on: string | null; collected_on: string | null }
type Patient = { patient_id: number; name: string; birth_date: string; visit_id: number | null; checked_in_at: string | null; orders: Draw[] }

export default function LabDesk() {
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
  const matches = patients.filter(p => needle ? (p.name + ' ' + p.birth_date).toLowerCase().includes(needle) : p.visit_id !== null)
  return <main className="search-page lab-desk"><section className="search-panel">
    <header className="search-panel-header"><div><p className="workspace-eyebrow">Phlebotomy</p><h1>Lab desk</h1>
      <p>Find arriving patients by name or date of birth. Record each specimen before checking the patient out.</p></div>
      <button type="button" className="secondary-action-button" disabled={busy || loading} onClick={refresh}>Refresh</button></header>
    <label className="form-field"><span>Find a patient for a draw</span><input type="search" value={query} onChange={e => setQuery(e.target.value)} /></label>
    {message && <p role="status">{message}</p>}{(error || readError) && <p role="alert">{error || readError}</p>}
    {loading && <p role="status">Loading lab desk…</p>}
    <h2>{needle ? 'Matching patients' : 'Checked in'}</h2>
    {!loading && !readError && !matches.length && <p>{needle ? 'No matching patients with an outstanding draw or open visit.' : 'No patients are checked in.'}</p>}
    {matches.map(p => <article key={p.patient_id} className="draw-patient">
      <header><div><h3>{p.name}</h3><p>Born {formatPortalDate(p.birth_date)}</p></div>
        {p.visit_id ? <strong>Checked in</strong> : <button className="secondary-action-button" disabled={busy || loading}
          onClick={() => void update('patients/' + p.patient_id + '/check-in', p.name + ' checked in.')}>Check in</button>}</header>
      <ul>{p.orders.map(o => <li key={o.order_id}><span><strong>{o.test}</strong> · {o.priority === 'urgent' ? 'Urgent' : 'Routine'}
        {o.due_on && <> · Due {o.due_on}</>}</span>
        {o.collected_on ? <span>Collected {o.collected_on}</span> : p.visit_id && <button type="button" className="secondary-action-button"
          disabled={busy || loading} onClick={() => void update('visits/' + p.visit_id + '/orders/' + o.order_id + '/collect', o.test + ' collected for ' + p.name + '.')}>Record collection</button>}</li>)}</ul>
      {p.visit_id && <footer><span>{p.orders.some(o => !o.collected_on) ? 'Undrawn requests remain available for a later visit.' : 'All listed specimens collected.'}</span>
        <button className="secondary-action-button" disabled={busy || loading}
          onClick={() => void update('visits/' + p.visit_id + '/check-out', p.name + ' checked out.')}>Check out</button></footer>}
    </article>)}
  </section></main>
}
