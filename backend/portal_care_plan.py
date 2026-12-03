"""Patient-facing care plan assembled from the same records as the portal history."""

from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.encounters import list_portal_preview_visits
from backend.portal_care_goals import list_portal_preview_care_goals
from backend.referrals import list_portal_preview_referrals
from backend.schemas import PortalCareGoalSummary, PortalReferralSummary, PortalVisitSummary


class InstructionSource(PortalVisitSummary):
    history_index: int


class ReferralSource(PortalReferralSummary):
    history_index: int


class PortalCarePlan(BaseModel):
    goals: list[PortalCareGoalSummary]
    instructions: list[InstructionSource]
    referrals: list[ReferralSource]
    latest_visit: PortalVisitSummary | None


def read_care_plan(session: Session, patient_id: int) -> PortalCarePlan:
    visits = list_portal_preview_visits(session, patient_id, limit=None)
    referrals = list_portal_preview_referrals(session, patient_id, limit=None)
    return PortalCarePlan(
        goals=list_portal_preview_care_goals(session, patient_id),
        instructions=[
            InstructionSource(**visit.model_dump(), history_index=index)
            for index, visit in enumerate(visits)
            if visit.patient_instructions and visit.patient_instructions.strip()
        ],
        referrals=[
            ReferralSource(**referral.model_dump(), history_index=index)
            for index, referral in enumerate(referrals)
        ],
        latest_visit=visits[0] if visits else None,
    )
