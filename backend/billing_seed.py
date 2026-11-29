"""Build fictional patient accounts from intake and the practice's signed encounters."""
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import insert, select

from backend.billing import money
from backend.models import (
    Appointment, AssistanceApplication, AssistanceMessage, BillingEntry, ClaimEvent, Encounter, FinancialDocument,
    InsuranceCoverage, InstallmentPlan, Patient, UserAccount,
)


DAY = timedelta(days=1)
PLANS = ("Piedmont Choice", "Blue Ridge Health Plan", "Catawba Community Health", "Foothills Preferred")


def register(session, patient, day, payer, has_visits):
    if payer:
        member = f"DEMO-{patient.id:07d}"
        session.add(InsuranceCoverage(patient_id=patient.id, payer=payer, member_id=member,
                    group_number=f"DEMO-PC-{patient.id % 12 + 1:02d}", relationship="self",
                    subscriber=f"{patient.first_name} {patient.last_name}", effective_on=day, revision=1))
        arrangement = f"Primary plan on file: {payer}. Member ID: {member}."
    else:
        arrangement = "Self-pay selected at registration. The practice applies its self-pay discount to office visits."
    body = f"Billing account opened on {day}. {arrangement}"
    if not has_visits:
        body += " Intake is complete. No services have been billed by this practice as of this registration."
    session.add(FinancialDocument(patient_id=patient.id, issued_on=day, shared_on=day,
                                  title="Billing account registration", body=body))


def visit_amounts(patient_id, reason, sequence, payer):
    """Illustrative fee schedule and benefits, in cents."""
    if reason == "Establish care":
        charge, allowed = 22400, 15350
    elif reason == "Preventive care review":
        charge, allowed = 19500, 13775
    elif "evaluation" in reason.lower():
        charge, allowed = 17800, 11950
    else:
        charge, allowed = 14500, 10500
    if not payer:
        discounted = charge * 60 // 100
        return charge, discounted, discounted
    if reason == "Preventive care review":
        share = 0
    elif patient_id == 1:
        share = 5500
    elif (patient_id + sequence) % 5 == 0:
        share = allowed // 4  # A plan with coinsurance on this visit.
    else:
        share = (1500, 2000, 2500, 3000, 3500)[patient_id % 5]
    return charge, allowed, share


def seed_claim(session, encounter_id, patient_id, ready, as_of, payer, charge, reviewer):
    if not reviewer or patient_id % 4 == 0:
        return
    details = [{"stage": "submitted", "payer": payer, "amount_cents": charge}]
    if patient_id % 4 in (2, 3) and ready + DAY <= as_of:
        details.append({"stage": "denied", "note": "Subscriber ID did not match the payer's enrollment record."})
    if len(details) == 2 and patient_id % 4 == 3 and ready + 2 * DAY <= as_of:
        details.append({"stage": "resubmitted", "note": "Verified the member ID against the coverage record and resubmitted."})
    for index, fields in enumerate(details):
        ref = str(uuid5(NAMESPACE_URL, f"demo/claims/{encounter_id}/{index}"))
        session.add(ClaimEvent(encounter_id=encounter_id, sequence=index + 1, stage=fields["stage"],
                    reference=ref, actor_id=reviewer, request={**fields, "revision": index, "reference": ref},
                    recorded_at=datetime.combine(ready + index * DAY, time(16, 0), timezone.utc)))


def seed_visit(session, entries, patient_id, visit, sequence, latest, payer, reviewer, as_of):
    encounter_id, service_date, reason, signed_at = visit
    ready = max(service_date, signed_at.date())
    adjudicated = ready + (5 + (patient_id + sequence) % 10) * DAY if payer else ready
    charge, allowed, share = visit_amounts(patient_id, reason, sequence, payer)

    if adjudicated > as_of:
        seed_claim(session, encounter_id, patient_id, ready, as_of, payer, charge, reviewer)
        session.add(FinancialDocument(patient_id=patient_id, issued_on=ready, shared_on=ready,
                    title="Insurance review in progress",
                    body=f"{payer} is reviewing the {service_date} visit for {reason}. "
                         "The patient portion has not been determined. No payment is requested for this visit yet."))
        return

    def post(kind, amount, description, day, suffix=""):
        if amount > 0 and day <= as_of:
            entries.append(dict(patient_id=patient_id, service_on=service_date, posted_on=day,
                                kind=kind, reference=f"demo-visit-{encounter_id}-{kind}{suffix}",
                                description=description[:200], amount_cents=amount))

    # A charge and its payer settlement enter the patient ledger together.
    post("charge", charge, f"Office visit · {reason}", adjudicated)
    post("adjustment", charge - allowed, "Contracted rate adjustment" if payer else "Self-pay discount", adjudicated)
    if payer:
        post("insurance", allowed - share, f"Health plan payment · {payer}", adjudicated)
        session.add(FinancialDocument(patient_id=patient_id, issued_on=adjudicated, shared_on=adjudicated,
                    title=f"Insurance benefit summary · {service_date}",
                    body=f"{payer} · Reference DEMO-{patient_id}-{encounter_id}\nService: {reason} on {service_date}.\n"
                         f"Billed: {money(charge)}. Allowed: {money(allowed)}. Plan paid: {money(allowed - share)}.\n"
                         f"Patient portion before payments or assistance: {money(share)}."))
    if not share:
        return

    if patient_id == 1 and latest:
        post("payment", 2000, f"Visit-day payment · {reason}", service_date)
        return

    # The most recent visit can retain a balance, a partial payment, or an assistance decision.
    if latest and patient_id % 13 == 0 and (as_of - adjudicated).days >= 15:
        submitted = adjudicated + 6 * DAY
        status = ("pending", "approved", "declined")[(patient_id // 13) % 3]
        decision_day = submitted + 7 * DAY if status != "pending" else None
        award = share - share // 3 if status == "approved" else 0
        note = {"approved": "Partial assistance applied to this office visit.",
                "declined": "The submitted household income exceeds the practice assistance threshold."}.get(status)
        session.add(AssistanceApplication(patient_id=patient_id, household_size=1 + patient_id % 4,
                    annual_income=61000 if status == "declined" else 20500 + patient_id % 9000,
                    note="I would like help with the remaining office visit charges.",
                    submitted_on=submitted if decision_day else max(submitted, as_of - (patient_id % 6) * DAY),
                    status=status, decided_on=decision_day, reviewed_by=reviewer if decision_day else None,
                    decision_note=note, award_cents=award))
        if status == "pending":
            session.add(FinancialDocument(patient_id=patient_id, issued_on=as_of, title="Assistance review worksheet",
                        body=f"Staff review pending for the {service_date} visit. Reconcile the balance with the submitted application before a decision.",
                        shared_on=None))
        if award:
            post("assistance", award, f"Assistance credit · {reason}", decision_day)
        return

    first_payment = adjudicated + (2 + (patient_id + sequence) % 12) * DAY
    if latest and patient_id % 6 == 0:
        return
    if (patient_id + sequence) % 4 == 0:
        installment = share // 2
        post("payment", installment, f"First installment · {reason}", first_payment, "-1")
        if not (latest and patient_id % 2 == 0):
            post("payment", share - installment, f"Final installment · {reason}", first_payment + 21 * DAY, "-2")
    else:
        post("payment", share, f"Office visit payment · {reason}", first_payment)


def seed_patient_accounts(session, as_of):
    visits = defaultdict(list)
    rows = session.execute(
        select(Encounter.patient_id, Encounter.id, Encounter.visit_date, Encounter.reason_for_visit, Encounter.finalized_at)
        .outerjoin(Appointment, Appointment.id == Encounter.appointment_id)
        .where(Encounter.finalized_at.is_not(None), Encounter.visit_date <= as_of,
               (Encounter.appointment_id.is_(None) | (Appointment.status == "completed")))
        .order_by(Encounter.patient_id, Encounter.visit_date, Encounter.id)
    )
    for patient_id, encounter_id, day, reason, signed_at in rows:
        if signed_at.date() <= as_of:
            visits[patient_id].append((encounter_id, day, reason, signed_at))
    reviewer = session.scalar(select(UserAccount.id).where(UserAccount.staff_role == "admin").order_by(UserAccount.id))
    entries = []
    for patient in session.scalars(select(Patient).order_by(Patient.id)):
        history = visits[patient.id]
        payer = PLANS[patient.id % len(PLANS)] if patient.id % 7 else None
        register(session, patient, history[0][1] if history else as_of, payer, bool(history))
        for sequence, visit in enumerate(history):
            seed_visit(session, entries, patient.id, visit, sequence, sequence == len(history) - 1, payer, reviewer, as_of)
    if entries:
        session.execute(insert(BillingEntry), entries)

    if reviewer:
        seed_followup_examples(session, reviewer, as_of)


def seed_followup_examples(session, reviewer, as_of):
    """Use existing open visit balances without creating new ledger activity."""
    from backend.receivables import open_charges
    open_apps = session.scalars(select(AssistanceApplication).where(AssistanceApplication.status == "pending")
                               .order_by(AssistanceApplication.id))
    for index, app in enumerate(open_apps):
        if index % 2 == 0:
            session.add(AssistanceMessage(application_id=app.id, sequence=1, operator_id=reviewer,
                        from_staff=True, body="Please confirm the number of people supported by the income listed.",
                        due_on=app.submitted_on + 7 * DAY, sent_on=min(app.submitted_on + DAY, as_of),
                        reference=str(uuid5(NAMESPACE_URL, f"demo/assistance/{app.id}"))))
    by_patient = defaultdict(list)
    rows = session.scalars(select(BillingEntry).where(BillingEntry.patient_id % 6 == 0)
                           .order_by(BillingEntry.posted_on, BillingEntry.id))
    for row in rows:
        by_patient[row.patient_id].append(row)
    for pid, rows in by_patient.items():
        charges, _ = open_charges(rows)
        if not charges:
            continue
        cid, (charge, due) = next(iter(charges.items()))
        if due >= 300 and pid % 4 == 0:
            session.add(InstallmentPlan(charge_id=cid, patient_id=pid, principal_cents=due, months=3,
                        first_due=max(charge.posted_on, as_of - 4 * DAY) + (7 if pid % 24 else 0) * DAY, operator_id=reviewer,
                        reference=str(uuid5(NAMESPACE_URL, f"demo/plan/{cid}"))))
