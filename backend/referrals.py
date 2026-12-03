"""Specialist referral requests recorded during a visit."""

from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from backend.encounters import bump_draft_revision
from backend.models import Encounter, Patient, Referral
from backend.patient_lifecycle import lock_active_patient
from backend.schemas import PortalReferralSummary, ReferralCancel, ReferralComplete, ReferralCreate


def list_referrals(session: Session, encounter_id: int) -> list[Referral]:
    if session.get(Encounter, encounter_id) is None:
        raise HTTPException(status_code=404, detail="Visit note not found")

    query = (
        select(Referral)
        .where(Referral.encounter_id == encounter_id)
        .order_by(Referral.requested_at, Referral.id)
    )
    return list(session.scalars(query).all())


def list_patient_referrals(
    session: Session, patient_id: int
) -> list[tuple[Referral, date]]:
    """Return referrals from all visits in one patient's chart."""
    if session.get(Patient, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    query = (
        select(Referral, Encounter.visit_date)
        .join(Encounter, Referral.encounter_id == Encounter.id)
        .where(Encounter.patient_id == patient_id)
        .order_by(
            Encounter.visit_date.desc(),
            Referral.requested_at.desc(),
            Referral.id.desc(),
        )
    )
    return list(session.execute(query).all())



def list_portal_preview_referrals(
    session: Session, patient_id: int, *, offset: int = 0, limit: int | None = 3
) -> list[PortalReferralSummary]:
    """Show recent referral status without staff-only clinical details."""
    if session.get(Patient, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    rows = session.execute(
        select(
            Referral.id,
            Referral.specialty,
            Referral.priority,
            Referral.status,
            Referral.seen_on,
            Encounter.visit_date,
        )
        .join(Encounter, Referral.encounter_id == Encounter.id)
        .where(Encounter.patient_id == patient_id, Encounter.finalized_at.is_not(None))
        .order_by(Referral.requested_at.desc(), Referral.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [
        PortalReferralSummary(
            id=referral_id,
            specialty=specialty,
            priority=priority,
            status=status,
            seen_on=seen_on,
            visit_date=visit_date,
        )
        for referral_id, specialty, priority, status, seen_on, visit_date in rows
    ]


def list_pending_referrals(
    session: Session,
) -> list[tuple[Referral, date, Patient]]:
    """Outstanding specialist requests across the clinic, urgent first."""
    query = (
        select(Referral, Encounter.visit_date, Patient)
        .join(Encounter, Referral.encounter_id == Encounter.id)
        .join(Patient, Encounter.patient_id == Patient.id)
        .where(Referral.status == "requested", Patient.archived_at.is_(None))
        .order_by(
            case((Referral.priority == "urgent", 0), else_=1),
            Referral.requested_at,
            Referral.id,
        )
    )
    return list(session.execute(query).all())


def create_referral(
    session: Session, encounter_id: int, referral_data: ReferralCreate
) -> Referral:
    # Coordinate with archive/reactivation before locking the visit.
    patient_id = session.scalar(
        select(Encounter.patient_id).where(Encounter.id == encounter_id)
    )
    if patient_id is None:
        raise HTTPException(status_code=404, detail="Visit note not found")
    lock_active_patient(session, patient_id)
    # Prevent a referral from being added while the visit is being finalized.
    encounter = session.scalar(
        select(Encounter).where(Encounter.id == encounter_id).with_for_update()
    )
    if encounter is None:
        raise HTTPException(status_code=404, detail="Visit note not found")
    if encounter.finalized_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Referrals cannot be added to a finalized visit note.",
        )

    referral = Referral(
        encounter_id=encounter.id,
        status="requested",
        **referral_data.model_dump(),
    )
    encounter.revision += 1
    session.add(referral)
    session.flush()
    return referral


def _lock_active_referral(session: Session, referral_id: int) -> Referral:
    """Lock the owning patient before the referral to serialize clinical writes."""
    patient_id = session.scalar(
        select(Encounter.patient_id)
        .join(Referral, Referral.encounter_id == Encounter.id)
        .where(Referral.id == referral_id)
    )
    if patient_id is None:
        raise HTTPException(status_code=404, detail="Referral request not found")
    lock_active_patient(session, patient_id)
    referral = session.scalar(
        select(Referral).where(Referral.id == referral_id).with_for_update()
    )
    if referral is None:
        raise HTTPException(status_code=404, detail="Referral request not found")
    return referral


def cancel_referral(
    session: Session, referral_id: int, cancellation: ReferralCancel
) -> Referral:
    referral = _lock_active_referral(session, referral_id)
    if referral.status != "requested":
        raise HTTPException(
            status_code=409, detail="Only pending referral requests can be cancelled."
        )

    # A pending request may be withdrawn after its visit note is finalized.
    bump_draft_revision(session, referral.encounter_id)
    referral.status = "cancelled"
    referral.cancelled_at = datetime.now(timezone.utc)
    referral.cancellation_reason = cancellation.reason
    session.flush()
    return referral


def complete_referral(
    session: Session, referral_id: int, follow_up: ReferralComplete
) -> Referral:
    referral = _lock_active_referral(session, referral_id)
    if referral.status != "requested":
        raise HTTPException(
            status_code=409, detail="Only pending referrals can be completed."
        )

    encounter = session.get(Encounter, referral.encounter_id)
    if follow_up.seen_on < encounter.visit_date:
        raise HTTPException(
            status_code=409,
            detail="Specialist visit date cannot precede the referring visit.",
        )

    # Follow-up can be recorded after the original visit note is finalized.
    bump_draft_revision(session, referral.encounter_id)
    referral.status = "completed"
    referral.completed_at = datetime.now(timezone.utc)
    referral.seen_on = follow_up.seen_on
    referral.follow_up_summary = follow_up.follow_up_summary
    session.flush()
    return referral
