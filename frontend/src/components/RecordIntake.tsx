import PatientDob from './PatientDob'
import { useRef, useState, type FormEvent } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { useResource } from '../useResource'
import { localDate } from '../date'
import { formatPortalDate } from '../portalAppointments'
import './Communication.css'

function encode(file: File): Promise<string> {
  return new Promise((resolve,reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = () => reject(new Error('The selected file could not be read.'))
    reader.readAsDataURL(file)
  })
}

export function RecordUpload({onSaved}: {onSaved: () => void}) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [dirty,setDirty] = useState(false)
  const reference = useRef('')
  const running = useRef(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (running.current) return
    const form = new FormData(event.currentTarget)
    const file = form.get('file')
    if (!(file instanceof File) || !file.size || file.size > 5 * 1024 * 1024) {
      setError('Choose a nonempty PDF, JPEG or PNG file of 5 MB or less.'); return
    }
    running.current = true; setError(''); setBusy(true)
    try {
      reference.current ||= crypto.randomUUID()
      const data = {title:form.get('title'), organization:form.get('organization'), service_on:form.get('date') || null,
        filename:file.name, content:await encode(file), reference:reference.current}
      const res = await apiFetch(API_BASE_URL + '/portal/records', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
      if (!res.ok) throw new Error(await getApiErrorMessage(res))
      setOpen(false); setDirty(false); reference.current = ''; onSaved()
    } catch (e) { setError(e instanceof Error ? e.message : 'The record could not be submitted.') }
    finally {running.current = false; setBusy(false)}
  }
  return <div className="record-submit"><div className="comm-toolbar"><div><h3>Submit outside medical records</h3>
    <p>Send a fictional record to the practice for review. Track its status in My documents.</p></div>
    {!open && <button className="record-control" onClick={() => {setError('');setOpen(true)}}>Upload a record</button>}</div>
    {open && <form onSubmit={submit} data-unsaved={dirty || undefined} onChange={() => {setDirty(true);reference.current = ''}}>
      <fieldset disabled={busy}><legend>Record details</legend>
        <label>Record title<input name="title" maxLength={160} required/></label>
        <label>Previous provider or facility (optional)<input name="organization" maxLength={160}/></label>
        <label>Record date (optional)<input name="date" type="date" max={localDate()}/></label>
        <label>Fictional file (PDF, JPEG or PNG, up to 5 MB)<input type="file" name="file" required accept=".pdf,.jpg,.jpeg,.png"/></label>
        <div className="comm-actions"><button type="submit">{busy ? 'Submitting…' : 'Submit record'}</button>
        <button type="button" onClick={() => {setOpen(false);setDirty(false);reference.current = ''}}>Cancel</button></div></fieldset>
      {error && <p role="alert">{error}</p>}</form>}</div>
}

export function RecordActions({id, patientId, review, onReviewed}: {id: number; patientId?: number; review: boolean; onReviewed: () => void}) {
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [decision,setDecision] = useState('filed')
  const base = '/patients/' + patientId + '/records/' + id
  async function download() {
    setBusy(true); setError('')
    try {
      const url = patientId ? base + '/file' : '/portal/records/file?record_id=' + id
      const res = await apiFetch(API_BASE_URL + url)
      if (!res.ok) throw new Error(await getApiErrorMessage(res))
      const file = await res.json() as {filename: string; content: string}
      const bytes = Uint8Array.from(atob(file.content), c => c.charCodeAt(0))
      const href = URL.createObjectURL(new Blob([bytes], {type:'application/octet-stream'}))
      const link = document.createElement('a')
      link.href = href; link.download = file.filename; link.click()
      window.setTimeout(() => URL.revokeObjectURL(href),1000)
    } catch (e) {setError(e instanceof Error ? e.message : 'File unavailable.')}
    finally {setBusy(false)}
  }
  async function decide(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const note = new FormData(event.currentTarget).get('note')
    setBusy(true); setError('')
    try {
      const res = await apiFetch(API_BASE_URL + base + '/review', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:decision,note})})
      if (!res.ok) throw new Error(await getApiErrorMessage(res))
      onReviewed()
    } catch (e) {setError(e instanceof Error ? e.message : 'Review could not be saved.')}
    finally {setBusy(false)}
  }
  return <div className="record-controls"><button className="record-control" disabled={busy} onClick={download}>Download original file</button>
    {review && <form className="record-submit" onSubmit={decide}><fieldset disabled={busy}><legend>Staff review</legend>
      <label>Decision<select value={decision} onChange={e => setDecision(e.target.value)}>
        <option value="filed">File in chart</option><option value="returned">Return for clarification</option></select></label>
      <label>Note to patient{decision === 'returned' ? ' (required)' : ' (optional)'}<textarea name="note" required={decision === 'returned'} maxLength={500}/></label>
      <button type="submit">Save review</button></fieldset></form>}{error && <p role="alert">{error}</p>}</div>
}

type Submission = {id: number; patient_id: number; patient: string; date_of_birth: string; title: string; submitted_on: string; organization: string; file_type: string}
export default function RecordQueue({onOpen, chartError}: {onOpen: (patientId: number, submissionId: number) => void; chartError: string | null}) {
  const [revision,setRevision] = useState(0)
  const {data,error} = useResource<Submission[]>('/staff/record-intake', revision, 'Submitted records could not be loaded.')
  const [notice,setNotice] = useState('')
  const [limit,setLimit] = useState(15)
  return <main className="search-page"><section className="search-panel"><h1>Submitted records</h1>
    <div className="comm-workspace"><div className="comm-toolbar"><h3>Awaiting review</h3><button onClick={() => setRevision(n => n + 1)}>Refresh submissions</button></div>
      {(error || chartError) && <p role="alert">{error || chartError}</p>}{notice && <p role="status">{notice}</p>}
      {!data && !error && <p>Loading submissions…</p>}{data && <p>{data.length} {data.length === 1 ? 'record' : 'records'} awaiting review</p>}
      {data?.slice(0,limit).map(r => <details key={r.id} className="intake-row"><summary>
        <span className="intake-row-heading"><strong>{r.patient}</strong> · <PatientDob value={r.date_of_birth} id={'submission-dob-' + r.id} /></span>
        <span className="intake-document">{r.title}</span>
        <small>{r.file_type} · Received {formatPortalDate(r.submitted_on, true)} · Awaiting review</small></summary>
        {r.organization && <p>From {r.organization}</p>}<button aria-describedby={'submission-dob-' + r.id} onClick={() => onOpen(r.patient_id, r.id)}>Open chart documents for {r.patient}</button>
        <RecordActions patientId={r.patient_id} id={r.id} review onReviewed={() => {setNotice('Review saved for ' + r.title + '.');setRevision(n => n + 1)}}/></details>)}
      {data && data.length > limit && <button onClick={() => setLimit(n => n + 15)}>Show more submissions</button>}</div></section></main>
}
