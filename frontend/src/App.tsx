import { directoryPageSize, usePatientDirectory } from './usePatientDirectory'
import PatientDob from './components/PatientDob'
import { useStaffHistory } from './useStaffHistory'
import { initialWorklist, WorklistLocationContext } from './worklistLocation'
import { readReturnPosition, restoreReturnPosition, type ReturnPosition } from './staffReturnPosition'
import type { BillingDeskLocation } from './components/BillingDesk'
import { lazy, useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'

import './App.css'

import {
  API_BASE_URL,
  apiFetch,
  setAccessToken,
  getApiErrorMessage,
} from './api'

import { localDate } from './date'

import type { Patient } from './types'
import SignIn, { type SignedInAccount } from './components/SignIn'
import WorkspaceNavigation from './components/WorkspaceNavigation'
import { type StaffDestination, staffDestinationLabels } from './workspaceNavigation'
import SectionNavigation, { type SectionOption } from './components/SectionNavigation'
import './ClinicalWorkspace.css'
import './AmbulatoryWorkspace.css'
import { BrandMark } from './components/BrandArtwork'
import ScreenBoundary from './components/ScreenBoundary'
import ChartSectionLinks from './components/ChartSectionLinks'
import StaffDashboard from './components/StaffDashboard'

const AppointmentChangeRequestsWorklist = lazy(() => import('./components/AppointmentChangeRequestsWorklist'))
const ActiveCareGoalsWorklist = lazy(() => import('./components/ActiveCareGoalsWorklist'))
const AllergyList = lazy(() => import('./components/AllergyList'))
const ChartAllergyContext = lazy(() => import('./components/ChartAllergyContext'))
const AppointmentList = lazy(() => import('./components/AppointmentList'))
const CareGoals = lazy(() => import('./components/CareGoals'))
const ClinicSchedule = lazy(() => import('./components/ClinicSchedule'))
const PastAppointmentsWorklist = lazy(() => import('./components/PastAppointmentsWorklist'))
const EncounterList = lazy(() => import('./components/EncounterList'))
const FollowUpTasks = lazy(() => import('./components/FollowUpTasks'))
const OpenFollowUpTasksWorklist = lazy(() => import('./components/OpenFollowUpTasksWorklist'))
const MedicationList = lazy(() => import('./components/MedicationList'))
const Immunizations = lazy(() => import('./components/Immunizations'))
const PatientTimeline = lazy(() => import('./components/PatientTimeline'))
const ClinicalSnapshot = lazy(() => import('./components/ClinicalSnapshot'))
const PatientLifecycleControls = lazy(() => import('./components/PatientLifecycleControls'))
const PatientPortalPreview = lazy(() => import('./components/PatientPortalPreview'))
const PatientLabHistory = lazy(() => import('./components/PatientLabHistory'))
const LabDesk = lazy(() => import('./components/LabDesk'))
const UnreleasedLabResultsWorklist = lazy(() => import('./components/UnreleasedLabResultsWorklist'))
const PendingReferralWorklist = lazy(() => import('./components/PendingReferralWorklist'))
const PatientReferralHistory = lazy(() => import('./components/PatientReferralHistory'))
const PatientForm = lazy(() => import('./components/PatientForm'))
const ProblemList = lazy(() => import('./components/ProblemList'))
const VitalList = lazy(() => import('./components/VitalList'))
const loadPatientPortal = () => import('./components/PatientPortal')
const PatientPortal = lazy(loadPatientPortal)
const Billing = lazy(() => import('./components/Billing'))
const RecordQueue = lazy(() => import('./components/RecordIntake'))
const MessageCenter = lazy(() => import('./components/MessageCenter'))
const BillingQueue = lazy(() => import('./components/BillingDesk'))
const AuditReview = lazy(() => import('./components/AuditReview'))
const OutsideRecords = lazy(() => import('./components/ChartHistory').then(module => ({ default: module.OutsideRecords })))
const Documents = lazy(() => import('./components/Documents'))
const PatientBackground = lazy(() => import('./components/ChartHistory').then(module => ({ default: module.PatientBackground })))
const ImagingHistory = lazy(() => import('./components/ChartHistory').then(module => ({ default: module.ImagingHistory })))


type FocusTarget = 'page' | 'section' | 'allergies'

const sexAtBirthLabels: Record<
  Patient['sex_at_birth'],
  string
> = {
  female: 'Female',
  male: 'Male',
  intersex:
    'Intersex / another sex variation',
  unknown: 'Unknown',
  prefer_not_to_answer:
    'Prefer not to answer',
}


function patientPronouns(
  patient: Patient,
): string {
  if (!patient.pronouns) {
    return 'Pronouns not recorded'
  }

  if (patient.pronouns === 'other') {
    return (
      patient.custom_pronouns ??
      'Other pronouns'
    )
  }

  if (
    patient.pronouns ===
    'prefer_not_to_answer'
  ) {
    return 'Prefer not to answer'
  }

  return patient.pronouns
}


type ChartSection = 'billing' | 'documents' | 'summary' | 'health' | 'immunizations' | 'appointments' | 'notes' | 'orders' | 'care'
const chartSections: SectionOption<ChartSection>[] = [
  { id: 'summary', label: 'Summary' },
  { id: 'health', label: 'Health record' },
  { id: 'documents', label: 'Documents' },
  { id: 'billing', label: 'Billing' },
  { id: 'immunizations', label: 'Immunizations' },
  { id: 'appointments', label: 'Appointments' },
  { id: 'notes', label: 'Visit notes' },
  { id: 'orders', label: 'Labs & referrals' },
  { id: 'care', label: 'Care plan' },
]

function StaffApp({ isAdmin, signOutGuard, homeAction, onReady }: { homeAction: RefObject<(() => void) | null>; isAdmin: boolean; signOutGuard: RefObject<(() => boolean) | null>; onReady: () => void }) {

  const [queueLocation, setQueueLocation] = useState(initialWorklist)
  const pendingReturn = useRef<ReturnPosition | null>(null)
  const cancelFocusRestore = useRef<(() => void) | null>(null)
  const [destination, setDestination] = useState<StaffDestination>('dashboard')
  const [selectedTask, setSelectedTask] = useState<number | null>(null)
  const [selectedApplication, setSelectedApplication] = useState<number | null>(null)
  const [selectedSubmission, setSelectedSubmission] = useState<number | null>(null)
  const [unansweredOnly, setUnansweredOnly] = useState(false)
  const [billingLocation, setBillingLocation] = useState<BillingDeskLocation>({ view: 'accounts' })
  const [chartSection, setChartSection] = useState<ChartSection>('summary')
  const [allergyRevision, setAllergyRevision] = useState(0)
  const [showPortalPreview, setShowPortalPreview] = useState(false)
  const dirtyForms = useRef(new WeakSet<HTMLFormElement>())
  const workspaceRef = useRef<HTMLDivElement>(null)
  const [focusRequest, setFocusRequest] = useState<{ target: FocusTarget; revision: number }>({ target: 'page', revision: 0 })
  const openRequest = useRef(0)
  const [scheduleDay, setScheduleDay] =
    useState(localDate)

  const [
    selectedPatient,
    setSelectedPatient,
  ] = useState<Patient | null>(null)

  const [appointmentToReview, setAppointmentToReview] =
    useState<number | null>(null)

  const [noteToReview, setNoteToReview] = useState<{
    id: number
    request: number
    source: string
  } | null>(null)

  const [noteToStart, setNoteToStart] = useState<{
    appointmentId: number
    request: number
  } | null>(null)
  const [notesRefreshCount, setNotesRefreshCount] = useState(0)

  const [
    isAddingPatient,
    setIsAddingPatient,
  ] = useState(false)

  const [
    isEditingPatient,
    setIsEditingPatient,
  ] = useState(false)

  const [error, setError] =
    useState<string | null>(null)

  const {
    search, setSearch, patients, setPatients, directoryPage, setDirectoryPage,
    pageStart, directoryTotal, directoryQuery, isSearching, searchPatients, invalidateSearch,
  } = usePatientDirectory(setError)

  const focusRevealedWorkspace = useCallback(() => {
    onReady()
    cancelFocusRestore.current?.()
    const point = pendingReturn.current
    if (point && workspaceRef.current) {
      pendingReturn.current = null
      cancelFocusRestore.current = restoreReturnPosition(workspaceRef.current, point)
      return
    }
    if (focusRequest.revision === 0) return
    const selector = { page: 'main h1', section: '.chart-section-heading h2', allergies: '#chart-allergies h2' }[focusRequest.target]
    const heading = workspaceRef.current?.querySelector<HTMLElement>(selector)
    if (heading) {
      heading.tabIndex = -1
      heading.focus()
    }
  }, [focusRequest, onReady])

  function requestFocus(target: FocusTarget = 'page') {
    setFocusRequest(current => ({ target, revision: current.revision + 1 }))
  }

  const confirmNavigation = useCallback(() => {
    const forms = workspaceRef.current?.querySelectorAll<HTMLFormElement>('form:not(.search-form):not([data-view-filter])')
    const pendingAddenda = workspaceRef.current?.querySelector('[data-unsaved-addenda="true"]')
    const dirtyVisibleForm = forms && Array.from(forms).some(form =>
      form.dataset.unsaved !== 'false' && dirtyForms.current.has(form) && form.getClientRects().length > 0)
    if (pendingAddenda || dirtyVisibleForm) {
      return window.confirm('Leave this screen? Unsaved form changes will be discarded.')
    }
    return true
  }, [])

  useEffect(() => {
    signOutGuard.current = confirmNavigation
    return () => { if (signOutGuard.current === confirmNavigation) signOutGuard.current = null }
  }, [confirmNavigation, signOutGuard])

  const screen = {
    destination, selectedPatient, chartSection, showPortalPreview, isAddingPatient, isEditingPatient,
    billingLocation, scheduleDay, queueLocation, unansweredOnly, search, directoryPage,
    directoryQuery: directoryQuery.current, appointmentToReview, selectedTask, selectedSubmission, selectedApplication,
    noteToStart, noteToReview, returnPoint: null as ReturnPosition | null,
  }
  const history = useStaffHistory(screen, confirmNavigation, saved => {
    openRequest.current += 1
    invalidateSearch()
    cancelFocusRestore.current?.()
    dirtyForms.current = new WeakSet()
    pendingReturn.current = saved.returnPoint
    setDestination(saved.destination)
    setSelectedPatient(saved.selectedPatient)
    setChartSection(saved.chartSection)
    setShowPortalPreview(saved.showPortalPreview)
    setIsAddingPatient(saved.isAddingPatient)
    setIsEditingPatient(saved.isEditingPatient)
    setQueueLocation(saved.queueLocation)
    setBillingLocation(saved.billingLocation)
    setUnansweredOnly(saved.unansweredOnly)
    setAppointmentToReview(saved.appointmentToReview)
    setSelectedTask(saved.selectedTask)
    setSelectedSubmission(saved.selectedSubmission)
    setSelectedApplication(saved.selectedApplication)
    setNoteToStart(saved.noteToStart)
    setNoteToReview(saved.noteToReview)
    setScheduleDay(saved.scheduleDay)
    setError(null)
    setSearch(saved.search)
    setDirectoryPage(saved.directoryPage)
    directoryQuery.current = saved.directoryQuery
    if (saved.destination === 'patients' && !saved.selectedPatient && !saved.isAddingPatient) {
      void searchPatients(saved.directoryQuery, saved.directoryPage)
    }
    const restoringChart = saved.selectedPatient && !saved.isEditingPatient && !saved.showPortalPreview
    requestFocus(restoringChart ? 'section' : 'page')
  })
  useEffect(() => () => cancelFocusRestore.current?.(), [])

  function rememberOrigin() {
    const point = readReturnPosition(workspaceRef.current)
    if (!point) return
    history.remember(point)
  }

  useLayoutEffect(() => {
    homeAction.current = () => navigate('dashboard')
    return () => { homeAction.current = null }
  })
  function navigate(next: StaffDestination, awaiting = false) {
    if (!confirmNavigation()) return
    openRequest.current += 1
    invalidateSearch()
    if (destination === 'billing' && next !== 'billing') setBillingLocation({ view: 'accounts' })
    setQueueLocation(initialWorklist)
    setUnansweredOnly(awaiting)
    setDestination(next)
    setSelectedPatient(null)
    setIsAddingPatient(false)
    setIsEditingPatient(false)
    setShowPortalPreview(false)
    setNoteToReview(null)
    setNoteToStart(null)
    setAppointmentToReview(null)
    setError(null)
    if (next === 'schedule' && destination === 'dashboard') setScheduleDay(localDate())
    if (next === 'patients') {
      setSearch('')
      void searchPatients('')
    }
    window.scrollTo({ top: 0, behavior: 'auto' })
    requestFocus()
  }

  function selectChartSection(next: ChartSection, focus: FocusTarget = 'section') {
    if (next === chartSection) {
      if (focus === 'allergies') requestFocus(focus)
      return
    }
    if (!confirmNavigation()) return
    setChartSection(next)
    setSelectedApplication(null)
    setNoteToReview(null)
    setNoteToStart(null)
    setAppointmentToReview(null)
    setSelectedTask(null)
    setSelectedSubmission(null)
    requestFocus(focus)
  }

  function returnToDirectory() {
    if (history.backTo(saved => saved.destination === destination && !saved.selectedPatient && !saved.isAddingPatient)) return
    if (!confirmNavigation()) return
    openRequest.current += 1
    setSelectedPatient(null)
    setShowPortalPreview(false)
    setIsEditingPatient(false)
    if (destination === 'patients') {
      setSearch(directoryQuery.current)
      void searchPatients(directoryQuery.current, directoryPage)
    }
    requestFocus()
  }


  async function openPatient(
    patientId: number,
    appointmentId: number | null = null,
    target?: { kind: 'start' } | { kind: 'open' | 'submission' | 'task' | 'application'; id: number },
  ) {
    if (!confirmNavigation()) return
    const request = ++openRequest.current
    if (!selectedPatient) rememberOrigin()
    setError(null)

    try {
      const response = await apiFetch(
        `${API_BASE_URL}/patients/${patientId}`
      )

      if (request !== openRequest.current) return
      if (!response.ok) {
        const message = await getApiErrorMessage(response)
        if (request === openRequest.current) setError(message)
        return
      }

      const patient: Patient =
        await response.json()
      if (request !== openRequest.current) return

      setSelectedPatient(patient)
      setSelectedTask(target?.kind === 'task' ? target.id : null)
      setSelectedApplication(target?.kind === 'application' ? target.id : null)
      setSelectedSubmission(target?.kind === 'submission' ? target.id : null)
      if (!target && appointmentId === null) requestFocus()
      setPatients((current) => current.map((item) => item.id === patient.id ? patient : item))
      setChartSection(target?.kind === 'task' ? 'care' : target?.kind === 'submission' ? 'documents' : target?.kind === 'application' ? 'billing' : target ? 'notes'
        : appointmentId !== null ? 'appointments'
        : ['desk', 'checkout', 'results', 'referrals'].includes(destination) ? 'orders'
        : ['goals', 'followups'].includes(destination) ? 'care'
        : destination === 'records' ? 'documents'
        : destination === 'billing' ? 'billing'
        : 'summary')
      setShowPortalPreview(false)
      setAppointmentToReview(appointmentId)
      setNoteToReview(
        target?.kind === 'open'
          ? { id: target.id, request: 1, source: staffDestinationLabels[destination] }
          : null
      )
      setNoteToStart(
        target?.kind === 'start' && appointmentId !== null
          ? { appointmentId, request: 1 }
          : null
      )
    } catch (requestError) {
      if (request !== openRequest.current) return
      console.error(requestError)

      setError(
        'The patient record could not be opened.'
      )
    }
  }


  function renderWorkspace() {
    if (isAddingPatient) {
    return (
      <main className="chart-page">
        <section className="patient-chart">
          <button
            className="back-button"
            type="button"
            onClick={() => {
              if (confirmNavigation()) { setIsAddingPatient(false); requestFocus() }
            }}
          >
            ← Back to patient search
          </button>


          <header className="patient-header">
            <div>
              <p className="eyebrow">
                Patient Registry
              </p>

              <h1>Add Patient</h1>

              <p className="patient-meta">
                Create a new patient record.
              </p>
            </div>
          </header>


          <PatientForm
            onPatientSaved={(patientId) => {
              dirtyForms.current = new WeakSet()
              setIsAddingPatient(false)
              void openPatient(patientId)
            }}
          />
        </section>
      </main>
    )
  }


  if (
    isEditingPatient &&
    selectedPatient
  ) {
    return (
      <main className="chart-page">
        <section className="patient-chart">
          <button
            className="back-button"
            type="button"
            onClick={() => {
              if (confirmNavigation()) { setIsEditingPatient(false); requestFocus() }
            }}
          >
            ← Back to patient overview
          </button>


          <header className="patient-header">
            <div>
              <p className="eyebrow">
                Patient Registry
              </p>

              <h1>Edit Patient</h1>

              <p className="patient-meta">
                <strong>{selectedPatient.first_name} {selectedPatient.last_name}</strong>
                {' · '}<PatientDob value={selectedPatient.date_of_birth} />
              </p>
            </div>
          </header>


          <PatientForm
            patient={selectedPatient}
            onPatientSaved={(patientId) => {
              dirtyForms.current = new WeakSet()
              setIsEditingPatient(false)
              void openPatient(patientId)
            }}
          />
        </section>
      </main>
    )
  }


  if (selectedPatient && showPortalPreview) {
    return (
      <PatientPortalPreview
        patient={selectedPatient}
        onBack={() => { setShowPortalPreview(false); requestFocus() }}
      />
    )
  }

  if (selectedPatient) {
    return (
      <main className="chart-page">
        <section className="patient-chart chart-workbench">
          <button
            className="back-button"
            type="button"
            onClick={returnToDirectory}
          >
            ← Back to {destination === 'patients' ? 'patient search' : staffDestinationLabels[destination].toLowerCase()}
          </button>


          <aside className="patient-context" aria-label="Patient identification and allergies">
            <header className="patient-header chart-identity">
              <div className="chart-identity-line">
                <h1>{[selectedPatient.first_name, selectedPatient.preferred_name && `(${selectedPatient.preferred_name})`,
                  selectedPatient.middle_name, selectedPatient.last_name, selectedPatient.suffix].filter(Boolean).join(' ')}</h1>
                <span className={`chart-state ${selectedPatient.archived_at ? 'chart-state-archived' : ''}`}>
                  {selectedPatient.archived_at ? 'Archived' : 'Active'}
                </span>
              </div>
              <dl className="chart-demographics">
                <div><dt>DOB</dt><dd><time dateTime={selectedPatient.date_of_birth}>{selectedPatient.date_of_birth}</time></dd></div>
                <div><dt>Chart</dt><dd>#{String(selectedPatient.id).padStart(6, '0')}</dd></div>
              </dl>
              <details className="chart-more" key={selectedPatient.id}>
                <summary>Chart actions</summary>
                <dl className="chart-demographics">
                  <div><dt>Pronouns</dt><dd>{patientPronouns(selectedPatient)}</dd></div>
                  <div><dt>Sex at birth</dt><dd>{sexAtBirthLabels[selectedPatient.sex_at_birth]}</dd></div>
                </dl>
                <div className="chart-identity-actions">
                  <button className="secondary-action-button" type="button" disabled={Boolean(selectedPatient.archived_at)}
                    onClick={() => { if (confirmNavigation()) { setIsEditingPatient(true); requestFocus() } }}>Edit Patient</button>
                  <button className="secondary-action-button" type="button"
                    onClick={() => { if (confirmNavigation()) { setShowPortalPreview(true); requestFocus() } }}>Preview Patient Portal</button>
                </div>
              </details>
            </header>
            <ChartAllergyContext key={selectedPatient.id + ':' + chartSection + ':' + allergyRevision}
              patientId={selectedPatient.id} onReview={() => selectChartSection('health', 'allergies')} />
          </aside>
          <div className="chart-activity">
          <SectionNavigation label="Patient chart sections" compactLabel="Chart section"
            options={isAdmin ? chartSections : chartSections.filter(option => option.id !== 'billing')}
            current={chartSection} onChange={selectChartSection} />
          {chartSection !== 'appointments' && chartSection !== 'notes' && <div className="chart-section-heading">
            <h2>{chartSections.find(item => item.id === chartSection)?.label}</h2>
            {chartSection === 'summary' && <button className="secondary-action-button" type="button"
              onClick={() => selectChartSection('health')}>Open full health record</button>}
          </div>}
          {(chartSection === 'health' || chartSection === 'orders' || chartSection === 'care') &&
            <ChartSectionLinks section={chartSection} />}
          <div className="overview-grid" key={selectedPatient.id + ':' + chartSection}>
            {chartSection === 'summary' && <>
              <ClinicalSnapshot patientId={selectedPatient.id} />
              <PatientTimeline key={selectedPatient.id} patientId={selectedPatient.id} />
              <PatientLifecycleControls key={selectedPatient.id} patientId={selectedPatient.id}
                onChanged={(patient) => {
                  setSelectedPatient((current) => current?.id === patient.id ? patient : current)
                  setPatients((current) => current.map((item) => item.id === patient.id ? patient : item))
                }} />
            </>}
            {isAdmin && chartSection === 'billing' && <Billing patientId={selectedPatient.id} applicationId={selectedApplication} archived={Boolean(selectedPatient.archived_at)} />}
            {chartSection === 'documents' && <Documents selectedSubmission={selectedSubmission} patientId={selectedPatient.id} staff isAdmin={isAdmin} archived={Boolean(selectedPatient.archived_at)} />}
            {chartSection === 'health' && <>
              <PatientBackground key={selectedPatient.id} patientId={selectedPatient.id} />
              <ProblemList patientId={selectedPatient.id} />
              <MedicationList patientId={selectedPatient.id} />
              <AllergyList patientId={selectedPatient.id} onChanged={() => setAllergyRevision(n => n + 1)} />
              <VitalList patientId={selectedPatient.id} />
              <OutsideRecords patientId={selectedPatient.id} />
            </>}
            {chartSection === 'immunizations' && <Immunizations key={selectedPatient.id} patientId={selectedPatient.id} staff archived={Boolean(selectedPatient.archived_at)} />}
            {chartSection === 'care' && <>
              <CareGoals key={selectedPatient.id} patientId={selectedPatient.id} />
              <FollowUpTasks selectedTask={selectedTask} key={selectedPatient.id} patientId={selectedPatient.id} />
            </>}
            {chartSection === 'orders' && <>
              <PatientLabHistory key={selectedPatient.id} patientId={selectedPatient.id} archived={Boolean(selectedPatient.archived_at)} />
              <PatientReferralHistory key={selectedPatient.id} patientId={selectedPatient.id} />
              <ImagingHistory key={selectedPatient.id} patientId={selectedPatient.id} staff />
            </>}
            {chartSection === 'notes' && <EncounterList
              key={selectedPatient.id}
              patientId={selectedPatient.id}
              noteToReview={noteToReview}
              noteToStart={noteToStart}
              onNoteSaved={() => setNotesRefreshCount((count) => count + 1)}
            />}
            {chartSection === 'appointments' && <AppointmentList
              key={selectedPatient.id}
              patientId={selectedPatient.id}
              highlightAppointmentId={appointmentToReview}
              source={staffDestinationLabels[destination]}
              notesRefreshCount={notesRefreshCount}
              onOpenVisitNote={(id) => {
                if (!confirmNavigation()) return
                setNoteToStart(null)
                setNoteToReview((current) => ({ id, request: (current?.request ?? 0) + 1, source: 'Appointments' }))
                setChartSection('notes')
              }}
              onStartVisitNote={(appointmentId) => {
                if (!confirmNavigation()) return
                setNoteToReview(null)
                setNoteToStart((current) => ({ appointmentId, request: (current?.request ?? 0) + 1 }))
                setChartSection('notes')
              }}
            />}
          </div>
          </div>
        </section>
      </main>
    )
  }


  if (destination === 'dashboard') return <StaffDashboard isAdmin={isAdmin} onNavigate={next => navigate(next, next === 'messages')} chartError={error}
    onOpenVisit={(patientId, appointmentId) => void openPatient(patientId, appointmentId)} />

  if (destination === 'records') return <RecordQueue onOpen={(patient, id) => void openPatient(patient, null, { kind: 'submission', id })} chartError={error}/>
  if (destination === 'messages') return <MessageCenter key={String(unansweredOnly)} staff admin={isAdmin} initiallyAwaiting={unansweredOnly}/>

  if (destination === 'requests') {
    return (
      <AppointmentChangeRequestsWorklist
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId, appointmentId) => {
          void openPatient(patientId, appointmentId)
        }}
        patientError={error}
      />
    )
  }

  if (destination === 'followups') {
    return (
      <OpenFollowUpTasksWorklist
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId, id) => void openPatient(patientId, null, { kind: 'task', id })}
        patientError={error}
      />
    )
  }

  if (destination === 'goals') {
    return (
      <ActiveCareGoalsWorklist
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId) => {
          void openPatient(patientId)
        }}
        patientError={error}
      />
    )
  }

  if (destination === 'referrals') {
    return (
      <PendingReferralWorklist
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId) => {
          void openPatient(patientId)
        }}
        patientError={error}
      />
    )
  }

  if (destination === 'results') {
    return (
      <UnreleasedLabResultsWorklist
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId) => {
          void openPatient(patientId)
        }}
        patientError={error}
      />
    )
  }

  if (isAdmin && (destination === 'desk' || destination === 'checkout')) {
    return <LabDesk key={destination} checkoutOnly={destination === 'checkout'}
      onOpenChart={id => void openPatient(id)} chartError={error} />
  }

  if (destination === 'past') {
    return (
      <PastAppointmentsWorklist
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId, appointmentId) => {
          void openPatient(patientId, appointmentId)
        }}
        onStartVisitNote={(patientId, appointmentId) => {
          void openPatient(patientId, appointmentId, { kind: 'start' })
        }}
        onOpenVisitNote={(patientId, appointmentId, noteId) => {
          void openPatient(patientId, appointmentId, { kind: 'open', id: noteId })
        }}
        patientError={error}
      />
    )
  }

  if (destination === 'schedule') {
    return (
      <ClinicSchedule
        day={scheduleDay}
        onDayChange={setScheduleDay}
        onBack={() => navigate('patients')}
        onOpenPatient={(patientId, appointmentId) => {
          void openPatient(patientId, appointmentId)
        }}
        onStartVisitNote={(patientId, appointmentId) => {
          void openPatient(patientId, appointmentId, { kind: 'start' })
        }}
        onOpenVisitNote={(patientId, appointmentId, noteId) => {
          void openPatient(patientId, appointmentId, { kind: 'open', id: noteId })
        }}
        patientError={error}
      />
    )
  }


  if (destination === 'billing' && isAdmin) return <BillingQueue location={billingLocation} onNavigate={setBillingLocation}
    onOpen={(id, applicationId) => void openPatient(id, null, applicationId === undefined ? undefined : { kind: 'application', id: applicationId })} chartError={error} />
  if (destination === 'audit' && isAdmin) return <AuditReview />

  return (
    <main className="search-page directory-page">
      <section className="search-panel directory-panel">
        <div className="search-panel-header">
          <div><h1>Patient Search</h1></div>

        </div>


        <form
          className="search-form"
          onSubmit={(event) => {
            event.preventDefault()

            void searchPatients()
          }}
        >
          <input
            className="search-input"
            type="search"
            aria-label="Name or chart number"
            maxLength={256}
            value={search}
            onChange={(event) =>
              setSearch(event.target.value)
            }
            placeholder="Name or chart number"
          />

          {search && <button className="secondary-action-button directory-clear" type="button"
            onClick={() => { setSearch(''); void searchPatients('') }}>Clear search</button>}
          <button
            className="search-button"
            type="submit"
            disabled={isSearching}
          >
            {isSearching
              ? 'Searching...'
              : 'Search'}
          </button>
          <button className="add-patient-button" type="button" onClick={() => { setIsAddingPatient(true); requestFocus() }}>
            + Add Patient
          </button>
        </form>


        {error && (
          <p
            className="form-error"
            role="alert"
          >
            {error}
          </p>
        )}


        {!isSearching &&
          !error &&
          patients.length === 0 && (
            <p className="empty-message">
              No patients found.
            </p>
          )}


        {isSearching && <p role="status" className="directory-status">Loading patients…</p>}
        {!isSearching && !error && patients.length > 0 && <div className="directory-list-heading" aria-hidden="true">
          <span>Patient</span><span>Date of birth</span><span>Chart status</span><span></span>
        </div>}
        <ul className="patient-list" aria-label="Patient directory" hidden={isSearching || Boolean(error)}>
          {patients.map((patient) => (
            <li key={patient.id}>
              <button
                className="patient-result"
                data-chart-link={patient.id}
                type="button"
                onClick={() => {
                  void openPatient(
                    patient.id
                  )
                }}
              >
                <span className="patient-name">
                  {patient.last_name},{' '}
                  {patient.first_name}

                  {patient.preferred_name &&
                    ` (${patient.preferred_name})`}
                </span>

                <span className="patient-dob"><PatientDob value={patient.date_of_birth} /> · Chart #{patient.id}</span>
                <span className={`chart-state ${patient.archived_at ? 'chart-state-archived' : ''}`}>{patient.archived_at ? 'Archived' : 'Active'}</span>
                <span className="directory-chevron" aria-hidden="true">›</span>
              </button>
            </li>
          ))}
        </ul>
        {!isSearching && !error && <div className="directory-pagination">
          <p className="directory-status" role="status">
            {directoryTotal} {directoryTotal === 1 ? 'patient' : 'patients'} found
            {directoryTotal > directoryPageSize && (
              <> · Showing {pageStart + 1}–{pageStart + patients.length}</>
            )}
          </p>
          {directoryTotal > directoryPageSize && <nav aria-label="Patient directory pages">
            <button type="button" className="secondary-action-button"
              disabled={directoryPage === 0} onClick={() => void searchPatients(directoryQuery.current, directoryPage - 1)}>Previous</button>
            <button type="button" className="secondary-action-button"
              disabled={pageStart + directoryPageSize >= directoryTotal}
              onClick={() => void searchPatients(directoryQuery.current, directoryPage + 1)}>Next</button>
          </nav>}
        </div>}
      </section>
    </main>
  )
  }

  return (
    <div className="staff-workspace">
      <WorkspaceNavigation current={selectedPatient || isAddingPatient ? 'patients' : destination}
        chartLabel={isAddingPatient ? 'Add Patient' : selectedPatient ? 'Patient chart' : null}
        isAdmin={isAdmin} onNavigate={navigate} />
      <div className="workspace-content" ref={workspaceRef}
        onReset={event => {
          if (!event.defaultPrevented && event.target instanceof HTMLFormElement) dirtyForms.current.delete(event.target)
        }}
        onChangeCapture={(event) => {
          if (event.target instanceof HTMLElement) {
            const form = event.target.closest('form')
            if (form && !form.matches('.search-form, [data-view-filter]')) dirtyForms.current.add(form)
          }
        }}>
        <ScreenBoundary
          resetKey={`${destination}:${selectedPatient?.id ?? ''}:${chartSection}:${isAddingPatient}:${isEditingPatient}:${showPortalPreview}`}
          onReady={focusRevealedWorkspace}>
          <WorklistLocationContext.Provider value={{ location: queueLocation, update: setQueueLocation }}>
            {renderWorkspace()}
          </WorklistLocationContext.Provider>
        </ScreenBoundary>
      </div>
    </div>
  )
}

function App() {
  const [account, setAccount] = useState<SignedInAccount | null>(null)
  const signOutGuard = useRef<(() => boolean) | null>(null)
  const [signInMode, setSignInMode] = useState<'staff' | 'patient'>('patient')
  const focusAfterTransition = useRef(false)
  const [signingOut, setSigningOut] = useState(false)
  const staffHomeAction = useRef<(() => void) | null>(null)
  const portalHomeAction = useRef<(() => void) | null>(null)

  useEffect(() => {
    const sessionEnded = () => {
      focusAfterTransition.current = true
      setAccount(null)
    }
    window.addEventListener('emr:session-ended', sessionEnded)
    return () => window.removeEventListener('emr:session-ended', sessionEnded)
  }, [])

  const focusRevealedPage = useCallback(() => {
    if (!focusAfterTransition.current) return
    const heading = document.querySelector<HTMLElement>('main h1')
    if (heading) {
      focusAfterTransition.current = false
      heading.tabIndex = -1
      heading.focus()
    }
  }, [])

  useEffect(() => { focusRevealedPage() }, [account, signInMode, focusRevealedPage])

  function goHome() {
    if (account?.account_type === 'patient') portalHomeAction.current?.()
    else staffHomeAction.current?.()
  }

  async function signOut() {
    if (signingOut) return
    if (signOutGuard.current && !signOutGuard.current()) return
    if (account?.account_type === 'patient' && document.querySelector('.patient-workspace form[data-unsaved="true"]') &&
        !window.confirm('Sign out and discard unsaved changes?')) return
    setSigningOut(true)
    try {
      await apiFetch(`${API_BASE_URL}/auth/logout`, { method: 'POST' })
    } finally {
      setAccessToken(null)
      focusAfterTransition.current = true
      setAccount(null)
      setSigningOut(false)
    }
  }

  if (!account) {
    return (
      <SignIn
        key={signInMode}
        mode={signInMode}
        onModeChange={(mode) => {
          // Prepare the next role's screen while credentials are being entered.
          if (mode === 'patient') void loadPatientPortal().catch(() => undefined)
          focusAfterTransition.current = true
          setSignInMode(mode)
        }}
        onSignedIn={(signedIn) => {
          focusAfterTransition.current = true
          setAccount(signedIn)
        }}
      />
    )
  }

  const role = account.account_type === 'patient' ? 'patient' : account.staff_role
  const workspaceName = role === 'admin' ? 'Practice administration' :
    role === 'patient' ? 'Patient portal' : 'Clinical workspace'
  return (
    <div className={`role-workspace role-${role}`}>
      <header className={`session-bar ${account.account_type === 'patient' ? 'patient-session-bar' : ''}`}>
        <div className="workspace-brand"><BrandMark /><strong>Primary Care EMR</strong><span className="workspace-product">{workspaceName}</span></div>
        <div className="session-account"><strong>{account.display_name || account.username}</strong><span>{account.account_type === 'patient' ? <PatientDob value={account.date_of_birth} /> : account.staff_role === 'admin' ? 'Administrator' : 'Clinician'}</span></div>
        <button type="button" className="workspace-home-action" disabled={signingOut} onClick={goHome}>Workspace home</button>
        <button type="button" disabled={signingOut} onClick={() => void signOut()}>
          {signingOut ? 'Signing out…' : 'Sign out'}
        </button>
      </header>
      {account.account_type === 'patient'
        ? <ScreenBoundary resetKey={`patient:${account.id}`} onReady={focusRevealedPage}>
            <PatientPortal goHomeRef={portalHomeAction} />
          </ScreenBoundary>
        : <StaffApp key={account.id} homeAction={staffHomeAction} isAdmin={account.staff_role === 'admin'} signOutGuard={signOutGuard} onReady={focusRevealedPage} />}
    </div>
  )
}

export default App
