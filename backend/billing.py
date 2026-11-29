"""Patient accounts use posted integer-cent transactions. Payments remain separate from credits."""
from collections import defaultdict
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import AssistanceApplication, BillingEntry, FinancialDocument, InsuranceCoverage, Patient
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
    return entry.amount_cents if entry.kind == "charge" else -entry.amount_cents


def money(cents):
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100:,}.{abs(cents) % 100:02}"


ENTRY_LABELS = {"charge": "Charge", "payment": "Patient payment", "insurance": "Insurance payment",
                "adjustment": "Adjustment", "assistance": "Financial assistance"}


def account_activity(entries):
    balance = 0
    activity = []
    for entry in entries:
        change = signed(entry)
        balance += change
        activity.append({"id": entry.id, "type": ENTRY_LABELS[entry.kind], "description": entry.description,
                         "posted_on": entry.posted_on, "service_on": entry.service_on,
                         "change_cents": change, "balance_cents": balance})
    return activity[::-1]


def account_documents(entries):
    months, payments = defaultdict(list), defaultdict(list)
    docs = []
    for e in entries:
        months[e.posted_on.strftime("%Y-%m")].append(e)
        if e.kind == "payment":
            payments[e.posted_on.year].append(e)
            docs.append(dict(kind="Itemized receipt", id=e.id, day=e.posted_on, title=f"Payment receipt #{e.id}",
                             fields={"Service date": str(e.service_on), "Item paid": e.description,
                                     "Payment date": str(e.posted_on), "Patient payment": money(e.amount_cents)}))
    balance = 0
    for month, rows in months.items():
        fields = {"Opening balance": money(balance)}
        for e in rows:
            label = ENTRY_LABELS[e.kind]
            fields[f"{e.posted_on} · {label} #{e.id}"] = f"{e.description} (service {e.service_on}) · {money(signed(e))}"
            balance += signed(e)
        fields["Closing balance"] = money(balance)
        docs.append(dict(kind="Billing statement", id=int(month.replace("-", "")), day=rows[-1].posted_on,
                         title=f"Account statement · {month}", fields=fields))
    for year, rows in payments.items():
        fields = {f"{e.posted_on} · Receipt #{e.id}": f"{e.description} · {money(e.amount_cents)}" for e in rows}
        fields["Total patient payments"] = money(sum(e.amount_cents for e in rows))
        docs.append(dict(kind="Annual payment summary", id=year, day=rows[-1].posted_on,
                         title=f"{year} payment summary for tax records", fields=fields))
    return docs


def application_data(row):
    return {key: getattr(row, key) for key in ("id","submitted_on","household_size","annual_income","note",
                                                "status","decided_on","decision_note","award_cents")}


def account(session: Session, pid: int):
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
    return {"patient_name": f"{patient.first_name} {patient.last_name}", "patient_id": pid,
            "balance_cents": activity[0]["balance_cents"] if activity else None, "activity": activity,
            "insurance": CoverageForm.model_validate(coverage, from_attributes=True) if coverage else None,
            "documents": sorted(docs, key=lambda d: (d["day"], d["id"]), reverse=True),
            "applications": [application_data(row) for row in applications]}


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


def pending(session):
    rows = session.execute(select(AssistanceApplication, Patient).join(Patient, Patient.id == AssistanceApplication.patient_id)
                           .where(AssistanceApplication.status == "pending", Patient.archived_at.is_(None))
                           .order_by(AssistanceApplication.submitted_on, AssistanceApplication.id))
    return [{"id": a.id, "patient_id": p.id, "patient_name": f"{p.first_name} {p.last_name}",
             "submitted_on": a.submitted_on} for a, p in rows]


def decide(session, pid, application_id, data, actor):
    lock_active_patient(session, pid)
    row = session.scalar(select(AssistanceApplication).where(AssistanceApplication.patient_id == pid,
                                                             AssistanceApplication.id == application_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Application not found.")
    if row.status != "pending":
        raise HTTPException(409, "This application already has a decision.")
    balance = sum(map(signed, entries_for(session, pid)))
    if data.status == "approved":
        if not 0 < data.award_cents <= balance:
            raise HTTPException(422, "Enter an award greater than zero and no more than the current balance.")
        session.add(BillingEntry(patient_id=pid, kind="assistance", description="Financial assistance award",
                                 service_on=date.today(), posted_on=date.today(), amount_cents=data.award_cents,
                                 reference=f"assistance-{row.id}"))
    elif data.award_cents:
        raise HTTPException(422, "A declined application cannot include an award.")
    row.status, row.award_cents = data.status, data.award_cents
    row.decision_note, row.decided_on, row.reviewed_by = data.decision_note, date.today(), actor


def post_entry(session, pid, data):
    lock_active_patient(session, pid)
    values = data.model_dump(exclude={"reference"})
    ref = str(data.reference)
    existing = session.scalar(select(BillingEntry).where(BillingEntry.patient_id == pid, BillingEntry.reference == ref))
    if existing:
        if all(getattr(existing, k) == v for k, v in values.items()):
            return
        raise HTTPException(409, "This transaction reference was already used.")
    session.add(BillingEntry(patient_id=pid, posted_on=date.today(), reference=ref, **values))
