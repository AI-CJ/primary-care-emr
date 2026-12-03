"""Small, current work-queue summaries without loading clinical records."""
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.correspondence import unanswered_count
from backend.record_intake import awaiting_review
from backend.models import (
    AppointmentChangeRequest, CareGoal, Encounter, FollowUpTask,
    LabOrder, LabResult, LabVisit, Patient, Referral, SubmittedRecord,
)


class WorkQueueCounts(BaseModel):
    messages: int = Field(ge=0)
    records: int = Field(ge=0)
    requests: int = Field(ge=0)
    results: int = Field(ge=0)
    followups: int = Field(ge=0)
    checkout: int = Field(ge=0)
    referrals: int = Field(ge=0)
    goals: int = Field(ge=0)


class CheckoutPatient(BaseModel):
    name: str
    date_of_birth: date


class FrontDeskCounts(WorkQueueCounts):
    checkout_patients: list[CheckoutPatient]
    checkout_names: list[str]


def read_work_queue_counts(session: Session, *, role: str = "clinician", front_desk: bool = False) -> WorkQueueCounts:
    """Use the worklists' status/archive rules in one aggregate SQL statement.

    Appointment requests are counted beyond the worklist's 100-row page. No
    chart fields or ORM collections are loaded, and no counts are cached.
    """
    active_chart = Patient.archived_at.is_(None)
    # A ready visit has at least one collected specimen and no outstanding draw.
    collected = select(LabOrder.id).where(
        LabOrder.lab_visit_id == LabVisit.id, LabOrder.specimen_collected_on.is_not(None)
    ).exists()
    outstanding_draw = select(LabOrder.id).join(Encounter).where(
        Encounter.patient_id == LabVisit.patient_id, Encounter.visit_date <= date.today(),
        LabOrder.status == "ordered", LabOrder.lab_visit_id.is_(None),
    ).exists()
    ready_visits = select(LabVisit.id).join(Patient, Patient.id == LabVisit.patient_id).where(
        LabVisit.checked_out_at.is_(None), active_chart, collected, ~outstanding_draw)
    queries = {
        "messages": unanswered_count(role),
        "records": awaiting_review().with_only_columns(func.count(SubmittedRecord.id)),
        "checkout": ready_visits.with_only_columns(func.count(LabVisit.id)),
        "requests": select(func.count(AppointmentChangeRequest.id))
        .join(Patient, Patient.id == AppointmentChangeRequest.patient_id)
        .where(AppointmentChangeRequest.status == "pending", active_chart),
        "results": select(func.count(LabOrder.id))
        .join(LabResult, LabResult.lab_order_id == LabOrder.id)
        .join(Encounter, Encounter.id == LabOrder.encounter_id)
        .join(Patient, Patient.id == Encounter.patient_id)
        .where(LabOrder.status == "resulted", LabResult.released_at.is_(None),
               Encounter.finalized_at.is_not(None), active_chart),
        "followups": select(func.count(FollowUpTask.id))
        .join(Patient, Patient.id == FollowUpTask.patient_id)
        .where(FollowUpTask.status == "open", active_chart),
        "referrals": select(func.count(Referral.id))
        .join(Encounter, Encounter.id == Referral.encounter_id)
        .join(Patient, Patient.id == Encounter.patient_id)
        .where(Referral.status == "requested", active_chart),
        "goals": select(func.count(CareGoal.id))
        .join(Patient, Patient.id == CareGoal.patient_id)
        .where(CareGoal.status == "active", active_chart),
    }
    if front_desk:
        name = func.coalesce(func.nullif(Patient.preferred_name, ""), Patient.first_name) + " " + Patient.last_name
        names = ready_visits.with_only_columns(name).order_by(LabVisit.checked_in_at, name, Patient.id)
        for index in range(2):
            slot = names.limit(1).offset(index)
            queries[f"name_{index}"] = slot
            queries[f"dob_{index}"] = slot.with_only_columns(Patient.date_of_birth)
    row = session.execute(select(*(
        query.scalar_subquery().label(name) for name, query in queries.items()
    ))).mappings().one()
    if front_desk:
        patients = [CheckoutPatient(name=row[f"name_{i}"], date_of_birth=row[f"dob_{i}"])
                    for i in range(2) if row[f"name_{i}"] is not None]
        return FrontDeskCounts(**{key: row[key] for key in WorkQueueCounts.model_fields},
                               checkout_patients=patients, checkout_names=[p.name for p in patients])
    return WorkQueueCounts.model_validate(dict(row))
