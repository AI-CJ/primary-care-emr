"""In-office phlebotomy visits. The patient row serializes arrival, draw and departure."""
from datetime import date, datetime, timezone

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.encounters import bump_draft_revision
from backend.models import Encounter, LabOrder, LabVisit, Patient
from backend.patient_lifecycle import lock_active_patient


class DrawRequest(BaseModel):
    order_id: int
    test: str
    priority: str
    due_on: date | None
    collected_on: date | None


class DeskPatient(BaseModel):
    patient_id: int
    name: str
    birth_date: date
    visit_id: int | None
    checked_in_at: datetime | None
    orders: list[DrawRequest]


def desk_queue(session: Session) -> list[DeskPatient]:
    active = {p.patient_id: p for p in session.scalars(select(LabVisit).where(LabVisit.checked_out_at.is_(None)))}
    rows = session.execute(select(Patient, LabOrder).join(Encounter, Encounter.patient_id == Patient.id)
        .join(LabOrder, LabOrder.encounter_id == Encounter.id)
        .where(Patient.archived_at.is_(None), Encounter.visit_date <= date.today(),
               ((LabOrder.status == "ordered") & LabOrder.lab_visit_id.is_(None)) |
               LabOrder.lab_visit_id.in_([v.id for v in active.values()]))
        .order_by(Patient.last_name, Patient.first_name, LabOrder.due_on.asc().nulls_last(), LabOrder.id))
    patients = {}

    def entry(p):
        visit = active.get(p.id)
        return DeskPatient(patient_id=p.id, name=f"{p.preferred_name or p.first_name} {p.last_name}",
                           birth_date=p.date_of_birth, visit_id=visit.id if visit else None,
                           checked_in_at=visit.checked_in_at if visit else None, orders=[])

    for p, order in rows:
        if p.id not in patients:
            patients[p.id] = entry(p)
        patients[p.id].orders.append(DrawRequest(order_id=order.id, test=order.test_name, priority=order.priority,
            due_on=order.due_on, collected_on=order.specimen_collected_on))
    missing = active.keys() - patients.keys()
    if missing:
        for p in session.scalars(select(Patient).where(Patient.id.in_(missing))):
            patients[p.id] = entry(p)
    return sorted(patients.values(), key=lambda p: (p.visit_id is None,
                  p.checked_in_at.isoformat() if p.checked_in_at else "", p.name, p.patient_id))


def check_in(session: Session, patient_id: int, actor: int):
    lock_active_patient(session, patient_id)
    visit = session.scalar(select(LabVisit).where(LabVisit.patient_id == patient_id, LabVisit.checked_out_at.is_(None)))
    if visit:
        return visit.id
    eligible = session.scalar(select(LabOrder.id).join(Encounter).where(Encounter.patient_id == patient_id,
        Encounter.visit_date <= date.today(), LabOrder.status == "ordered", LabOrder.lab_visit_id.is_(None)).limit(1))
    if eligible is None:
        raise HTTPException(409, detail="No outstanding requests available for collection.")
    visit = LabVisit(patient_id=patient_id, checked_in_at=datetime.now(timezone.utc), checked_in_by=actor)
    session.add(visit)
    session.flush()
    return visit.id


def locked_visit(session, visit_id):
    pid = session.scalar(select(LabVisit.patient_id).where(LabVisit.id == visit_id))
    if pid is None:
        raise HTTPException(404, detail="Lab visit not found.")
    lock_active_patient(session, pid)
    return session.scalar(select(LabVisit).where(LabVisit.id == visit_id).with_for_update())


def collect(session: Session, visit_id: int, order_id: int, actor: int):
    visit = locked_visit(session, visit_id)
    order = session.scalar(select(LabOrder).join(Encounter).where(LabOrder.id == order_id,
        Encounter.patient_id == visit.patient_id, Encounter.visit_date <= date.today()).with_for_update(of=LabOrder))
    if order is None:
        raise HTTPException(404, detail="Request not found for this patient.")
    if order.lab_visit_id == visit.id:
        return
    if visit.checked_out_at or order.status != "ordered" or order.lab_visit_id is not None:
        raise HTTPException(409, detail="This visit or request is no longer available for collection.")
    bump_draft_revision(session, order.encounter_id)
    order.specimen_collected_on = date.today()
    order.collected_by = actor
    order.lab_visit_id = visit.id


def check_out(session: Session, visit_id: int, actor: int):
    visit = locked_visit(session, visit_id)
    if not visit.checked_out_at:
        visit.checked_out_at = datetime.now(timezone.utc)
        visit.checked_out_by = actor
