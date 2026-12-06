import { formatPortalDate } from '../portalAppointments'
import type { PortalReferralSummary } from '../types'
import { portalReferralsPath } from '../portalReferralRoutes'
import PortalHistoryPage, { type HistoryPageProps } from './PortalHistoryPage'

const statusLabels: Record<PortalReferralSummary['status'], string> = {
  requested: 'Recorded for follow-up',
  completed: 'Specialist visit documented',
  cancelled: 'Cancelled',
}

export default function PortalReferrals({ patientId, offset, onPage, focusId }: HistoryPageProps) {
  return (
    <section className="portal-card" aria-labelledby="portal-referrals">
      <h2 id="portal-referrals">My referrals</h2>
      <p className="portal-help">
        Recent specialist referrals from finalized visits in your chart.
      </p>

      <PortalHistoryPage<PortalReferralSummary> path={portalReferralsPath(patientId)} noun="referrals"
        size={3} offset={offset} onPage={onPage} focusId={focusId} empty="No specialist referrals are recorded in your chart.">
        {referral => <>
          <strong>{referral.specialty}</strong>
          <span>Status: {statusLabels[referral.status]}</span>
          <span>
            Recorded at visit on <time dateTime={referral.visit_date}>
              {formatPortalDate(referral.visit_date, true)}
            </time>
          </span>
          {referral.priority === 'urgent' && <span>Marked urgent in this chart</span>}
          {referral.status === 'completed' && referral.seen_on && (
            <span>
              Specialist visit recorded on <time dateTime={referral.seen_on}>
                {formatPortalDate(referral.seen_on, true)}
              </time>
            </span>
          )}
        </>}
      </PortalHistoryPage>
    </section>
  )
}
