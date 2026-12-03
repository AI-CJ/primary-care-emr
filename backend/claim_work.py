"""Review signed visits and post an adjudicated simulated claim to its patient's ledger."""
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import String, cast, func, literal, select

from backend.billing import Form
from backend.models import Appointment, BillingEntry, ClaimEvent, Encounter, InsuranceCoverage, Patient, UserAccount
from backend.patient_lifecycle import lock_active_patient


class Action(Form):
    revision: int = Field(ge=0)
    reference: UUID


class Submission(Action):
    stage: Literal["submitted"]
    amount_cents: int = Field(gt=0, le=100000000)
    payer: str = Field(min_length=1, max_length=120)


class FollowUp(Action):
    stage: Literal["denied", "resubmitted"]
    note: str = Field(min_length=1, max_length=500)


class Remittance(Action):
    stage: Literal["settled"]
    payer_cents: int = Field(ge=0, le=100000000)
    adjustment_cents: int = Field(ge=0, le=100000000)
    note: str = Field(min_length=1, max_length=500)


ClaimAction = Annotated[Submission | FollowUp | Remittance, Field(discriminator="stage")]
NEXT = {"review": ("submitted",), "submitted": ("denied", "settled"),
        "denied": ("resubmitted",), "resubmitted": ("denied", "settled"), "settled": ()}


def signed_visits():
    return (select(Encounter).outerjoin(Appointment, Appointment.id == Encounter.appointment_id)
            .where(Encounter.finalized_at.is_not(None), Encounter.visit_date <= date.today(),
                   (Encounter.appointment_id.is_(None) | (Appointment.status == "completed"))))


def is_historical(visit, references):
    return (f"demo-visit-{visit.id}-charge" in references
            or f"seed-{visit.visit_date}-charge" in references)


def claim_summaries():
    historical = select(BillingEntry.id).where(
        BillingEntry.patient_id == Encounter.patient_id, BillingEntry.kind == "charge",
        BillingEntry.reference.in_([
            literal("demo-visit-") + cast(Encounter.id, String) + "-charge",
            literal("seed-") + cast(Encounter.visit_date, String) + "-charge",
        ]),
    ).exists()
    stage = (select(ClaimEvent.stage).where(ClaimEvent.encounter_id == Encounter.id)
             .order_by(ClaimEvent.sequence.desc()).limit(1).scalar_subquery())
    return (signed_visits().join(Patient, Patient.id == Encounter.patient_id)
            .outerjoin(InsuranceCoverage, InsuranceCoverage.patient_id == Patient.id)
            .where(Patient.archived_at.is_(None), ~historical)
            .with_only_columns(Encounter.id, Encounter.patient_id,
                               (Patient.first_name + " " + Patient.last_name).label("patient"),
                               Patient.date_of_birth, Encounter.visit_date.label("service_on"),
                               Encounter.reason_for_visit.label("reason"), InsuranceCoverage.payer,
                               func.coalesce(stage, "review").label("stage")).subquery())


def stage_counts(session, summaries):
    return dict(session.execute(select(summaries.c.stage, func.count())
                                .group_by(summaries.c.stage)).all())


def claim_page(session, stage, search, page):
    claims = claim_summaries()
    counts = stage_counts(session, claims)
    query = select(claims)
    if stage:
        query = query.where(claims.c.stage == stage)
    if search.strip():
        descriptor = claims.c.patient + " " + cast(claims.c.patient_id, String) + " " + claims.c.reason
        query = query.where(func.lower(descriptor).contains(search.strip().lower(), autoescape=True))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    page = min(page, max(0, (total - 1) // 8))
    rows = session.execute(query.order_by(claims.c.service_on, claims.c.id).offset(8 * page).limit(8)).mappings()
    return {"items": [dict(row) for row in rows], "counts": counts, "total": total, "page": page}


def claim_detail(session, encounter_id):
    claims = claim_summaries()
    row = session.execute(select(claims).where(claims.c.id == encounter_id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Claim not found.")
    events = session.execute(select(ClaimEvent, UserAccount.username)
                             .join(UserAccount, UserAccount.id == ClaimEvent.actor_id)
                             .where(ClaimEvent.encounter_id == encounter_id).order_by(ClaimEvent.sequence))
    return {**row, "history": [event_details(event, operator) for event, operator in events]}


def event_details(event, operator):
    return {**{key: value for key, value in event.request.items() if key not in ("revision", "reference")},
            "operator": operator, "at": event.recorded_at}


def worklist(session):
    events = {}
    for event, operator in session.execute(select(ClaimEvent, UserAccount.username)
            .join(UserAccount, UserAccount.id == ClaimEvent.actor_id).order_by(ClaimEvent.sequence)):
        events.setdefault(event.encounter_id, []).append(event_details(event, operator))
    historical = {}
    for pid, reference in session.execute(select(BillingEntry.patient_id, BillingEntry.reference)
                                         .where(BillingEntry.kind == "charge")):
        historical.setdefault(pid, set()).add(reference)
    query = (signed_visits().join(Patient, Patient.id == Encounter.patient_id)
             .outerjoin(InsuranceCoverage, InsuranceCoverage.patient_id == Patient.id)
             .add_columns(Patient.first_name, Patient.last_name, Patient.date_of_birth, InsuranceCoverage.payer)
             .where(Patient.archived_at.is_(None)).order_by(Encounter.visit_date, Encounter.id))
    items = []
    for visit, first, last, dob, payer in session.execute(query):
        if is_historical(visit, historical.get(visit.patient_id, ())):
            continue
        history = events.get(visit.id, [])
        items.append(dict(id=visit.id, patient=f"{first} {last}", date_of_birth=dob, patient_id=visit.patient_id,
                          service_on=visit.visit_date, reason=visit.reason_for_visit, payer=payer,
                          stage=history[-1]["stage"] if history else "review", history=history))
    return items


def record(session, encounter_id, data, operator):
    visit = session.scalar(signed_visits().where(Encounter.id == encounter_id))
    if visit is None:
        raise HTTPException(409, "A signed encounter with a completed visit is required.")
    lock_active_patient(session, visit.patient_id)
    history = list(session.scalars(select(ClaimEvent).where(ClaimEvent.encounter_id == encounter_id)
                                   .order_by(ClaimEvent.sequence)))
    request = data.model_dump(mode="json")
    for event in history:
        if event.reference == str(data.reference):
            if event.request == request and event.actor_id == operator:
                return
            raise HTTPException(409, "This request reference has already been used.")
    stage = history[-1].stage if history else "review"
    if len(history) != data.revision or data.stage not in NEXT[stage]:
        raise HTTPException(409, "The claim has changed. Refresh and review its history.")
    if not history:
        refs = session.scalars(select(BillingEntry.reference).where(
            BillingEntry.patient_id == visit.patient_id, BillingEntry.kind == "charge"))
        if is_historical(visit, set(refs)):
            raise HTTPException(409, "This encounter already has a posted charge.")
    if isinstance(data, Remittance):
        submitted = history[0].request
        amount = submitted["amount_cents"]
        if data.payer_cents + data.adjustment_cents > amount:
            raise HTTPException(422, "Payer payment and adjustment exceed the reviewed charge.")
        charge_id = None
        for kind, cents, label in (("charge", amount, visit.reason_for_visit),
                                   ("adjustment", data.adjustment_cents, "Contractual adjustment"),
                                   ("insurance", data.payer_cents, submitted["payer"] + " payment")):
            if cents:
                entry = BillingEntry(patient_id=visit.patient_id, kind=kind, amount_cents=cents,
                    posted_by=operator, target_charge_id=charge_id,
                    service_on=visit.visit_date, posted_on=date.today(), description=label[:200],
                    reference=f"claim-{visit.id}-{kind}")
                session.add(entry)
                if kind == "charge":
                    session.flush()
                    charge_id = entry.id
    session.add(ClaimEvent(encounter_id=visit.id, sequence=data.revision + 1, stage=data.stage,
                           reference=str(data.reference), request=request, actor_id=operator,
                           recorded_at=datetime.now(timezone.utc)))
