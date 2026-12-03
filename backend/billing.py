"""Patient accounts use posted integer-cent transactions. Payments remain separate from credits."""
from calendar import monthrange
from collections import defaultdict
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import AssistanceApplication, AssistanceMessage, BillingEntry, FinancialDocument, InsuranceCoverage, InstallmentPlan, Patient, UserAccount
from backend.receivables import allocate_charges, open_charges
from backend.patient_lifecycle import lock_active_patient


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CoverageForm(Form):
    payer: str = Field(min_length=1, max_length=120)
    member_id: str = Field(min_length=1, max_length=80)
    group_number: str = Field(default="", max_length=80)
    subscriber: str = Field(min_length=1, max_length=120)
    relationship: Literal["self", "spouse", "dependent", "other"]
    effective_on: date
    revision: int = Field(ge=0)

    @field_validator("effective_on")
    @classmethod
    def current_policy(cls, value):
        if value > date.today():
            raise ValueError("Enter the effective date of your current coverage.")
        return value


class AssistanceForm(Form):
    household_size: int = Field(ge=1, le=100)
    annual_income: int = Field(ge=0, le=100000000)
    note: str = Field(default="", max_length=1000)


class Decision(Form):
    status: Literal["approved", "declined"]
    decision_note: str = Field(min_length=1, max_length=500)
    award_cents: int = Field(ge=0, le=100000000)


class EntryForm(Form):
    kind: Literal["charge", "insurance", "adjustment", "payment"]
    description: str = Field(min_length=1, max_length=200)
    service_on: date
    amount_cents: int = Field(gt=0, le=100000000)
    reference: UUID
    target_charge_id: int | None = Field(default=None, gt=0)

    @field_validator("service_on")
    @classmethod
    def service_in_past(cls, value):
        if value > date.today():
            raise ValueError("Service date cannot be in the future.")
        return value


def entries_for(session, pid):
    return list(session.scalars(select(BillingEntry).where(BillingEntry.patient_id == pid)
                               .order_by(BillingEntry.posted_on, BillingEntry.id)))


def signed(entry):
    amount = -entry.amount_cents if entry.reversal_of is not None else entry.amount_cents
    return amount if entry.kind == "charge" else -amount


def money(cents):
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100:,}.{abs(cents) % 100:02}"


ENTRY_LABELS = {"charge": "Charge", "payment": "Patient payment", "insurance": "Insurance payment",
                "adjustment": "Adjustment", "assistance": "Financial assistance"}


def entry_label(entry):
    return ENTRY_LABELS[entry.kind] + (" reversal" if entry.reversal_of else "")


def account_activity(entries):
    balance = 0
    activity = []
    for entry in entries:
        change = signed(entry)
        balance += change
        activity.append({"id": entry.id, "type": entry_label(entry), "description": entry.description,
                         "posted_on": entry.posted_on, "service_on": entry.service_on,
                         "target_charge_id": entry.target_charge_id, "reversal_of": entry.reversal_of, "change_cents": change, "balance_cents": balance})
    return activity[::-1]


def account_documents(entries):
    months, payments = defaultdict(list), defaultdict(list)
    docs = []
    by_id = {e.id: e for e in entries}
    corrections = {e.reversal_of: e for e in entries if e.reversal_of}
    for e in entries:
        months[e.posted_on.strftime("%Y-%m")].append(e)
        if e.kind == "payment":
            original = by_id[e.reversal_of] if e.reversal_of else e
            payments[original.posted_on.year].append(e)
            docs.append(dict(kind="Itemized receipt", id=e.id, day=e.posted_on, title=f"{'Reversal' if e.reversal_of else 'Payment'} receipt #{e.id}",
                             fields={"Service date": str(e.service_on), "Item paid": e.description,
                                     "Payment date": str(e.posted_on), "Patient payment": money(-signed(e))}))
            if e.id in corrections:
                correction = corrections[e.id]
                docs[-1]["fields"]["Correction"] = f"Reversed on {correction.posted_on} by posting #{correction.id}."
    balance = 0
    for month, rows in months.items():
        fields = {"Opening balance": money(balance)}
        for e in rows:
            label = entry_label(e)
            fields[f"{e.posted_on} · {label} #{e.id}"] = f"{e.description} (service {e.service_on}) · {money(signed(e))}"
            balance += signed(e)
        fields["Closing balance"] = money(balance)
        docs.append(dict(kind="Billing statement", id=int(month.replace("-", "")), day=rows[-1].posted_on,
                         title=f"Account statement · {month}", fields=fields))
    for year, rows in payments.items():
        fields = {f"{e.posted_on} · Receipt #{e.id}": f"{e.description} · {money(-signed(e))}" for e in rows}
        fields["Total patient payments"] = money(sum(-signed(e) for e in rows))
        docs.append(dict(kind="Annual payment summary", id=year, day=max(e.posted_on for e in rows if not e.reversal_of),
                         title=f"{year} payment summary for tax records", fields=fields))
    return docs


def application_data(row):
    return {key: getattr(row, key) for key in ("id","submitted_on","household_size","annual_income","note",
                                                "status","decided_on","decision_note","award_cents")}


def account(session: Session, pid: int, *, staff=False):
    patient = session.get(Patient, pid)
    if patient is None:
        raise HTTPException(404, "Patient not found.")
    entries = entries_for(session, pid)
    coverage = session.get(InsuranceCoverage, pid)
    activity = account_activity(entries)
    docs = account_documents(entries)
    for d in session.scalars(select(FinancialDocument).where(FinancialDocument.patient_id == pid,
                                                             FinancialDocument.shared_on <= date.today())):
        docs.append(dict(kind="Shared document", id=d.id, day=d.issued_on, title=d.title, fields={"Details": d.body}))
    applications = session.scalars(select(AssistanceApplication).where(AssistanceApplication.patient_id == pid)
                                  .order_by(AssistanceApplication.id.desc()))
    allocations, unapplied = allocate_charges(entries)
    charges = {item.entry.id: (item.entry, item.due) for item in allocations if item.due}
    costs = [
        dict(id=item.entry.id, service_on=item.entry.service_on, description=item.entry.description,
             billed_cents=item.entry.amount_cents, due_cents=item.due, applied=dict(item.applied))
        for item in allocations
    ]
    plans = session.scalars(select(InstallmentPlan).where(InstallmentPlan.patient_id == pid).order_by(InstallmentPlan.id))
    plan_rows = [schedule(plan, charges.get(plan.charge_id, (None, 0))[1]) for plan in plans]
    extra = {}
    if staff:
        operators = dict(session.execute(select(UserAccount.id, UserAccount.username)
                         .where(UserAccount.id.in_({e.posted_by for e in entries if e.posted_by}))).all())
        reversed_ids = {e.reversal_of for e in entries if e.reversal_of}
        for item, entry in zip(activity, reversed(entries)):
            item.update(operator=operators.get(entry.posted_by), can_reverse=entry.kind in ("payment", "insurance", "adjustment")
                        and entry.id not in reversed_ids and entry.reversal_of is None)
        extra["charges"] = [dict(id=cid, description=e.description, service_on=e.service_on, due_cents=due)
                            for cid, (e, due) in charges.items()]
    messages = defaultdict(list)
    correspondence = select(AssistanceMessage, UserAccount.username).join(UserAccount, UserAccount.id == AssistanceMessage.operator_id).join(
        AssistanceApplication, AssistanceApplication.id == AssistanceMessage.application_id).where(
        AssistanceApplication.patient_id == pid).order_by(AssistanceMessage.sequence)
    for message, username in session.execute(correspondence):
        messages[message.application_id].append({"from_staff": message.from_staff, "body": message.body,
            "sent_on": message.sent_on, "due_on": message.due_on, **({"operator": username} if staff else {})})
    return {**extra, "charge_costs": costs, "unapplied_credit_cents": unapplied, "plans": plan_rows, "patient_name": f"{patient.first_name} {patient.last_name}", "patient_id": pid,
            "date_of_birth": patient.date_of_birth, "balance_cents": activity[0]["balance_cents"] if activity else None, "activity": activity,
            "insurance": CoverageForm.model_validate(coverage, from_attributes=True) if coverage else None,
            "documents": sorted(docs, key=lambda d: (d["day"], d["id"]), reverse=True),
            "applications": [{**application_data(row), "messages": messages[row.id]} for row in applications]}


def save_coverage(session, pid, data):
    lock_active_patient(session, pid)
    row = session.get(InsuranceCoverage, pid)
    if data.revision != (row.revision if row else 0):
        raise HTTPException(409, "Coverage was updated. Refresh billing before editing again.")
    if row is None:
        row = InsuranceCoverage(patient_id=pid)
        session.add(row)
    for key, value in data.model_dump(exclude={"revision"}).items():
        setattr(row, key, value)
    row.revision = data.revision + 1


def apply(session, pid, data):
    lock_active_patient(session, pid)
    existing = session.scalar(select(AssistanceApplication.id).where(AssistanceApplication.patient_id == pid,
                                                                     AssistanceApplication.status == "pending"))
    if existing:
        raise HTTPException(409, "An application is already awaiting review.")
    session.add(AssistanceApplication(patient_id=pid, **data.model_dump(), submitted_on=date.today(),
                                      status="pending", award_cents=0))


def pending(session, *, offset=0, limit=None):
    rows = list(session.execute(select(AssistanceApplication, Patient).join(Patient, Patient.id == AssistanceApplication.patient_id)
                           .where(AssistanceApplication.status == "pending", Patient.archived_at.is_(None))
                           .order_by(AssistanceApplication.submitted_on, AssistanceApplication.id).offset(offset).limit(limit)))
    latest = {}
    for message in session.scalars(select(AssistanceMessage).join(AssistanceApplication)
                                .where(AssistanceMessage.application_id.in_([application.id for application, _ in rows])).order_by(AssistanceMessage.sequence)):
        latest[message.application_id] = message
    return [{"id": a.id, "follow_up": ("Awaiting patient reply" if latest[a.id].from_staff else "Patient replied")
                if a.id in latest else "New application",
             "due_on": latest[a.id].due_on if a.id in latest else None, "patient_id": p.id, "date_of_birth": p.date_of_birth, "patient_name": f"{p.first_name} {p.last_name}",
             "submitted_on": a.submitted_on} for a, p in rows]


def decide(session, pid, application_id, data, actor):
    lock_active_patient(session, pid)
    row = session.scalar(select(AssistanceApplication).where(AssistanceApplication.patient_id == pid,
                                                             AssistanceApplication.id == application_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Application not found.")
    if row.status != "pending":
        raise HTTPException(409, "This application already has a decision.")
    entries = entries_for(session, pid)
    balance = sum(map(signed, entries))
    if data.status == "approved":
        if not 0 < data.award_cents <= balance:
            raise HTTPException(422, "Enter an award greater than zero and no more than the current balance.")
        remaining = data.award_cents
        charges, _ = open_charges(entries)
        for cid, (charge, due) in charges.items():
            applied = min(due, remaining)
            session.add(BillingEntry(patient_id=pid, kind="assistance", description="Financial assistance award",
                        posted_by=actor, service_on=charge.service_on, posted_on=date.today(), amount_cents=applied,
                        target_charge_id=cid, reference=f"assistance-{row.id}-{cid}"))
            remaining -= applied
            if remaining == 0:
                break
    elif data.award_cents:
        raise HTTPException(422, "A declined application cannot include an award.")
    row.status, row.award_cents = data.status, data.award_cents
    row.decision_note, row.decided_on, row.reviewed_by = data.decision_note, date.today(), actor


def post_entry(session, pid, data, actor=None):
    lock_active_patient(session, pid)
    values = data.model_dump(exclude={"reference"})
    ref = str(data.reference)
    existing = session.scalar(select(BillingEntry).where(BillingEntry.patient_id == pid, BillingEntry.reference == ref))
    if existing:
        if existing.posted_by == actor and all(getattr(existing, k) == v for k, v in values.items()):
            return
        raise HTTPException(409, "This transaction reference was already used.")
    if data.target_charge_id is not None:
        charges, _ = open_charges(entries_for(session, pid))
        target = charges.get(data.target_charge_id)
        if (data.kind == "charge" or not target or target[0].service_on != data.service_on
                or data.amount_cents > target[1]):
            raise HTTPException(409, "Choose an open charge and an amount within its remaining balance.")
    session.add(BillingEntry(patient_id=pid, posted_on=date.today(), posted_by=actor, reference=ref, **values))


class Reversal(Form):
    reason: str = Field(min_length=1, max_length=150)
    reference: UUID


def reverse_payment(session, pid, entry_id, data, actor):
    lock_active_patient(session, pid)
    original = session.get(BillingEntry, entry_id)
    if original is None or original.patient_id != pid:
        raise HTTPException(404, "Posting not found.")
    if original.kind not in ("payment", "adjustment", "insurance") or original.reversal_of:
        raise HTTPException(422, "Choose an original payment or adjustment.")
    label = f"Reversal of #{entry_id}: {data.reason}"
    ref = str(data.reference)
    existing = session.scalar(select(BillingEntry).where(BillingEntry.patient_id == pid,
        (BillingEntry.reference == ref) | (BillingEntry.reversal_of == entry_id)))
    if existing:
        if (existing.reference == ref and existing.reversal_of == entry_id and existing.posted_by == actor
                and existing.description == label):
            return
        raise HTTPException(409, "This posting has already been corrected or the request reference was used.")
    session.add(BillingEntry(patient_id=pid, posted_by=actor, reference=ref, reversal_of=original.id,
                kind=original.kind, description=label, service_on=original.service_on, posted_on=date.today(),
                amount_cents=original.amount_cents, target_charge_id=original.target_charge_id))


class PlanForm(Form):
    charge_id: int = Field(gt=0)
    months: int = Field(ge=2, le=24)
    first_due: date
    principal_cents: int = Field(gt=0)
    reference: UUID


def create_plan(session, pid, data, actor):
    lock_active_patient(session, pid)
    existing = session.scalar(select(InstallmentPlan).where(InstallmentPlan.charge_id == data.charge_id))
    if existing:
        if (existing.patient_id == pid and existing.operator_id == actor and existing.reference == str(data.reference)
                and all(getattr(existing, k) == v for k, v in data.model_dump(exclude={"reference"}).items())):
            return
        raise HTTPException(409, "The selected charge already has a plan.")
    charges, _ = open_charges(entries_for(session, pid))
    due = charges.get(data.charge_id, (None, 0))[1]
    if data.principal_cents != due or due < data.months or not date.today() <= data.first_due <= date(9997, 12, 31):
        raise HTTPException(422, "Review the open amount, installment count and first due date.")
    session.add(InstallmentPlan(patient_id=pid, operator_id=actor, reference=str(data.reference),
                                **data.model_dump(exclude={"reference"})))


def schedule(plan, outstanding):
    remaining = min(outstanding, plan.principal_cents)
    covered = plan.principal_cents - remaining
    parts = []
    regular, extra = divmod(plan.principal_cents, plan.months)
    for offset in range(plan.months):
        year, month = divmod(plan.first_due.month - 1 + offset, 12)
        year += plan.first_due.year
        month += 1
        day = min(plan.first_due.day, monthrange(year, month)[1])
        amount = regular + int(offset < extra)
        applied = min(covered, amount)
        covered -= applied
        parts.append(dict(due_on=date(year, month, day), amount_cents=amount, remaining_cents=amount-applied))
    return dict(charge_id=plan.charge_id, principal_cents=plan.principal_cents, remaining_cents=remaining, installments=parts)


class AssistanceNote(Form):
    application_id: int = Field(gt=0)
    revision: int = Field(ge=0)
    body: str = Field(min_length=1, max_length=500)
    due_on: date | None = None
    reference: UUID


def send_assistance_note(session, pid, data, actor, from_staff):
    lock_active_patient(session, pid)
    application = session.get(AssistanceApplication, data.application_id)
    if not application or application.patient_id != pid:
        raise HTTPException(404, "Application not found.")
    history = list(session.scalars(select(AssistanceMessage).where(
        AssistanceMessage.application_id == application.id).order_by(AssistanceMessage.sequence)))
    for item in history:
        if item.reference == str(data.reference):
            if (item.sequence == data.revision + 1 and item.operator_id == actor and item.body == data.body
                    and item.due_on == data.due_on and item.from_staff == from_staff):
                return
            raise HTTPException(409, "This follow-up reference was already used.")
    if application.status != "pending" or data.revision != len(history):
        raise HTTPException(409, "Refresh the application to review its current status.")
    if from_staff:
        if data.due_on is None or data.due_on < date.today():
            raise HTTPException(422, "Select today or later for the reply date.")
    elif data.due_on or not history or not history[-1].from_staff:
        raise HTTPException(409, "There is no open information request.")
    session.add(AssistanceMessage(application_id=application.id, sequence=len(history)+1,
        reference=str(data.reference), operator_id=actor, from_staff=from_staff, body=data.body,
        sent_on=date.today(), due_on=data.due_on))
