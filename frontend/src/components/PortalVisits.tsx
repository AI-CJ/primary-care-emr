import { formatPortalDate } from '../portalAppointments'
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
        {visit => <details open={focusId === visit.id || undefined}>
          <summary><time dateTime={visit.visit_date}>{formatPortalDate(visit.visit_date, true)}</time> · {visit.reason_for_visit}</summary>
          {visit.patient_instructions
            ? <p className="portal-patient-instructions"><strong>Your care instructions</strong>{'\n'}{visit.patient_instructions}</p>
            : <p>No patient instructions recorded for this visit.</p>}
        </details>}
      </PortalHistoryPage>
    </section>
  )
}
