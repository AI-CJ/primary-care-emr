"""Referral routes shared by the server and browser workspace."""
from fastapi import Depends, FastAPI, Query

from backend.models import UserAccount
from backend.schemas import (
    ReferralCancel,
    ReferralComplete,
    ReferralCreate,
    ReferralRead,
    PatientReferralRead,
    PortalReferralSummary,
    PendingReferralRead,
)
from backend.referrals import (
    cancel_referral,
    complete_referral,
    create_referral,
    list_referrals,
    list_patient_referrals,
    list_portal_preview_referrals,
    list_pending_referrals,
)


def register_referral_routes(app: FastAPI, open_session, current_patient_account):
    @app.get(
        "/worklists/pending-referrals",
        response_model=list[PendingReferralRead],
    )
    def read_pending_referrals():
        with open_session() as session:
            return [
                PendingReferralRead(
                    **ReferralRead.model_validate(referral).model_dump(),
                    patient_id=patient.id,
                    patient_name=f"{patient.preferred_name or patient.first_name} {patient.last_name}",
                    date_of_birth=patient.date_of_birth,
                    visit_date=visit_date,
                )
                for referral, visit_date, patient in list_pending_referrals(session)
            ]


    @app.get(
        "/patients/{patient_id}/portal-preview/referrals",
        response_model=list[PortalReferralSummary],
    )
    def read_portal_preview_referrals(
        patient_id: int,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=3, ge=1, le=100),
    ):
        with open_session() as session:
            return list_portal_preview_referrals(session, patient_id, offset=offset, limit=limit)


    @app.get("/portal/referrals", response_model=list[PortalReferralSummary])
    def read_portal_referrals(
        account: UserAccount = Depends(current_patient_account),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=3, ge=1, le=100),
    ):
        with open_session() as session:
            return list_portal_preview_referrals(session, account.patient_id, offset=offset, limit=limit)


    @app.get(
        "/patients/{patient_id}/referrals",
        response_model=list[PatientReferralRead],
    )
    def read_patient_referrals(patient_id: int):
        with open_session() as session:
            return [
                PatientReferralRead(
                    **ReferralRead.model_validate(referral).model_dump(),
                    visit_date=visit_date,
                )
                for referral, visit_date in list_patient_referrals(session, patient_id)
            ]


    @app.get(
        "/encounters/{encounter_id}/referrals",
        response_model=list[ReferralRead],
    )
    def read_encounter_referrals(encounter_id: int):
        with open_session() as session:
            return list_referrals(session, encounter_id)


    @app.post(
        "/encounters/{encounter_id}/referrals",
        response_model=ReferralRead,
        status_code=201,
    )
    def add_encounter_referral(encounter_id: int, referral_data: ReferralCreate):
        with open_session() as session:
            referral = create_referral(session, encounter_id, referral_data)
            session.commit()
            session.refresh(referral)
            return referral


    @app.post(
        "/referrals/{referral_id}/cancel",
        response_model=ReferralRead,
    )
    def cancel_referral_request(referral_id: int, cancellation: ReferralCancel):
        with open_session() as session:
            referral = cancel_referral(session, referral_id, cancellation)
            session.commit()
            session.refresh(referral)
            return referral


    @app.post(
        "/referrals/{referral_id}/complete",
        response_model=ReferralRead,
    )
    def complete_referral_request(referral_id: int, follow_up: ReferralComplete):
        with open_session() as session:
            referral = complete_referral(session, referral_id, follow_up)
            session.commit()
            session.refresh(referral)
            return referral
