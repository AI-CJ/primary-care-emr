import { useEffect, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from '../api'
import { groupPortalCareGoals } from '../portalCareGoalGroups'
import type { PortalCareGoalSummary, PortalReferralSummary, PortalVisitSummary } from '../types'
import PracticeContacts from './PracticeContacts'

type Indexed<T> = T & { history_index: number }
type Plan = {
  goals: PortalCareGoalSummary[]
  instructions: Indexed<PortalVisitSummary>[]
  referrals: Indexed<PortalReferralSummary>[]
  latest_visit: PortalVisitSummary | null
}
export type PlanSource = { kind: 'visit' | 'referral'; id: number; index: number }
type Props = { patientId?: number; onSource: (source: PlanSource) => void; returnSource?: PlanSource }

function Goal({ goal }: { goal: PortalCareGoalSummary }) {
  const closed = goal.completed_at ?? goal.discontinued_at
  return <li><details><summary>{goal.title}</summary>
    <span>Care goal recorded on {goal.created_at.slice(0, 10)}</span>
    {goal.target_date && <span>Target date: {goal.target_date}</span>}
    {closed && <span>{goal.status === 'completed' ? 'Completed' : 'Discontinued'} on {closed.slice(0, 10)}</span>}
  </details></li>
}

export default function PortalCarePlan({ patientId, onSource, returnSource }: Props) {
  const path = patientId === undefined ? '/portal/care-plan' : `/patients/${patientId}/portal-preview/care-plan`
  const [plan, setPlan] = useState<Plan | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const response = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const data: Plan = await response.json()
        if (!controller.signal.aborted) setPlan(data)
      } catch (reason) {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : 'Your care plan could not be loaded.')
      }
    }
    void load()
    return () => controller.abort()
  }, [path, attempt])
  useEffect(() => {
    if (plan && returnSource) document.getElementById(`plan-${returnSource.kind}-${returnSource.id}`)?.focus()
  }, [plan, returnSource])

  if (error) return <section className="portal-card"><p role="alert">{error}</p>
    <button onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try Again</button></section>
  if (!plan) return <p role="status">Loading care plan...</p>
  const { active, past } = groupPortalCareGoals(plan.goals)
  const open = plan.referrals.filter(row => row.status === 'requested')
  const closed = plan.referrals.filter(row => row.status !== 'requested')
  function source(kind: PlanSource['kind'], row: { id: number; history_index: number }, label: string) {
    return <button type="button" className="secondary-action-button" id={`plan-${kind}-${row.id}`}
      onClick={() => onSource({ kind, id: row.id, index: row.history_index })}>{label}</button>
  }
  function referral(row: Indexed<PortalReferralSummary>) {
    return <li key={row.id}><strong>{row.specialty}</strong>
      <span>Referral from visit on {row.visit_date} · {row.status}</span>
      {source('referral', row, 'View referral details')}
    </li>
  }
  if (!plan.instructions.length && !plan.goals.length && !plan.referrals.length) {
    return <section className="portal-card"><h3>Your care plan</h3>
      <p>Your care team has not shared visit instructions, referrals or goals yet.</p>
      {plan.latest_visit ? source('visit', { id: plan.latest_visit.id, history_index: 0 }, 'View latest visit') : <PracticeContacts />}
    </section>
  }
  return <section className="portal-card" aria-label="Your care plan">
    {plan.instructions.length > 0 && <><h3>Instructions from signed visits</h3>
      <ul className="portal-records">{plan.instructions.map(visit => <li key={visit.id}>
        <strong>{visit.reason_for_visit} · {visit.visit_date}</strong>
        <span className="portal-patient-instructions">{visit.patient_instructions}</span>
        {source('visit', visit, 'View visit summary')}
      </li>)}</ul></>}
    {(active.length > 0 || open.length > 0) && <><h3>Current goals and referrals</h3>
      <ul className="portal-records">{active.map(goal => <Goal key={'goal-' + goal.id} goal={goal} />)}
        {open.map(referral)}</ul></>}
    {(past.length > 0 || closed.length > 0) && <><h3>Completed and closed items</h3>
      <ul className="portal-records">{past.map(goal => <Goal key={'goal-' + goal.id} goal={goal} />)}
        {closed.map(referral)}</ul></>}
  </section>
}
