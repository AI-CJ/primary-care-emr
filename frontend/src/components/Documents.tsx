import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import { formatPortalDate } from '../portalAppointments'
import { RecordUpload, RecordActions } from './RecordIntake'
import { localDate } from '../date'

type DocumentRow = { kind: string; id: number; title: string; source: string; status: string; day: string | null; fields: Record<string, string> }
type Props = { uploadOpen?: boolean; onCloseUpload?: () => void; selectedSubmission?: number | null; active?: boolean; patientId?: number; staff?: boolean; isAdmin?: boolean; archived?: boolean }

export default function Documents({ uploadOpen = false, onCloseUpload, selectedSubmission = null, active = true, patientId, staff = false, isAdmin = false, archived = false }: Props) {
  const heading = useId()
  const [rows, setRows] = useState<DocumentRow[]>([])
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [kind, setKind] = useState(selectedSubmission === null ? '' : 'Patient submissions')
  const opened = useRef<number | null>(null)
  const targetDetails = useRef<HTMLDetailsElement>(null)
  const [limit, setLimit] = useState(20)
  const [adding, setAdding] = useState(false)
  const base = '/patients/' + patientId + '/documents'
  const path = staff ? base : patientId ? '/patients/' + patientId + '/portal-preview/documents' : '/portal/documents'
  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    async function read() {
      setLoading(true); setLoadError('')
      try {
        const res = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!res.ok) throw new Error(await getApiErrorMessage(res))
        const data: DocumentRow[] = await res.json()
        if (!controller.signal.aborted) {
          setRows(data)
          if (selectedSubmission !== null && opened.current !== selectedSubmission) {
            const index = data.filter(row => row.kind === 'Patient submissions').findIndex(row => row.id === selectedSubmission)
            if (index === -1) setMessage('The selected submission is no longer available in this chart.')
            else setLimit(current => Math.max(current, index + 1))
          }
        }
      } catch (e) {
        if (!controller.signal.aborted) setLoadError(e instanceof Error ? e.message : 'Documents unavailable.')
      } finally { if (!controller.signal.aborted) setLoading(false) }
    }
    void read()
    return () => controller.abort()
  }, [path, revision, active, selectedSubmission])

  useEffect(() => {
    const details = targetDetails.current
    if (!details || loading || selectedSubmission === null || opened.current === selectedSubmission) return
    opened.current = selectedSubmission
    details.open = true
    details.querySelector('summary')?.focus()
  }, [loading, selectedSubmission])
  async function save(url: string, method: string, payload: object, notice: string) {
    setBusy(true); setError(''); setMessage('')
    try {
      const res = await apiFetch(API_BASE_URL + url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
      if (!res.ok) throw new Error(await getApiErrorMessage(res))
      setMessage(notice); setAdding(false); setRevision(n => n + 1)
    } catch (e) { setError(e instanceof Error ? e.message : 'Document update failed.') }
    finally { setBusy(false) }
  }
  function addStatement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    void save(base + '/financial', 'POST', { title: data.get('title'), issued_on: data.get('issued'), body: data.get('body'),
      share: data.has('share') }, 'Financial document added.')
  }
  const words = search.trim().toLowerCase().split(/\s+/)
  const kinds = [...new Set(rows.map(row => row.kind))].sort()
  const matches = rows.filter(row => {
    const text = [row.title, row.kind, row.source, row.status, row.day, ...Object.values(row.fields)].join(' ').toLowerCase()
    return (!kind || row.kind === kind) && words.every(word => text.includes(word))
  })
  const groups = new Map<string, DocumentRow[]>()
  for (const row of matches.slice(0, limit)) {
    const month = staff ? row.day?.slice(0, 7) || 'undated' : ''
    const group = groups.get(month)
    if (group) group.push(row)
    else groups.set(month, [row])
  }
  const patientView = !patientId && !staff
  return <section className="document-library overview-card" aria-label={patientView ? 'My documents' : undefined} aria-labelledby={patientView ? undefined : heading}>
    {!patientView && <header className="overview-card-header"><h2 id={heading}>{staff ? 'Chart documents' : 'My documents'}</h2>
      {staff && isAdmin && !archived && <button type="button" className="secondary-action-button" onClick={() => setAdding(!adding)}>{adding ? 'Close form' : 'Add financial document'}</button>}</header>}
    {patientView && <div id="patient-record-upload">{uploadOpen && <RecordUpload onClose={() => onCloseUpload?.()} onSaved={() => {
      setSearch('')
      setKind('Patient submissions')
      setLimit(20)
      setMessage('Record submitted for review.')
      setRevision(n => n + 1)
      onCloseUpload?.()
    }}/>}</div>}
    {adding && <form className="document-form" onSubmit={addStatement}>
      <label className="form-field">Document title<input name="title" required maxLength={160} /></label>
      <label className="form-field">Issue date<input name="issued" type="date" required defaultValue={localDate()} max={localDate()} /></label>
      <label className="form-field">Statement details<textarea name="body" required maxLength={4000} /></label>
      <label><input name="share" type="checkbox" /> Share with patient</label>
      <button className="secondary-action-button" disabled={busy}>Save document</button>
    </form>}
    {error && <p role="alert">{error}</p>}{message && <p role="status">{message}</p>}
    <div className="document-filters">
      <label className="form-field">Search documents<input type="search" value={search} onChange={e => { setSearch(e.target.value); setLimit(20) }} /></label>
      <label className="form-field">Document type<select value={kind} onChange={e => { setKind(e.target.value); setLimit(20) }}>
        <option value="">All types</option>{kinds.map(k => <option key={k}>{k}</option>)}</select></label>
    </div>
    {loading ? <p role="status">Loading documents…</p> : loadError ? <><p role="alert">{loadError}</p><button className="secondary-action-button" onClick={() => setRevision(n => n + 1)}>Retry</button></> : <>
      <p role="status">{matches.length} matching {matches.length === 1 ? 'document' : 'documents'}</p>
      {[...groups].map(([month, documents]) => <div key={month}>
        {staff && <h3 className="document-month">{month === 'undated' ? 'Date not recorded' :
          new Intl.DateTimeFormat('en-US', { year: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(month + '-01T12:00:00Z'))}</h3>}
        <ul className="document-list">{documents.map(row => <li key={row.kind + row.id}>
        <details ref={row.kind === 'Patient submissions' && row.id === selectedSubmission ? targetDetails : undefined}><summary><span><strong>{row.title}</strong><small>{row.kind} · {row.source}</small></span>
          <small className="document-status">{row.status}</small>
          <time dateTime={row.day ?? undefined}>{row.day ? formatPortalDate(row.day) : 'Date not recorded'}</time></summary>
          <dl>{Object.entries(row.fields).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          {row.kind === 'Patient submissions' && <RecordActions patientId={patientId} id={row.id}
            review={staff && !archived && row.status === 'Awaiting review'}
            onReviewed={() => {setMessage('Review saved.');setRevision(n => n + 1)}}/>}
          {staff && !archived && (row.kind === 'Outside records' || (isAdmin && row.kind === 'Financial')) &&
            <button type="button" disabled={busy || loading} className="secondary-action-button" onClick={() => void save(
              base + '/' + (row.kind === 'Financial' ? 'financial' : 'outside') + '/' + row.id + '/sharing',
              'PUT', { shared: row.status !== 'Shared' }, 'Patient visibility updated.')}>{row.status === 'Shared' ? 'Stop sharing' : 'Share with patient'}</button>}
        </details>
      </li>)}</ul></div>)}
      {matches.length > limit && <button type="button" className="secondary-action-button" onClick={() => setLimit(n => n + 20)}>Show more documents</button>}
    </>}
  </section>
}
