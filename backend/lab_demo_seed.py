"""Open two visits with collected specimens in a freshly seeded demo practice."""
from datetime import date
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.lab_desk import check_in, collect
from backend.models import Encounter, LabOrder, UserAccount


def seed_lab_checkouts(session: Session, *, reference_ids: list[int]) -> None:
    # Leave the hand-authored reference charts available for the arrival workflow.
    today = date.today()
    open_orders = select(Encounter.patient_id, LabOrder.id, LabOrder.due_on).join(LabOrder).where(
        Encounter.patient_id.not_in(reference_ids), Encounter.finalized_at.is_not(None),
        Encounter.visit_date <= today, LabOrder.status == "ordered", LabOrder.lab_visit_id.is_(None),
    ).subquery()
    # Pick recently due draws. A patient with a future draw stays available for that later visit.
    last_due = func.max(open_orders.c.due_on)
    candidates = (select(open_orders.c.patient_id).group_by(open_orders.c.patient_id)
                  .having(last_due <= today).order_by(last_due.desc(), open_orders.c.patient_id).limit(2))
    orders = (select(open_orders.c.patient_id, open_orders.c.id)
              .where(open_orders.c.patient_id.in_(candidates)).order_by(open_orders.c.patient_id, open_orders.c.id))
    by_patient: dict[int, list[int]] = {}
    for patient_id, order_id in session.execute(orders):
        by_patient.setdefault(patient_id, []).append(order_id)
    if len(by_patient) != 2:
        raise ValueError("The demo checkout queue requires two patients with open lab orders.")

    actor = session.scalar(select(UserAccount).where(UserAccount.staff_role == "phlebotomist")
                           .order_by(UserAccount.id).limit(1))
    if actor is None:
        # Local seed runs can precede creation of any staff login.
        actor = UserAccount(username="seed.draw." + uuid4().hex, password_hash="!",
                            account_type="staff", staff_role="phlebotomist", is_active=False)
        session.add(actor)
        session.flush()
    for patient_id, order_ids in by_patient.items():
        visit_id = check_in(session, patient_id, actor.id)
        for order_id in order_ids:
            collect(session, visit_id, order_id, actor.id)
