import PatientDob from './PatientDob'
import { useEffect, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { CareGoal } from '../types'
import { useWorklistView } from '../useWorklistView'
import WorklistControls from './WorklistControls'

type ActiveCareGoal = CareGoal & {
  date_of_birth: string
  patient_name: string
  is_overdue: boolean
}

type ActiveCareGoalsWorklistProps = {
  onBack: () => void
  onOpenPatient: (patientId: number) => void
  patientError: string | null
}

function ActiveCareGoalsWorklist({
  onBack,
  onOpenPatient,
  patientError,
}: ActiveCareGoalsWorklistProps) {
  const [goals, setGoals] = useState<ActiveCareGoal[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)
  const worklist = useWorklistView(goals, goal =>
    `${goal.patient_name} ${goal.title} ${goal.id}`)

  useEffect(() => {
    const controller = new AbortController()
    queueMicrotask(() => {
      if (controller.signal.aborted) return
      setGoals(null)
      setError(null)
    })

    async function loadGoals() {
      try {
        const response = await apiFetch(
          API_BASE_URL + '/worklists/active-care-goals',
          { signal: controller.signal },
        )
        if (!response.ok) {
          throw new Error(await getApiErrorMessage(response))
        }

        const records: ActiveCareGoal[] = await response.json()
        if (!controller.signal.aborted) setGoals(records)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(
            requestError instanceof TypeError
              ? 'The server could not be reached. Try again.'
              : requestError instanceof Error
                ? requestError.message
                : 'Active care goals could not be loaded.',
          )
        }
      }
    }

    void loadGoals()
    return () => controller.abort()
  }, [refreshCount])

  return (
    <main className="search-page">
      <section
        className="search-panel schedule-panel"
        aria-labelledby="active-care-goals-heading"
      >
        <button className="back-button" type="button" onClick={onBack}>
          ← Back to patient search
        </button>
        <div className="search-panel-header">
          <div>
            <h1 id="active-care-goals-heading">Active Care Goals</h1>
            <p className="pending-lab-intro">
              Open goals across the clinic, ordered by target date. Overdue goals
              appear first, and goals without target dates appear last. Open a
              chart to review progress or update an outcome.
            </p>
          </div>
          <button
            className="secondary-action-button"
            type="button"
            onClick={() => setRefreshCount((count) => count + 1)}
            disabled={goals === null && error === null}
          >
            Refresh
          </button>
        </div>

        {patientError && <p className="form-error" role="alert">{patientError}</p>}
        {!goals && !error && (
          <p className="empty-message" role="status">Loading care goals...</p>
        )}
        {error && (
          <div>
            <p className="form-error" role="alert">{error}</p>
            <button
              className="secondary-action-button"
              type="button"
              onClick={() => setRefreshCount((count) => count + 1)}
            >
              Try Again
            </button>
          </div>
        )}
        {goals && (
          <>
            <WorklistControls {...worklist.controls} label="Active care goals"
              searchLabel="Find a care goal" placeholder="Patient, goal or goal number"
              summary={<>{goals.length} active goal{goals.length === 1 ? '' : 's'}
                {goals.some(goal => goal.is_overdue) && <> · {goals.filter(goal => goal.is_overdue).length} overdue</>}</>} />
            {worklist.rows.length === 0 ? (
              <p className="empty-message">{goals.length ? 'No care goals match your search.' : 'No active care goals.'}</p>
            ) : (
              <ol className="pending-lab-list" start={worklist.controls.start + 1} aria-label="Active care goals">
                {worklist.rows.map((goal) => (
                  <li className="pending-lab-row" key={goal.id}>
                    <div>
                      <div className="pending-lab-title">
                        <strong>{goal.title}</strong>
                        {goal.is_overdue && (
                          <span className="pending-lab-priority pending-lab-priority-urgent">
                            Overdue
                          </span>
                        )}
                      </div>
                      <p className="pending-lab-meta">
                        {goal.target_date ? (
                          <>Target <time dateTime={goal.target_date}>
                            {goal.target_date}
                          </time></>
                        ) : 'No target date'}
                        {' · '}
                        Added <time dateTime={goal.created_at}>
                          {goal.created_at.slice(0, 10)}
                        </time>
                        {' · '}Goal #{goal.id}
                      </p>
                    </div>
                    <div className="pending-lab-patient">
                      <button
                        className="schedule-patient-link"
                        type="button"
                        aria-describedby={'goal-dob-' + goal.id}
                        onClick={() => onOpenPatient(goal.patient_id)}
                        aria-label={'Open chart for ' + goal.patient_name}
                      >
                        {goal.patient_name}
                      </button>
                      <PatientDob value={goal.date_of_birth} id={'goal-dob-' + goal.id} />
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

export default ActiveCareGoalsWorklist
