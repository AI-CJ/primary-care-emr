import DiagnosisIndications, { DiagnosisIndicationPicker } from './DiagnosisIndications'
import { useEffect, useState, type FormEvent } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { Encounter, LabOrder, LabOrderInput, LabOrderPriority } from '../types'
import { localDate } from '../date'
import EncounterLabResult from './EncounterLabResult'

type EncounterLabOrdersProps = {
  encounter: Encounter
}

function EncounterLabOrders({ encounter }: EncounterLabOrdersProps) {
  const [orders, setOrders] = useState<LabOrder[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [successMessage, setSuccessMessage] = useState<string | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const [cancelOrderId, setCancelOrderId] = useState<number | null>(null)
  const [cancellationReason, setCancellationReason] = useState('')
  const [isCancelling, setIsCancelling] = useState(false)
  const [testName, setTestName] = useState('')
  const [dueOn, setDueOn] = useState('')
  const [priority, setPriority] = useState<LabOrderPriority>('routine')
  const [clinicalReason, setClinicalReason] = useState('')
  const [problemIds, setProblemIds] = useState<number[]>([])
  const [editingIndicationOrder, setEditingIndicationOrder] = useState<number | null>(null)
  const [editProblemIds, setEditProblemIds] = useState<number[]>([])
  const [savingIndications, setSavingIndications] = useState(false)
  const isFinalized = encounter.finalized_at !== null

  useEffect(() => {
    const controller = new AbortController()

    async function loadOrders() {
      setIsLoading(true)
      setLoadError(null)
      setOrders([])
      try {
        const response = await apiFetch(
          API_BASE_URL + '/encounters/' + encounter.id + '/lab-orders',
          { signal: controller.signal }
        )
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const records: LabOrder[] = await response.json()
        if (!controller.signal.aborted) setOrders(records)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          console.error(requestError)
          setLoadError(
            requestError instanceof Error
              ? requestError.message
              : 'Lab requests could not be loaded.'
          )
        }
      } finally {
        if (!controller.signal.aborted) setIsLoading(false)
      }
    }

    void loadOrders()
    return () => controller.abort()
  }, [encounter.id])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = testName.trim()
    if (!name || isSaving || isFinalized) return

    const orderData: LabOrderInput = {
      test_name: name,
      due_on: dueOn,
      priority,
      clinical_reason: clinicalReason.trim() || null,
      problem_ids: problemIds,
    }

    setIsSaving(true)
    setActionError(null)
    setSuccessMessage(null)
    try {
      const response = await apiFetch(
        API_BASE_URL + '/encounters/' + encounter.id + '/lab-orders',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(orderData),
        }
      )
      if (!response.ok) {
        setActionError(await getApiErrorMessage(response))
        return
      }
      const saved: LabOrder = await response.json()
      setOrders((current) => [...current, saved])
      setTestName('')
      setDueOn('')
      setPriority('routine')
      setClinicalReason('')
      setProblemIds([])
      setSuccessMessage('Lab request recorded for this visit.')
    } catch (requestError) {
      console.error(requestError)
      setActionError('The lab request could not be saved.')
    } finally {
      setIsSaving(false)
    }
  }

  async function saveIndications(event: FormEvent<HTMLFormElement>, order: LabOrder) {
    event.preventDefault()
    if (isFinalized || savingIndications) return
    setSavingIndications(true)
    setActionError(null)
    try {
      const response = await apiFetch(API_BASE_URL + '/lab-orders/' + order.id + '/indications', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ problem_ids: editProblemIds }),
      })
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      const saved: LabOrder = await response.json()
      setOrders(current => current.map(item => item.id === saved.id ? saved : item))
      setEditingIndicationOrder(null)
      setSuccessMessage('Lab indications updated.')
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Unable to update indications.')
    } finally { setSavingIndications(false) }
  }

  async function handleCancel(event: FormEvent<HTMLFormElement>, order: LabOrder) {
    event.preventDefault()
    const reason = cancellationReason.trim()
    if (!reason || isCancelling || order.status !== 'ordered') return
    if (!window.confirm('Cancel this lab request? This cannot be undone.')) return

    setIsCancelling(true)
    setActionError(null)
    setSuccessMessage(null)
    try {
      const response = await apiFetch(
        API_BASE_URL + '/lab-orders/' + order.id + '/cancel',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        }
      )
      if (!response.ok) {
        setActionError(await getApiErrorMessage(response))
        return
      }
      const saved: LabOrder = await response.json()
      setOrders((current) => current.map((entry) => entry.id === saved.id ? saved : entry))
      setCancelOrderId(null)
      setCancellationReason('')
      setSuccessMessage('Lab request cancelled. The record remains in the visit.')
    } catch (requestError) {
      console.error(requestError)
      setActionError('The lab request could not be cancelled.')
    } finally {
      setIsCancelling(false)
    }
  }

  return (
    <section className="encounter-lab-orders" aria-label="Visit lab requests">
      <h3>Lab Requests</h3>
      {isLoading && <p role="status">Loading lab requests...</p>}
      {loadError && <p className="form-error" role="alert">{loadError}</p>}
      {!isLoading && !loadError && (
        <>
          {orders.length === 0 && <p>No lab requests recorded for this visit.</p>}
          {orders.length > 0 && (
            <ul className="encounter-lab-list">
              {orders.map((order) => (
                <li className="encounter-lab-row" key={order.id}>
                  <strong>{order.test_name}</strong>
                  <p className="encounter-meta">
                    {order.priority === 'urgent' ? 'Urgent' : 'Routine'}
                    {order.status === 'resulted'
                      ? ' · Result available · '
                      : order.status === 'cancelled' ? ' · Cancelled · ' : ' · Ordered · '}
                    <time dateTime={order.ordered_at}>
                      {order.ordered_at.slice(0, 16).replace('T', ' ')}
                    </time>
                  </p>
                  {order.due_on && <p>Collection due <time dateTime={order.due_on}>{order.due_on}</time></p>}
                  <DiagnosisIndications records={order.indications} />
                  {!isFinalized && order.status === 'ordered' && (editingIndicationOrder === order.id
                    ? <form className="indication-edit-form" onSubmit={event => void saveIndications(event, order)}>
                        <DiagnosisIndicationPicker patientId={encounter.patient_id} selected={editProblemIds}
                          onChange={setEditProblemIds} disabled={savingIndications} />
                        <button type="submit" className="secondary-action-button" disabled={savingIndications}>Save indications</button>
                        <button type="button" className="secondary-action-button" disabled={savingIndications}
                          onClick={() => setEditingIndicationOrder(null)}>Cancel edit</button>
                      </form>
                    : <button type="button" className="secondary-action-button" disabled={savingIndications}
                        onClick={() => { setEditingIndicationOrder(order.id); setEditProblemIds(order.indications?.map(item => item.problem_id) ?? []) }}>
                        Edit indications
                      </button>)}
                  {order.clinical_reason && (
                    <p className="encounter-lab-reason">Reason: {order.clinical_reason}</p>
                  )}
                  {order.status === 'cancelled' && (
                    <p className="encounter-lab-reason">
                      Cancellation reason: {order.cancellation_reason}
                      {order.cancelled_at && (
                        <> · <time dateTime={order.cancelled_at}>
                          {order.cancelled_at.slice(0, 16).replace('T', ' ')}
                        </time></>
                      )}
                    </p>
                  )}
                  <EncounterLabResult
                    order={order}
                    visitDate={encounter.visit_date}
                    canRelease={isFinalized}
                    onRecorded={(orderId) => setOrders((current) => current.map((entry) =>
                      entry.id === orderId ? { ...entry, status: 'resulted' } : entry
                    ))}
                  />
                  {order.status === 'ordered' && (
                    cancelOrderId === order.id ? (
                      <form className="encounter-lab-form" onSubmit={(event) => void handleCancel(event, order)}>
                        <label className="form-field">
                          <span>Reason for cancelling {order.test_name} *</span>
                          <textarea
                            value={cancellationReason}
                            onChange={(event) => setCancellationReason(event.target.value)}
                            maxLength={1000}
                            rows={2}
                            required
                            disabled={isCancelling}
                          />
                        </label>
                        <div className="encounter-form-actions">
                          <button className="secondary-action-button" type="submit" disabled={isCancelling || !cancellationReason.trim()}>
                            {isCancelling ? 'Cancelling...' : 'Confirm Cancellation'}
                          </button>
                          <button className="secondary-action-button" type="button" disabled={isCancelling} onClick={() => {
                            setCancelOrderId(null)
                            setCancellationReason('')
                            setActionError(null)
                          }}>
                            Keep Request
                          </button>
                        </div>
                      </form>
                    ) : (
                      <button
                        className="secondary-action-button"
                        type="button"
                        disabled={isCancelling}
                        onClick={() => {
                          setCancelOrderId(order.id)
                          setCancellationReason('')
                          setActionError(null)
                          setSuccessMessage(null)
                        }}
                      >
                        Cancel Request
                      </button>
                    )
                  )}
                </li>
              ))}
            </ul>
          )}
          {isFinalized ? (
            <p className="encounter-help">
              New lab requests cannot be added after finalization. Pending requests may still receive results or be cancelled.
            </p>
          ) : (
            <form className="encounter-lab-form" onSubmit={(event) => void handleSubmit(event)}>
              <label className="form-field">
                <span>Lab test name *</span>
                <input
                  type="text"
                  value={testName}
                  onChange={(event) => setTestName(event.target.value)}
                  maxLength={200}
                  required
                  disabled={isSaving}
                />
              </label>
              <label className="form-field">
                <span>Collection due date *</span>
                <input type="date" required value={dueOn} min={[encounter.visit_date, localDate()].sort()[1]}
                  disabled={isSaving} onChange={event => setDueOn(event.target.value)} />
              </label>
              <label className="form-field">
                <span>Priority</span>
                <select
                  value={priority}
                  onChange={(event) => setPriority(event.target.value as LabOrderPriority)}
                  disabled={isSaving}
                >
                  <option value="routine">Routine</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>
              <DiagnosisIndicationPicker patientId={encounter.patient_id} selected={problemIds} onChange={setProblemIds} disabled={isSaving} />
              <label className="form-field">
                <span>Clinical reason (optional)</span>
                <textarea
                  value={clinicalReason}
                  onChange={(event) => setClinicalReason(event.target.value)}
                  maxLength={1000}
                  rows={2}
                  disabled={isSaving}
                />
              </label>
              <button className="secondary-action-button" type="submit" disabled={isSaving || !testName.trim()}>
                {isSaving ? 'Recording...' : 'Add Lab Request'}
              </button>
            </form>
          )}
          <p className="encounter-help">
            Orders are recorded in the chart.
          </p>
          {actionError && <p className="form-error" role="alert">{actionError}</p>}
          {successMessage && <p role="status">{successMessage}</p>}
        </>
      )}
    </section>
  )
}

export default EncounterLabOrders
