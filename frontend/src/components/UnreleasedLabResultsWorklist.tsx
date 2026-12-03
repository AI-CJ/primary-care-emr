import { useWorklistLocation } from '../worklistLocation'
import PatientDob from './PatientDob'
import DiagnosisIndications from './DiagnosisIndications'
import WorklistControls from './WorklistControls'
import { useWorklistView } from '../useWorklistView'
import { useEffect, useMemo, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { DiagnosisIndication, LabResult } from '../types'

type UnreleasedLabResult = {
  indications?: DiagnosisIndication[]
  order_id: number
  patient_id: number
  date_of_birth: string
  patient_name: string
  test_name: string
  priority: 'routine' | 'urgent'
  visit_date: string
  ordered_at: string
  reported_at: string
}

type UnreleasedLabResultsWorklistProps = {
  onBack: () => void
  onOpenPatient: (patientId: number) => void
  patientError: string | null
}

function UnreleasedLabResultsWorklist({
  onBack,
  onOpenPatient,
  patientError,
}: UnreleasedLabResultsWorklistProps) {
  const [results, setResults] = useState<UnreleasedLabResult[] | null>(null)
  const { location: { filter: priority }, update } = useWorklistLocation()
  const filtered = useMemo(() => !results || priority === 'all'
    ? results : results.filter(row => row.priority === priority), [results, priority])
  const { rows, controls } = useWorklistView(filtered, row =>
    [row.patient_name, row.date_of_birth, row.test_name, '#' + row.order_id].join(' '))
  const [error, setError] = useState<string | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)
  const [reviewOrderId, setReviewOrderId] = useState<number | null>(null)
  const [reviewResult, setReviewResult] = useState<LabResult | null>(null)
  const [reviewError, setReviewError] = useState<string | null>(null)
  const [reviewRefreshCount, setReviewRefreshCount] = useState(0)
  const [isReviewLoading, setIsReviewLoading] = useState(false)
  const [releaseConfirmed, setReleaseConfirmed] = useState(false)
  const [isReleasing, setIsReleasing] = useState(false)
  const [releaseError, setReleaseError] = useState<string | null>(null)
  const [releaseMessage, setReleaseMessage] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    queueMicrotask(() => {
      if (controller.signal.aborted) return
      setResults(null)
      setError(null)
    })

    async function loadResults() {
      try {
        const response = await apiFetch(
          API_BASE_URL + '/worklists/unreleased-lab-results',
          { signal: controller.signal },
        )
        if (!response.ok) throw new Error(await getApiErrorMessage(response))

        const records: UnreleasedLabResult[] = await response.json()
        if (!controller.signal.aborted) setResults(records)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(
            requestError instanceof TypeError
              ? 'The server could not be reached. Try again.'
              : requestError instanceof Error
                ? requestError.message
                : 'Results awaiting release could not be loaded.',
          )
        }
      }
    }

    void loadResults()
    return () => controller.abort()
  }, [refreshCount])

  useEffect(() => {
    if (reviewOrderId === null) return

    const controller = new AbortController()
    queueMicrotask(() => {
      if (controller.signal.aborted) return
      setReviewResult(null)
      setReviewError(null)
      setReleaseError(null)
      setReleaseConfirmed(false)
      setIsReviewLoading(true)
    })

    async function loadResult() {
      try {
        const response = await apiFetch(
          API_BASE_URL + '/lab-orders/' + reviewOrderId + '/result',
          { signal: controller.signal },
        )
        if (!response.ok) throw new Error(await getApiErrorMessage(response))

        const record: LabResult = await response.json()
        if (!controller.signal.aborted) setReviewResult(record)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setReviewError(
            requestError instanceof TypeError
              ? 'The server could not be reached. Try again.'
              : requestError instanceof Error
                ? requestError.message
                : 'The lab result could not be loaded.',
          )
        }
      } finally {
        if (!controller.signal.aborted) setIsReviewLoading(false)
      }
    }

    void loadResult()
    return () => controller.abort()
  }, [reviewOrderId, reviewRefreshCount])

  function refreshResults() {
    setReviewOrderId(null)
    setReviewResult(null)
    setReleaseMessage(null)
    setRefreshCount((count) => count + 1)
  }

  async function handleRelease(order: UnreleasedLabResult) {
    if (
      isReleasing || !releaseConfirmed || !reviewResult ||
      reviewResult.lab_order_id !== order.order_id ||
      reviewResult.released_at !== null
    ) return

    if (!window.confirm(
      'Release ' + order.test_name + ' to ' + order.patient_name + ' (DOB ' + order.date_of_birth + ')? This cannot be undone.',
    )) return

    setIsReleasing(true)
    setReleaseError(null)

    try {
      const response = await apiFetch(
        API_BASE_URL + '/lab-orders/' + order.order_id + '/result/release',
        { method: 'POST' },
      )
      if (!response.ok) {
        setReleaseError(await getApiErrorMessage(response))
        return
      }

      const released: LabResult = await response.json()
      if (released.lab_order_id !== order.order_id || !released.released_at) {
        setReleaseError('The server did not confirm the release. Refresh the worklist.')
        return
      }

      setResults((current) => current?.filter((item) => item.order_id !== order.order_id) ?? null)
      setReviewOrderId(null)
      setReviewResult(null)
      setReleaseMessage(order.test_name + ' released to the patient portal for ' + order.patient_name + '. DOB ' + order.date_of_birth)
    } catch (requestError) {
      setReleaseError(requestError instanceof Error
        ? requestError.message
        : 'The lab result could not be released.')
    } finally {
      setIsReleasing(false)
    }
  }

  return (
    <main className="search-page">
      <section className="search-panel schedule-panel" aria-labelledby="unreleased-labs-heading">
        <button className="back-button" type="button" onClick={onBack}>
          Patient directory
        </button>
        <div className="search-panel-header">
          <div>
            <h1 id="unreleased-labs-heading">Lab results to review</h1>
            <p className="pending-lab-intro">
              Review returned results from signed visits and release them to the patient portal. Results from urgent orders appear first.
            </p>
          </div>
          <button
            className="secondary-action-button"
            type="button"
            onClick={refreshResults}
            disabled={isReleasing || (results === null && error === null)}
          >
            Refresh
          </button>
        </div>

        {patientError && <p className="form-error" role="alert">{patientError}</p>}
        {!results && !error && (
          <p className="empty-message" role="status">Loading results awaiting release...</p>
        )}
        {error && (
          <div>
            <p className="form-error" role="alert">{error}</p>
            <button
              className="secondary-action-button"
              type="button"
              onClick={refreshResults}
            >
              Try Again
            </button>
          </div>
        )}
        {releaseMessage && <p role="status">{releaseMessage}</p>}
        {results && (
          <>
            <label>Order urgency
              <select value={priority} onChange={event => {
                const filter = event.target.value
                update(current => ({ ...current, filter, page: 0 }))
              }}>
                <option value="all">All orders</option>
                <option value="urgent">Urgent</option>
                <option value="routine">Routine</option>
              </select>
            </label>
            <WorklistControls {...controls} label="Lab review" searchLabel="Search lab results"
              placeholder="Patient, date of birth, test or request number"
              summary={`${results.length} ${results.length === 1 ? 'result' : 'results'} awaiting release`} />
            {rows.length === 0 ? (
              <p className="empty-message">{results.length === 0 ? 'No lab results are awaiting release.' : 'No results match these filters.'}</p>
            ) : (
              <ol className="pending-lab-list lab-review-list" start={controls.start + 1}>
                {rows.map((result) => (
                  <li className="pending-lab-row" key={result.order_id}>
                    <div className="pending-lab-patient">
                      <button
                        className="schedule-patient-link"
                        type="button"
                        aria-describedby={`result-dob-${result.order_id} result-test-${result.order_id}`}
                        onClick={() => onOpenPatient(result.patient_id)}
                      >
                        {result.patient_name}
                      </button>
                      <PatientDob value={result.date_of_birth} id={'result-dob-' + result.order_id} />
                    </div>
                    <div>
                      <div className="pending-lab-title">
                        <strong id={'result-test-' + result.order_id}>{result.test_name}</strong>
                        <span className={result.priority === 'urgent'
                          ? 'pending-lab-priority pending-lab-priority-urgent'
                          : 'pending-lab-priority'}>
                          {result.priority === 'urgent' ? 'Urgent' : 'Routine'}
                        </span>
                      </div>
                      <p className="pending-lab-meta">
                        Visit <time dateTime={result.visit_date}>{result.visit_date}</time>
                        {' · '}
                        Reported <time dateTime={result.reported_at}>
                          {new Date(result.reported_at).toLocaleString()}
                        </time>
                        {' · '}
                        Request #{result.order_id}
                      </p>
                      <button
                        type="button"
                        className="secondary-action-button"
                        aria-expanded={reviewOrderId === result.order_id}
                        aria-controls={'lab-review-' + result.order_id}
                        disabled={isReleasing}
                        onClick={() => {
                          setReleaseError(null)
                          setReviewOrderId((current) =>
                            current === result.order_id ? null : result.order_id)
                        }}
                      >
                        {reviewOrderId === result.order_id ? 'Hide result' : 'Review result'}: {result.test_name} for {result.patient_name}
                      </button>
                      {reviewOrderId === result.order_id && (
                        <div id={'lab-review-' + result.order_id} className="patient-lab-result">
                          {isReviewLoading && <p role="status">Loading lab result...</p>}
                          {reviewError && (
                            <div>
                              <p className="form-error" role="alert">{reviewError}</p>
                              <button
                                type="button"
                                className="secondary-action-button"
                                onClick={() => setReviewRefreshCount((count) => count + 1)}
                              >
                                Try Again
                              </button>
                            </div>
                          )}
                          {!isReviewLoading && !reviewError &&
                            reviewResult?.lab_order_id === result.order_id && (
                            <>
                              <p className="encounter-meta">
                                Collected <time dateTime={reviewResult.collected_on}>
                                  {reviewResult.collected_on}
                                </time>
                                {' · '}
                                Reported <time dateTime={reviewResult.reported_at}>
                                  {new Date(reviewResult.reported_at).toLocaleString()}
                                </time>
                              </p>
                              <p className="pending-lab-reason">{reviewResult.result_text}</p>
                              {reviewResult.released_at ? (
                                <p role="status">
                                  This result has already been released. Refresh the worklist.
                                </p>
                              ) : (
                                <>
                                  <label className="encounter-release-confirmation">
                                    <input
                                      type="checkbox"
                                      checked={releaseConfirmed}
                                      disabled={isReleasing}
                                      onChange={(event) => setReleaseConfirmed(event.target.checked)}
                                    />
                                    <span>
                                      I reviewed this result and confirmed it is appropriate
                                      to share in the patient portal.
                                    </span>
                                  </label>
                                  <button
                                    type="button"
                                    className="secondary-action-button"
                                    disabled={!releaseConfirmed || isReleasing}
                                    onClick={() => void handleRelease(result)}
                                  >
                                    {isReleasing ? 'Releasing...' : `Release ${result.test_name} to ${result.patient_name}'s portal`}
                                  </button>
                                </>
                              )}
                              {releaseError && <p className="form-error" role="alert">{releaseError}</p>}
                            </>
                          )}
                        </div>
                      )}
                    <DiagnosisIndications records={result.indications} compact />
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </>
        )}
      </section>
    </main>
  )
}

export default UnreleasedLabResultsWorklist
