import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import { formatPortalDate } from '../portalAppointments'
import type { Encounter } from '../types'
import EncounterForm from './EncounterForm'
import EncounterAddenda, { type AddendumDraft, type AddendumEditorProps } from './EncounterAddenda'
import EncounterProblems from './EncounterProblems'
import EncounterVitals from './EncounterVitals'
import EncounterMedications from './EncounterMedications'
import EncounterAllergies from './EncounterAllergies'
import EncounterLabOrders from './EncounterLabOrders'
import EncounterReferrals from './EncounterReferrals'
import { useInlineEditorFocus } from '../useInlineEditorFocus'

type EncounterListProps = {
  patientId: number
  noteToReview?: { id: number; request: number; source: string } | null
  noteToStart?: { appointmentId: number; request: number } | null
  onNoteSaved?: () => void
}

const noteSections: Array<{
  key: 'subjective' | 'objective' | 'assessment' | 'plan' | 'patient_instructions'
  heading: string
}> = [
  { key: 'subjective', heading: 'Subjective' },
  { key: 'objective', heading: 'Objective' },
  { key: 'assessment', heading: 'Assessment' },
  { key: 'plan', heading: 'Plan' },
  { key: 'patient_instructions', heading: 'Patient instructions' },
]


function EncounterDetails({
  encounter,
  focusRequest,
  ...editor
}: AddendumEditorProps & {
  encounter: Encounter
  focusRequest: number | null
}) {
  const [isExpanded, setIsExpanded] = useState(false)
  const detailsRef = useRef<HTMLDetailsElement>(null)
  const summaryRef = useRef<HTMLElement>(null)

  useEffect(() => {
    if (focusRequest === null) return

    const details = detailsRef.current
    const summary = summaryRef.current
    if (!details || !summary) return

    details.open = true
    summary.focus({ preventScroll: true })
    summary.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' })
  }, [focusRequest])

  return (
    <details
      ref={detailsRef}
      className="encounter-details"
      onToggle={(event) => setIsExpanded(event.currentTarget.open)}
    >
      <summary ref={summaryRef}>View note</summary>
      <div className="encounter-sections">
        {(encounter.appointment_id !== null || encounter.finalized_at !== null) && <p className="encounter-meta">
          {encounter.appointment_id !== null && <>Linked appointment #{encounter.appointment_id}</>}
          {encounter.appointment_id !== null && encounter.finalized_at !== null && ' · '}
          {encounter.finalized_at !== null && <>
            {encounter.signer_name ? `Signed by ${encounter.signer_name}` : 'Signer not recorded'} · <time dateTime={encounter.finalized_at}>
              {new Date(encounter.finalized_at).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })}
            </time>
          </>}
        </p>}
        {noteSections.map(({ key, heading }) =>
          encounter[key] && (
            <section className="encounter-section" key={key}>
              <h3>{heading}</h3>
              <p>{encounter[key]}</p>
            </section>
          )
        )}
        {isExpanded && <EncounterProblems encounter={encounter} />}
        {isExpanded && <EncounterVitals encounter={encounter} />}
        {isExpanded && <EncounterMedications encounter={encounter} />}
        {isExpanded && <EncounterAllergies encounter={encounter} />}
        {isExpanded && <EncounterLabOrders encounter={encounter} />}
        {isExpanded && <EncounterReferrals encounter={encounter} />}
        {encounter.finalized_at !== null && (isExpanded || editor.draft) && (
          <EncounterAddenda encounterId={encounter.id} {...editor} />
        )}
      </div>
    </details>
  )
}

function EncounterList({
  patientId,
  noteToReview = null,
  noteToStart = null,
  onNoteSaved,
}: EncounterListProps) {
  const [drafts, setDrafts] = useState<Record<number, AddendumDraft>>({})

  function updateDraft(id: number, draft?: AddendumDraft, savedReference?: string) {
    setDrafts(current => {
      if (savedReference && current[id]?.reference !== savedReference) return current
      const next = { ...current }
      if (draft) next[id] = draft
      else delete next[id]
      return next
    })
  }

  const [encounters, setEncounters] = useState<Encounter[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isAdding, setIsAdding] = useState(false)
  const [editing, setEditing] = useState<Encounter | null>(null)
  const [startingAppointmentId, setStartingAppointmentId] = useState<number | null>(null)
  const [startNoteMessage, setStartNoteMessage] = useState<string | null>(null)
  const handledStartRequest = useRef<number | null>(null)
  const startHeadingRef = useRef<HTMLHeadingElement>(null)
  const [reviewReady, setReviewReady] = useState<number | null>(null)
  const reviewRequest = useRef(0)
  const [finalizingId, setFinalizingId] = useState<number | null>(null)
  const [reviewedInstructionsId, setReviewedInstructionsId] = useState<number | null>(null)
  const [finalizeError, setFinalizeError] = useState<{
    encounterId: number
    message: string
  } | null>(null)
  const [message, setMessage] = useState('')
  const headingId = useId()
  const { containerRef, rememberTrigger, returnToHeading } = useInlineEditorFocus(isAdding || editing !== null)

  async function review(id: number) {
    const request = ++reviewRequest.current
    setReviewReady(null)
    setReviewedInstructionsId(null)
    setFinalizeError(null)
    try {
      const response = await apiFetch(API_BASE_URL + '/encounters/' + id)
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      const fresh: Encounter = await response.json()
      if (request !== reviewRequest.current) return
      setEncounters(rows => rows.map(row => row.id === id ? fresh : row))
      setReviewReady(id)
    } catch (error) {
      if (request === reviewRequest.current) {
        setFinalizeError({ encounterId: id, message: error instanceof Error ? error.message : 'Could not load this note.' })
      }
    }
  }

  const loadEncounters = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    setFinalizeError(null)
    setReviewedInstructionsId(null)
    setEncounters([])

    try {
      const response = await apiFetch(
        API_BASE_URL + '/patients/' + patientId + '/encounters'
      )
      if (!response.ok) {
        setError(await getApiErrorMessage(response))
        return
      }

      const data: Encounter[] = await response.json()
      setEncounters(data)
    } catch (requestError) {
      console.error(requestError)
      setError('Visit notes could not be loaded.')
    } finally {
      setIsLoading(false)
    }
  }, [patientId])

  useEffect(() => {
    let active = true
    queueMicrotask(() => {
      if (active) void loadEncounters()
    })
    return () => { active = false }
  }, [loadEncounters])

  const [openedNote, setOpenedNote] = useState<typeof noteToReview>(null)
  if (noteToReview && openedNote !== noteToReview) {
    const note = encounters.find(item => item.id === noteToReview.id)
    if (note) {
      setOpenedNote(noteToReview)
      if (!note.finalized_at) setEditing(note)
    }
  }

  useEffect(() => {
    if (!noteToStart || handledStartRequest.current === noteToStart.request) return

    let active = true
    queueMicrotask(() => {
      if (!active || handledStartRequest.current === noteToStart.request) return
      handledStartRequest.current = noteToStart.request
      if (isAdding || editing) {
        setStartNoteMessage(
          'Close the current note form before starting a note for appointment #' +
          noteToStart.appointmentId + '.'
        )
        return
      }

      setStartNoteMessage(null)
      setStartingAppointmentId(noteToStart.appointmentId)
      setIsAdding(true)
    })
    return () => { active = false }
  }, [noteToStart, isAdding, editing])

  useEffect(() => {
    if (!isAdding || startingAppointmentId === null) return
    startHeadingRef.current?.focus({ preventScroll: true })
    startHeadingRef.current?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' })
  }, [isAdding, startingAppointmentId])

  function closeAddForm() {
    setIsAdding(false)
    setStartingAppointmentId(null)
    setStartNoteMessage(null)
  }

  function finishEditing() {
    returnToHeading()
    closeAddForm()
    setEditing(null)
    setMessage('Visit note saved.')
    onNoteSaved?.()
    void loadEncounters()
  }

  async function handleFinalize(encounter: Encounter) {
    setFinalizeError(null)
    setFinalizingId(encounter.id)
    try {
      const response = await apiFetch(
        API_BASE_URL + '/encounters/' + encounter.id + '/finalize?revision=' + encounter.revision,
        { method: 'POST' }
      )
      if (!response.ok) {
        setReviewReady(null)
        setFinalizeError({ encounterId: encounter.id, message: await getApiErrorMessage(response) })
        return
      }
      await loadEncounters()
    } catch (requestError) {
      console.error(requestError)
      setFinalizeError({ encounterId: encounter.id, message: 'The visit note could not be finalized.' })
    } finally {
      setFinalizingId(null)
    }
  }

  const linkedAppointmentIds = encounters.flatMap((encounter) =>
    encounter.appointment_id === null ? [] : [encounter.appointment_id]
  )

  return (
    <section className="overview-card encounter-card" data-unsaved-addenda={Object.keys(drafts).length > 0} ref={containerRef} aria-labelledby={headingId}>
      <div className="overview-card-header chart-section-heading">
        <h2 id={headingId}>Visit notes</h2>
        {!isAdding && !editing && (
          <button
            className="secondary-action-button"
            type="button"
            data-editor-trigger="add"
            onClick={() => {
              rememberTrigger('add')
              setMessage('')
              setStartingAppointmentId(null)
              setStartNoteMessage(null)
              setIsAdding(true)
            }}
          >
            + Add Visit Note
          </button>
        )}
      </div>
      <p role="status" aria-atomic="true" className="form-success editor-status">{message}</p>

      {startNoteMessage && (
        <p className="form-error" role="status">{startNoteMessage}</p>
      )}

      {isAdding && (
        <div>
          {startingAppointmentId !== null && (
            <h3 ref={startHeadingRef} tabIndex={-1}>
              Visit note for appointment #{startingAppointmentId}
            </h3>
          )}
          <EncounterForm
            patientId={patientId}
            initialAppointmentId={startingAppointmentId}
            linkedAppointmentIds={linkedAppointmentIds}
            onSaved={finishEditing}
            onCancel={closeAddForm}
          />
        </div>
      )}

      {editing && (
        <EncounterForm
          patientId={patientId}
          encounter={editing}
          linkedAppointmentIds={linkedAppointmentIds}
          onSaved={finishEditing}
          onCancel={() => setEditing(null)}
        />
      )}

      {noteToReview && (isAdding || (editing && editing.id !== noteToReview.id)) && (
        <p role="status">
          Close the current note form to open linked visit note #{noteToReview.id}.
        </p>
      )}

      {!isAdding && !editing && isLoading && <p role="status">Loading visit notes...</p>}

      {!isAdding && !editing && error && (
        <p className="form-error" role="alert">{error}</p>
      )}

      {!isLoading && !error && noteToReview &&
        !encounters.some((encounter) => encounter.id === noteToReview.id) && (
          <p className="form-error" role="alert">
            Linked visit note #{noteToReview.id} could not be found in this chart.
          </p>
        )}

      {!isAdding && !editing && !isLoading && !error &&
        encounters.length === 0 && <p>No visit notes recorded yet.</p>}

      {!isAdding && !editing && !isLoading && !error &&
        encounters.length > 0 && (
          <div className="encounter-list">
            {encounters.map((encounter) => (
              <article
                className={encounter.id === noteToReview?.id
                  ? 'encounter-row encounter-row-review'
                  : 'encounter-row'}
                key={encounter.id}
              >
                <div className="encounter-row-header">
                  <div>
                    <div className="encounter-title-line"><strong>{encounter.reason_for_visit}</strong><span className={encounter.finalized_at ? 'note-state note-state-final' : 'note-state'}>{encounter.finalized_at ? 'Finalized' : 'Draft'}</span></div>
                    {encounter.id === noteToReview?.id && (
                      <p className="linked-record-source">From {noteToReview.source.toLowerCase()}</p>
                    )}
                    <p className="encounter-meta">
                      <time dateTime={encounter.visit_date}>
                        {formatPortalDate(encounter.visit_date, true)}
                      </time>
                    </p>
                  </div>
                  {encounter.finalized_at === null && (
                    <button
                      className="secondary-action-button"
                      type="button"
                      aria-label={
                        'Edit visit note from ' + encounter.visit_date +
                        ': ' + encounter.reason_for_visit
                      }
                      disabled={finalizingId !== null}
                      data-editor-trigger={'encounter-' + encounter.id}
                      onClick={() => { rememberTrigger('encounter-' + encounter.id); setMessage(''); setEditing(encounter) }}
                    >
                      Edit
                    </button>
                  )}
                </div>

                <EncounterDetails
                  encounter={encounter}
                  draft={drafts[encounter.id]}
                  onDraftChange={draft => updateDraft(encounter.id, draft)}
                  onSaved={reference => updateDraft(encounter.id, undefined, reference)}
                  focusRequest={
                    encounter.id === noteToReview?.id ? noteToReview.request : null
                  }
                />
                {encounter.finalized_at === null && (
                  <details className="encounter-finalize-review" name={headingId + '-finalize'} onToggle={event => {
                    if (event.currentTarget.open) void review(encounter.id)
                  }}>
                    <summary>Review and finalize</summary>
                    <div className="encounter-finalize-content">
                      <p>
                        Finalizing locks this note. The visit date, reason, and any patient
                        instructions below will appear in the patient portal preview.
                        Check for information that should stay in the staff chart.
                      </p>
                      {noteSections.filter(field => field.key !== 'patient_instructions' && encounter[field.key]).map(field =>
                        <p key={field.key}><strong>{field.heading}</strong> {encounter[field.key]}</p>)}
                      <h3>Patient instructions to release</h3>
                      {encounter.patient_instructions ? (
                        <p className="encounter-release-text">{encounter.patient_instructions}</p>
                      ) : (
                        <p>No patient instructions entered for this visit.</p>
                      )}
                      {encounter.patient_instructions && (
                        <label className="encounter-release-confirmation">
                          <input
                            type="checkbox"
                            checked={reviewedInstructionsId === encounter.id}
                            disabled={reviewReady !== encounter.id || finalizingId !== null}
                            onChange={(event) => setReviewedInstructionsId(
                              event.target.checked ? encounter.id : null
                            )}
                          />
                          <span>
                            I reviewed these instructions and confirmed they are appropriate
                            for the patient portal preview.
                          </span>
                        </label>
                      )}
                      {(!encounter.assessment || !encounter.plan) && (
                        <p>Complete the assessment and plan before finalizing this note.</p>
                      )}
                      {finalizeError?.encounterId === encounter.id && (
                        <div role="alert">{finalizeError.message} <button type="button" onClick={() => void review(encounter.id)}>Reload for review</button></div>
                      )}
                      <div className="encounter-form-actions">
                        <button
                          className="save-patient-button"
                          type="button"
                          disabled={
                            reviewReady !== encounter.id || finalizingId !== null || !encounter.assessment || !encounter.plan ||
                            (Boolean(encounter.patient_instructions) &&
                              reviewedInstructionsId !== encounter.id)
                          }
                          onClick={() => void handleFinalize(encounter)}
                        >
                          {finalizingId === encounter.id ? 'Finalizing...' : 'Confirm finalization'}
                        </button>
                      </div>
                    </div>
                  </details>
                )}
              </article>
            ))}
          </div>
        )}
    </section>
  )
}

export default EncounterList
