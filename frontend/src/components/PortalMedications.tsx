import MedicationRenewal, { type Renewal } from './MedicationRenewal'
import { useResource } from '../useResource'
import { useEffect, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import type { PortalMedicationSummary } from '../types'
import { formatPortalDate } from '../portalAppointments'
import { groupPortalMedications } from '../portalMedicationGroups'

type PortalMedicationsProps = {
  // Staff preview passes chart-scoped summaries; patient sign-in never supplies a patient ID.
  medications?: PortalMedicationSummary[]
  patientId?: number
  onThread?: (id: number) => void
  onQuestion?: (subject: string) => void
}

function PrescriptionDate({ date }: { date?: string | null }) {
  return <span>Prescribed {date ? <time dateTime={date}>{formatPortalDate(date)}</time> : 'date not recorded'}</span>
}

export default function PortalMedications({ medications, patientId, onThread, onQuestion }: PortalMedicationsProps) {
  const [loaded, setLoaded] = useState<PortalMedicationSummary[] | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)

  const renewalPath = patientId === undefined ? '/portal/medication-renewals' : `/patients/${patientId}/portal-preview/medication-renewals`
  const renewals = useResource<Renewal[]>(renewalPath, refreshCount, 'Renewal requests could not be loaded.')
  function renewal(item: PortalMedicationSummary) {
    if (!renewals.data) return null
    return <MedicationRenewal medicationId={item.id} active={item.status === 'active'}
      records={renewals.data.filter(record => record.medication_id === item.id)} onOpen={onThread} />
  }

  useEffect(() => {
    if (medications !== undefined) return

    const controller = new AbortController()

    async function loadMedications() {
      setIsLoading(true)
      setError(null)
      setLoaded(null)

      try {
        const response = await apiFetch(API_BASE_URL + '/portal/medications', {
          signal: controller.signal,
        })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))

        const records: PortalMedicationSummary[] = await response.json()
        if (!controller.signal.aborted) setLoaded(records)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(requestError instanceof TypeError
            ? 'Medications could not be loaded. Check your connection and try again.'
            : requestError instanceof Error
              ? requestError.message
              : 'Medications could not be loaded.')
        }
      } finally {
        if (!controller.signal.aborted) setIsLoading(false)
      }
    }

    void loadMedications()
    return () => controller.abort()
  }, [medications, refreshCount])

  const showRecords = medications !== undefined || (!isLoading && !error && loaded !== null)
  const { active, past } = groupPortalMedications(medications ?? loaded ?? [])

  return (
    <section className="portal-card" aria-labelledby="portal-medications">
      <h2 id="portal-medications">My medications</h2>
      <p className="portal-help">
        Medications recorded in your chart. Check with the clinic before changing
        how you take any medication.
      </p>

      {medications === undefined && isLoading && <p role="status">Loading medications...</p>}
      {medications === undefined && error && (
        <div>
          <p role="alert">{error}</p>
          <button
            type="button"
            className="secondary-action-button"
            onClick={() => setRefreshCount((count) => count + 1)}
          >
            Try Again
          </button>
        </div>
      )}

      {renewals.error && <p role="alert">Renewal status could not be loaded. <button type="button"
        onClick={() => setRefreshCount(count => count + 1)}>Try again</button></p>}
      {showRecords && (
        <>
          <h3 className="portal-subheading">Current medications ({active.length})</h3>
          {active.length === 0 ? (
            <p>No medications are currently marked as active in your chart.</p>
          ) : (
            <ul className="portal-records">
              {active.map((medication) => (
                <li key={medication.id}>
                  <strong>{medication.name}{medication.strength ? ' · ' + medication.strength : ''}</strong>
                  {medication.dose && <span>Dose: {medication.dose}</span>}
                  {medication.frequency && <span>How often: {medication.frequency}</span>}
                  <PrescriptionDate date={medication.prescribed_on} />
                  {medication.instructions && <span>Instructions: {medication.instructions}</span>}
                  {renewal(medication)}
                </li>
              ))}
            </ul>
          )}
          {past.length > 0 && (
            <details>
              <summary>Past medications ({past.length})</summary>
              <ul className="portal-records">
                {past.map((medication) => (
                  <li key={medication.id}>
                    <strong>{medication.name}{medication.strength ? ' · ' + medication.strength : ''}</strong>
                    {medication.dose && <span>Dose: {medication.dose}</span>}
                    <PrescriptionDate date={medication.prescribed_on} />
                    <span>Status: {medication.status === 'completed' ? 'Completed' : 'Discontinued'}</span>
                    {renewal(medication)}
                    {onQuestion && <button type="button" className="secondary-action-button"
                      onClick={() => onQuestion(('Question about ' + medication.name).slice(0, 120))}>Ask about this medication</button>}
                    {medication.start_date && (
                      <span>Recorded start: <time dateTime={medication.start_date}>
                        {formatPortalDate(medication.start_date)}
                      </time></span>
                    )}
                    {medication.end_date && (
                      <span>Recorded end: <time dateTime={medication.end_date}>
                        {formatPortalDate(medication.end_date)}
                      </time></span>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </section>
  )
}
