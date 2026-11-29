import { useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { LabOrder } from '../types'

export default function LabPriorityButton({ order, onSaved }: { order: LabOrder; onSaved: (order: LabOrder) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function change() {
    setBusy(true); setError('')
    try {
      const res = await apiFetch(API_BASE_URL + '/lab-orders/' + order.id + '/priority', { method: 'PUT',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ priority: order.priority === 'urgent' ? 'routine' : 'urgent' }) })
      if (!res.ok) throw new Error(await getApiErrorMessage(res))
      onSaved(await res.json())
    } catch (e) { setError(e instanceof Error ? e.message : 'Priority update failed.') }
    finally { setBusy(false) }
  }
  return <><button className="secondary-action-button" type="button" disabled={busy} onClick={() => void change()}>
    {order.priority === 'urgent' ? 'Set routine' : 'Flag urgent'}</button>{error && <p role="alert">{error}</p>}</>
}
