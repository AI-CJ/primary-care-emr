import { formatPortalDate } from '../portalAppointments'
import { useWorklistLocation } from '../worklistLocation'
import PatientDob from './PatientDob'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { FollowUpTask } from '../types'
import { useWorklistView } from '../useWorklistView'
import WorklistControls from './WorklistControls'

type OpenFollowUpTask = FollowUpTask & {
  date_of_birth: string
  patient_name: string
  is_overdue: boolean
}

type OpenFollowUpTasksWorklistProps = {
  onBack: () => void
  onOpenPatient: (patientId: number, taskId: number) => void
  patientError: string | null
}

function OpenFollowUpTasksWorklist({
  onBack,
  onOpenPatient,
  patientError,
}: OpenFollowUpTasksWorklistProps) {
  const [tasks, setTasks] = useState<OpenFollowUpTask[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)
  const { location: { filter: owner }, update } = useWorklistLocation()
  const filtered = useMemo(() => !tasks || owner === 'all' ? tasks :
    tasks.filter(task => (task.team ?? 'unassigned') === owner), [tasks, owner])
  const worklist = useWorklistView(filtered, task =>
    `${task.patient_name} ${task.title} ${task.details ?? ''} ${task.id}`)

  const list = useRef<HTMLOListElement>(null)
  const [notice, setNotice] = useState('')
  const nextRow = useRef<number | null>(null)
  const openRequest = useRef<AbortController | null>(null)
  useEffect(() => () => openRequest.current?.abort(), [])
  useLayoutEffect(() => {
    if (nextRow.current === null) return
    const links = list.current?.querySelectorAll<HTMLButtonElement>('[data-task-link]')
    const target = links?.[Math.min(nextRow.current, links.length - 1)] ?? worklist.controls.summaryRef.current
    target?.focus()
    nextRow.current = null
  }, [tasks, worklist.controls.summaryRef])

  async function openTask(task: OpenFollowUpTask, row: number) {
    openRequest.current?.abort()
    const controller = new AbortController()
    openRequest.current = controller
    setNotice('')
    try {
      const response = await apiFetch(API_BASE_URL + '/follow-up-tasks/' + task.id, { signal: controller.signal })
      if (!response.ok) throw new Error(await getApiErrorMessage(response))
      const current: FollowUpTask = await response.json()
      if (controller.signal.aborted) return
      if (current.status !== 'open') {
        nextRow.current = row
        setNotice(`Task #${task.id} was ${current.status} and has left the open worklist.`)
        setTasks(rows => rows?.filter(item => item.id !== task.id) ?? null)
        return
      }
      onOpenPatient(current.patient_id, current.id)
    } catch (error) {
      if (!controller.signal.aborted) setNotice(error instanceof Error ? error.message : 'Could not open this task.')
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    queueMicrotask(() => {
      if (controller.signal.aborted) return
      setTasks(null)
      setError(null)
    })

    async function loadTasks() {
      try {
        const response = await apiFetch(
          API_BASE_URL + '/worklists/open-follow-up-tasks',
          { signal: controller.signal },
        )
        if (!response.ok) {
          throw new Error(await getApiErrorMessage(response))
        }

        const records: OpenFollowUpTask[] = await response.json()
        if (!controller.signal.aborted) setTasks(records)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(
            requestError instanceof TypeError
              ? 'The server could not be reached. Try again.'
              : requestError instanceof Error
                ? requestError.message
                : 'Open follow-up tasks could not be loaded.',
          )
        }
      }
    }

    void loadTasks()
    return () => controller.abort()
  }, [refreshCount])

  const overdueCount = tasks?.filter((task) => task.is_overdue).length ?? 0

  return (
    <main className="search-page">
      <section
        className="search-panel schedule-panel clinical-worklist"
        aria-labelledby="open-follow-up-tasks-heading"
      >
        <div className="search-panel-header">
          <div>
            <h1 id="open-follow-up-tasks-heading">Open follow-ups</h1>
            <p className="pending-lab-intro">Open tasks in due-date order, with overdue tasks first.</p>
          </div>
          <button
            className="secondary-action-button"
            type="button"
            onClick={() => setRefreshCount((count) => count + 1)}
            disabled={tasks === null && error === null}
          >
            Refresh
          </button>
        </div>

        {notice && <p role="status">{notice}</p>}
        {patientError && <p className="form-error" role="alert">{patientError}</p>}
        {!tasks && !error && (
          <p className="empty-message" role="status">Loading follow-up tasks...</p>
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
        {tasks && (
          <WorklistControls {...worklist.controls} label="Open follow-ups"
            searchLabel="Find a follow-up" placeholder="Patient, task or task number"
            filter={
              <label className="worklist-filter">Assigned team
                <select value={owner} onChange={event => {
                  const filter = event.target.value
                  update(current => ({ ...current, filter, page: 0 }))
                }}>
                  <option value="all">All teams</option>
                  <option value="unassigned">Unassigned</option>
                  <option value="clinical">Clinical team</option>
                  <option value="front_desk">Front desk</option>
                </select>
              </label>
            }
            summary={<>{tasks.length} open task{tasks.length === 1 ? '' : 's'}
              {overdueCount > 0 && <> · {overdueCount} overdue</>}</>}>
            {worklist.rows.length === 0 ? (
              <p className="empty-message">{tasks.length ? 'No follow-up tasks match your search.' : 'No open follow-up tasks.'}</p>
            ) : (
              <ol ref={list} className="pending-lab-list" start={worklist.controls.start + 1} aria-label="Open follow-up tasks">
                {worklist.rows.map((task, row) => (
                  <li className="pending-lab-row" key={task.id}>
                    <div>
                      <div className="worklist-identity">
                        <button
                          className="schedule-patient-link"
                          type="button"
                          aria-describedby={'task-dob-' + task.id}
                          data-task-link={task.id}
                          onClick={() => void openTask(task, row)}
                          aria-label={'Open chart for ' + task.patient_name}
                        >
                          {task.patient_name}
                        </button>
                        <PatientDob value={task.date_of_birth} id={'task-dob-' + task.id} />
                      </div>
                      <div className="pending-lab-title"><strong>{task.title}</strong></div>
                      {task.details && <p className="pending-lab-reason">{task.details}</p>}
                    </div>
                    <div className="worklist-timing">
                      <p className="pending-lab-meta">{task.due_date
                        ? <>Due <time dateTime={task.due_date}>{formatPortalDate(task.due_date, true)}</time></>
                        : 'No due date'}</p>
                      {task.is_overdue && <span className="pending-lab-priority pending-lab-priority-urgent">Overdue</span>}
                      <p className="pending-lab-meta">{task.team === 'clinical' ? 'Clinical team' : task.team === 'front_desk' ? 'Front desk' : 'Unassigned'}
                        {' · '}{task.priority === 'urgent' ? 'Urgent' : 'Routine'}</p>
                      <small className="worklist-reference">Added {formatPortalDate(task.created_at.slice(0, 10), true)} · Task #{task.id}</small>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </WorklistControls>
        )}
        <p className="pending-lab-disclaimer">
          These tasks do not send notifications.
        </p>
        <button className="back-button" type="button" onClick={onBack}>
          Patient directory
        </button>
      </section>
    </main>
  )
}

export default OpenFollowUpTasksWorklist
