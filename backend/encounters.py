"""Create and finalize patient visit notes."""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.models import Appointment, Encounter, EncounterAddendum, EncounterVital, Patient, UserAccount
from backend.patient_lifecycle import lock_active_patient
from backend.schemas import EncounterAddendumCreate, EncounterCreate, EncounterUpdate, PortalVisitSummary


def list_portal_preview_visits(
    session: Session, patient_id: int, *, offset: int = 0, limit: int | None = 5
) -> list[PortalVisitSummary]:
    """Return finalized visit headers without clinical note text."""
    if session.get(Patient, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    rows = session.execute(
        select(Encounter.id, Encounter.visit_date, Encounter.reason_for_visit, Encounter.patient_instructions)
        .where(Encounter.patient_id == patient_id, Encounter.finalized_at.is_not(None))
        .order_by(Encounter.visit_date.desc(), Encounter.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [
        PortalVisitSummary(
            id=visit_id,
            visit_date=visit_date,
            reason_for_visit=reason,
            patient_instructions=instructions,
        )
        for visit_id, visit_date, reason, instructions in rows
    ]


def create_encounter(
    session: Session,
    patient_id: int,
    encounter_data: EncounterCreate,
) -> Encounter:
    """Save a note without changing appointment lifecycle state."""
    # Serialize both linked and standalone notes with chart archival.
    lock_active_patient(session, patient_id)

    if encounter_data.appointment_id is not None:
        appointment = session.get(Appointment, encounter_data.appointment_id)
        if appointment is None or appointment.patient_id != patient_id:
            raise HTTPException(status_code=404, detail="Appointment not found")
        if appointment.status not in ("checked_in", "completed"):
            raise HTTPException(
                status_code=409,
                detail="Only checked-in or completed appointments can have linked notes.",
            )
        if appointment.scheduled_date != encounter_data.visit_date:
            raise HTTPException(
                status_code=409,
                detail="Visit date must match the appointment date.",
            )

        existing_id = session.scalar(
            select(Encounter.id).where(
                Encounter.appointment_id == appointment.id
            )
        )
        if existing_id is not None:
            raise HTTPException(
                status_code=409,
                detail="This appointment already has a visit note.",
            )

    encounter = Encounter(
        patient_id=patient_id, **encounter_data.model_dump()
    )
    session.add(encounter)
    return encounter


def lock_active_encounter(session: Session, encounter_id: int) -> Encounter:
    """Lock the owning patient before the visit to coordinate chart writes."""
    patient_id = session.scalar(
        select(Encounter.patient_id).where(Encounter.id == encounter_id)
    )
    if patient_id is None:
        raise HTTPException(status_code=404, detail="Visit note not found")
    lock_active_patient(session, patient_id)
    encounter = session.scalar(
        select(Encounter).where(Encounter.id == encounter_id).execution_options(populate_existing=True).with_for_update()
    )
    if encounter is None:
        raise HTTPException(status_code=404, detail="Visit note not found")
    return encounter


def bump_draft_revision(session: Session, encounter_id: int) -> None:
    """Invalidate a draft review when a linked record changes under the patient lock."""
    session.execute(update(Encounter).where(
        Encounter.id == encounter_id, Encounter.finalized_at.is_(None)
    ).values(revision=Encounter.revision + 1))


def check_revision(encounter: Encounter, revision: int | None) -> None:
    if revision is not None and encounter.revision != revision:
        raise HTTPException(409, detail="This note has changed. Review the latest revision before continuing.")


def apply_encounter_update(
    session: Session,
    encounter_id: int,
    encounter_data: EncounterUpdate,
    *, revision: int | None = None,
) -> Encounter:
    """Keep an appointment-linked visit note on its original visit date."""
    encounter = lock_active_encounter(session, encounter_id)
    if encounter.finalized_at is not None:
        raise HTTPException(status_code=409, detail="Finalized visit notes cannot be edited.")

    if (
        encounter.appointment_id is not None
        and encounter_data.visit_date != encounter.visit_date
    ):
        raise HTTPException(
            status_code=409,
            detail="A visit note linked to an appointment cannot change its visit date.",
        )

    if encounter_data.visit_date != encounter.visit_date:
        linked_vital = session.scalar(
            select(EncounterVital.id).where(EncounterVital.encounter_id == encounter_id).limit(1)
        )
        if linked_vital is not None:
            raise HTTPException(
                status_code=409,
                detail="Remove linked vitals before changing the visit date.",
            )

    check_revision(encounter, revision)
    encounter.revision += 1
    for field, value in encounter_data.model_dump().items():
        setattr(encounter, field, value)
    return encounter


def finalize_encounter(
    session: Session, encounter_id: int, *, signer: UserAccount | None = None, revision: int | None = None
) -> Encounter:
    """Finalize an assessed and planned draft visit note."""
    encounter = lock_active_encounter(session, encounter_id)
    if encounter.finalized_at is not None:
        raise HTTPException(status_code=409, detail="Visit note is already finalized.")
    if not encounter.assessment or not encounter.plan:
        raise HTTPException(
            status_code=409,
            detail="Assessment and plan are required to finalize a visit note.",
        )

    check_revision(encounter, revision)
    encounter.revision += 1
    if signer is not None:
        encounter.signer_account_id = signer.id
        encounter.signer_name = signer.username
    encounter.finalized_at = datetime.now(timezone.utc)
    return encounter


def create_encounter_addendum(
    session: Session, encounter_id: int, addendum_data: EncounterAddendumCreate,
    *, author: UserAccount | None = None,
) -> EncounterAddendum:
    """Add a new entry without changing a finalized note's original content."""
    encounter = lock_active_encounter(session, encounter_id)
    if encounter.finalized_at is None:
        raise HTTPException(
            status_code=409, detail="Finalize the visit note before adding an addendum."
        )

    reference = str(addendum_data.reference) if addendum_data.reference else None
    if reference:
        existing = session.scalar(select(EncounterAddendum).where(
            EncounterAddendum.encounter_id == encounter_id,
            EncounterAddendum.reference == reference,
        ))
        if existing is not None:
            if existing.content == addendum_data.content and existing.author_account_id == (author.id if author else None):
                return existing
            raise HTTPException(409, "This addendum reference was used with different text.")

    addendum = EncounterAddendum(
        encounter_id=encounter_id, content=addendum_data.content, reference=reference,
        author_account_id=author.id if author else None,
        author_name=author.username if author else None,
    )
    session.add(addendum)
    session.flush()
    return addendum
