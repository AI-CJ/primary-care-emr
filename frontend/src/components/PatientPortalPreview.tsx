import PatientDob from './PatientDob'
import { useEffect, useRef, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { Patient, PortalAllergySummary, PortalMedicationSummary, PortalProblemSummary } from '../types'
import './PatientPortalPreview.css'
import Documents from './Documents'
import SectionNavigation from './SectionNavigation'
import { type PortalSection, portalSections } from '../portalNavigation'
import PortalAppointments from './PortalAppointments'
import PortalHome from './PortalHome'
import PortalVisits from './PortalVisits'
import PortalVitals from './PortalVitals'
import PortalLabResults from './PortalLabResults'
import PortalReferrals from './PortalReferrals'
import { ImagingHistory } from './ChartHistory'
import Immunizations from './Immunizations'
import PortalCarePlan, { type PlanSource } from './PortalCarePlan'
import PortalProblemList from './PortalProblemList'
import PortalMedications from './PortalMedications'
import PortalAllergies from './PortalAllergies'

type PatientPortalPreviewProps = {
  patient: Patient
  onBack: () => void
}

type PortalOverview = {
  problems: PortalProblemSummary[]
  medications: PortalMedicationSummary[]
  allergies: PortalAllergySummary[]
}

function PatientPortalPreview({ patient, onBack }: PatientPortalPreviewProps) {
  const [section, setSection] = useState<PortalSection>('health')
  const [hasOpenedHome, setHasOpenedHome] = useState(false)
  const [visitsOffset, setVisitsOffset] = useState(0)
  const [referralsOffset, setReferralsOffset] = useState(0)
  const [reportId, setReportId] = useState<number>()
  const [source, setSource] = useState<PlanSource>()
  const sectionHeading = useRef<HTMLHeadingElement>(null)
  const moveFocus = useRef(false)

  function navigate(next: PortalSection) {
    if (next === section) return
    if (next === 'home') setHasOpenedHome(true)
    setReportId(undefined)
    setSource(undefined)
    moveFocus.current = true
    setSection(next)
  }

  useEffect(() => {
    if (moveFocus.current) {
      moveFocus.current = false
      sectionHeading.current?.focus()
    }
  }, [section])
  const [overview, setOverview] = useState<PortalOverview | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadCount, setReloadCount] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    async function loadRecords<T>(resource: string): Promise<T> {
      const response = await apiFetch(
        API_BASE_URL + '/patients/' + patient.id + '/' + resource,
        { signal: controller.signal },
      )
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      return response.json() as Promise<T>
    }

    async function loadOverview() {
      setIsLoading(true)
      setError(null)
      setOverview(null)

      try {
        const [problems, medications, allergies] = await Promise.all([
          loadRecords<PortalProblemSummary[]>('portal-preview/problems'),
          loadRecords<PortalMedicationSummary[]>('portal-preview/medications'),
          loadRecords<PortalAllergySummary[]>('portal-preview/allergies'),
        ])
        if (!controller.signal.aborted) {
          setOverview({ problems, medications, allergies })
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(requestError instanceof Error
            ? requestError.message
            : 'Your health summary could not be loaded.')
        }
      } finally {
        if (!controller.signal.aborted) setIsLoading(false)
      }
    }

    void loadOverview()
    return () => controller.abort()
  }, [patient.id, reloadCount])

  const displayName = (patient.preferred_name || patient.first_name) + ' ' + patient.last_name

  return (
    <main className="portal-preview patient-workspace">
      <div className={section === 'home' ? 'portal-shell' : 'portal-shell preview-reading-room'}>
        <button type="button" className="back-button" onClick={onBack}>
          ← Back to staff chart
        </button>
        <header className="portal-header">
          <p className="portal-eyebrow">Patient portal preview</p>
          <h1>Welcome, {displayName}</h1>
          <p><PatientDob value={patient.date_of_birth} /> · Chart #{patient.id}</p>
        </header>
        <p className="portal-help">Staff preview of the patient view. You remain signed in as staff.</p>

        {section !== 'home' && <SectionNavigation label="Patient portal preview sections" compactLabel="Preview section"
          options={portalSections.filter((option) => !['preferences', 'billing', 'messages'].includes(option.id))}
          current={section} onChange={navigate} />}
        <h2 className="portal-section-heading" tabIndex={-1} ref={sectionHeading}>
          {portalSections.find(option => option.id === section)?.label}
        </h2>

        {isLoading && <p role="status">Loading health summary...</p>}
        {error && (
          <div className="portal-message">
            <p role="alert">{error}</p>
            <button
              type="button"
              className="secondary-action-button"
              onClick={() => setReloadCount((count) => count + 1)}
            >
              Try Again
            </button>
          </div>
        )}

        {section === 'documents' && <Documents patientId={patient.id} />}
        {hasOpenedHome && (
          <div hidden={section !== 'home'}>
            <PortalHome
              key={patient.id}
              patientId={patient.id}
              onNavigate={navigate}
              onReport={id => {
                navigate('results')
                setReportId(id)
              }}
            />
          </div>
        )}
        {section !== 'home' && !isLoading && overview && (
          <div className="portal-grid" key={section}>
            {section === 'health' && <>
              <PortalProblemList problems={overview.problems} />
              <PortalMedications key={patient.id} patientId={patient.id} medications={overview.medications} />
              <PortalAllergies allergies={overview.allergies} />
              <PortalVitals key={patient.id} patientId={patient.id} />
            </>}
            {section === 'visits' && <>
              <PortalAppointments key={patient.id} patientId={patient.id} />
              <PortalVisits focusId={source?.kind === 'visit' ? source.id : undefined} patientId={patient.id} offset={visitsOffset} onPage={setVisitsOffset} />
            </>}
            {section === 'results' && <>
              <PortalLabResults reportId={reportId} onList={() => setReportId(undefined)} key={patient.id} patientId={patient.id} />
              <PortalReferrals focusId={source?.kind === 'referral' ? source.id : undefined} patientId={patient.id} offset={referralsOffset} onPage={setReferralsOffset} />
              <ImagingHistory key={patient.id} patientId={patient.id} />
            </>}
            {section === 'immunizations' && <Immunizations key={patient.id} patientId={patient.id} />}
            {section === 'care' && <PortalCarePlan key={patient.id} patientId={patient.id} onSource={next => {
              const visits = next.kind === 'visit'
              navigate(visits ? 'visits' : 'results')
              setSource(next)
              if (visits) setVisitsOffset(Math.floor(next.index / 5) * 5)
              else setReferralsOffset(Math.floor(next.index / 3) * 3)
            }} />}
          </div>
        )}
      </div>
    </main>
  )
}

export default PatientPortalPreview
