import type { PortalVisitSummary } from '../types'
import { portalVisitsPath } from '../portalVisitRoutes'
import PortalHistoryPage, { type HistoryPageProps } from './PortalHistoryPage'

export default function PortalVisits({ patientId, offset, onPage, focusId }: HistoryPageProps) {
  return (
    <section className="portal-card" aria-labelledby="portal-visits">
      <h2 id="portal-visits">My past visits</h2>
      <p className="portal-help">
        Recent visits with finalized notes in your chart.
        Only instructions written for patients are shown. Draft notes and private clinical details stay in the staff chart.
      </p>

      <PortalHistoryPage<PortalVisitSummary> path={portalVisitsPath(patientId)} noun="visits"
        size={5} offset={offset} onPage={onPage} focusId={focusId} empty="No finalized visits are available in your chart.">
        {visit => <>
          <strong>{visit.reason_for_visit}</strong>
          <span>
            Visit on <time dateTime={visit.visit_date}>{visit.visit_date}</time>
          </span>
          {visit.patient_instructions && (
            <span className="portal-patient-instructions">
              <strong>Your care instructions</strong>{'\n'}{visit.patient_instructions}
            </span>
          )}
        </>}
      </PortalHistoryPage>
    </section>
  )
}
