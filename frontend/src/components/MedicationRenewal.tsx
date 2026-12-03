import { useRef, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { usePostingReference } from '../billingData'

export type Renewal = {
  thread_id: number
  medication_id: number
  medication: string
  status: 'awaiting_review' | 'reviewed'
  response: string | null
}

export default function MedicationRenewal({ medicationId, records, active, onOpen }: {
  medicationId: number
  records: Renewal[]
  active: boolean
  onOpen?: (id: number) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submitting = useRef(false)
  const reference = usePostingReference()
  const pending = records.find(record => record.status === 'awaiting_review')
  async function request() {
    if (!onOpen || submitting.current) return
    submitting.current = true
    setBusy(true)
    setError('')
    try {
      const payload = { medication_id: medicationId }
      const response = await apiFetch(API_BASE_URL + '/portal/medication-renewals', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...payload, reference: reference(payload) }),
      })
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      const result = await response.json()
      onOpen(result.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Your renewal request could not be sent.')
    } finally {
      submitting.current = false
      setBusy(false)
    }
  }
  return <>
    {records.map(record => <div key={record.thread_id}>
      <strong>Renewal · {record.status === 'reviewed' ? 'Reviewed' : 'Awaiting review'}</strong>
      {record.response && <p>{record.response}</p>}
      {onOpen && <button type="button" className="secondary-action-button"
        onClick={() => onOpen(record.thread_id)}>View renewal conversation</button>}
    </div>)}
    {active && !pending && (onOpen ?
      <button type="button" className="secondary-action-button" disabled={busy} onClick={request}>
        {busy ? 'Sending request…' : 'Request renewal'}</button> :
      <small>Patients can request a renewal for this active medication.</small>)}
    {error && <p role="alert">{error}</p>}
  </>
}
