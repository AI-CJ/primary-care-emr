"""Receivables and posting-period reconciliation for the practice billing workspace."""
from collections import defaultdict
from datetime import date
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import case, func, select

from backend.billing import ENTRY_LABELS
from backend.models import AssistanceApplication, BillingEntry, Patient
from backend.patient_search import match_patients
from backend.receivables import open_charges


AccountFilter = Literal["owed", "all", "credit", "settled", "unposted", "0-30", "31-60", "61-90", "91+"]
AgingWindow = Literal["all", "0-30", "31-60", "61-90", "91+"]
AccountSort = Literal["name", "balance", "oldest", "0-30", "31-60", "61-90", "91+"]
SortDirection = Literal["asc", "desc"]
ChartFilter = Literal["all", "active", "archived"]
BUCKETS = ("0-30", "31-60", "61-90", "91+")


def age_bucket(days):
    for upper, label in zip((30, 60, 90), BUCKETS):
        if days <= upper:
            return label
    return BUCKETS[-1]


def age_balance(entries, through):
    charges, credit = open_charges(entries)
    buckets = dict.fromkeys(BUCKETS, 0)
    oldest = None
    for charge, due in charges.values():
        oldest = oldest or charge.posted_on
        buckets[age_bucket((through - charge.posted_on).days)] += due
    return {"balance_cents": sum(buckets.values()) - credit, "buckets": buckets, "oldest_posted_on": oldest}


def posting_query():
    return select(BillingEntry.id, BillingEntry.patient_id, BillingEntry.service_on, BillingEntry.posted_on,
                  BillingEntry.kind, BillingEntry.amount_cents, BillingEntry.reversal_of, BillingEntry.target_charge_id)


def account_worklist(session, search, show, page, through, *, age="all", charts="all", sort="name", direction="asc"):
    if through > date.today():
        raise HTTPException(422, "Choose today or an earlier aging date.")
    patients = select(Patient.id, Patient.first_name, Patient.last_name, Patient.date_of_birth, Patient.archived_at)
    if charts == "active":
        patients = patients.where(Patient.archived_at.is_(None))
    elif charts == "archived":
        patients = patients.where(Patient.archived_at.is_not(None))
    search = search.strip()
    patients = match_patients(patients, search, (Patient.first_name, Patient.last_name))
    postings = posting_query().where(BillingEntry.posted_on <= through)
    if search or charts != "all":
        postings = postings.where(BillingEntry.patient_id.in_(patients.with_only_columns(Patient.id)))
    by_patient = defaultdict(list)
    for row in session.execute(postings.order_by(BillingEntry.patient_id, BillingEntry.posted_on, BillingEntry.id)):
        by_patient[row.patient_id].append(row)
    accounts = []
    # This is also the stable tie order for all financial columns.
    last, first = func.lower(Patient.last_name), func.lower(Patient.first_name)
    if sort == "name" and direction == "desc":
        last, first = last.desc(), first.desc()
    for patient in session.execute(patients.order_by(last, first, Patient.id)):
        entries = by_patient.get(patient.id, [])
        aging = age_balance(entries, through)
        balance = aging["balance_cents"]
        if (show == "owed" and balance <= 0) or (show == "credit" and balance >= 0):
            continue
        if (show == "settled" and (not entries or balance != 0)) or (show == "unposted" and entries):
            continue
        if age != "all" and not aging["buckets"][age]:
            continue
        if show in BUCKETS and not aging["buckets"][show]:
            continue
        accounts.append({**aging, "patient_id": patient.id, "patient_name": f"{patient.first_name} {patient.last_name}",
                         "date_of_birth": patient.date_of_birth, "filing_name": f"{patient.last_name}, {patient.first_name}",
                         "archived": patient.archived_at is not None, "has_activity": bool(entries)})
    sign = 1 if direction == "asc" else -1
    if sort == "oldest":
        def charge_date_key(row):
            posted = row["oldest_posted_on"]
            return (posted is None, sign * posted.toordinal() if posted else 0)
        accounts.sort(key=charge_date_key)
    elif sort == "balance":
        accounts.sort(key=lambda row: (not row["has_activity"], sign * row["balance_cents"]))
    elif sort in BUCKETS:
        accounts.sort(key=lambda row: (not row["has_activity"], sign * row["buckets"][sort]))
    size = 10
    pages = max(1, (len(accounts) + size - 1) // size)
    page = min(page, pages)
    return {"items": accounts[(page - 1) * size:page * size], "count": len(accounts),
            "page": page, "pages": pages, "as_of": through, "sort": sort, "direction": direction}


def reconcile(session, start, end):
    if end > date.today() or start > end:
        raise HTTPException(422, "Choose a posting period ending on or before today, with the start first.")
    opening = 0
    totals = dict.fromkeys(ENTRY_LABELS, 0)
    accounts = defaultdict(int)
    counts = dict.fromkeys(ENTRY_LABELS, 0)
    before_period = (BillingEntry.posted_on < start).label("prior")
    query = select(BillingEntry.patient_id, BillingEntry.kind, before_period,
                   func.sum(case((BillingEntry.reversal_of.is_not(None), -BillingEntry.amount_cents), else_=BillingEntry.amount_cents)).label("amount_cents"), func.count().label("entries"))
    groups = query.where(BillingEntry.posted_on <= end).group_by(BillingEntry.patient_id, BillingEntry.kind, before_period)
    for row in session.execute(groups):
        delta = row.amount_cents if row.kind == "charge" else -row.amount_cents
        accounts[row.patient_id] += delta
        if row.prior:
            opening += delta
        else:
            totals[row.kind] += delta
            counts[row.kind] += row.entries
    return {"start": start, "end": end, "opening_cents": opening, "closing_cents": sum(accounts.values()),
            "receivable_cents": sum(value for value in accounts.values() if value > 0),
            "credit_cents": -sum(value for value in accounts.values() if value < 0),
            "lines": [{"kind": key, "label": label, "amount_cents": totals[key], "count": counts[key]}
                      for key, label in ENTRY_LABELS.items()]}


def installment_worklist(session, today):
    from backend.billing import schedule
    from backend.models import InstallmentPlan

    rows = list(session.execute(select(InstallmentPlan, Patient.first_name, Patient.last_name, Patient.date_of_birth)
                .join(Patient, Patient.id == InstallmentPlan.patient_id).where(Patient.archived_at.is_(None))))
    pids = {plan.patient_id for plan, _, _, _ in rows}
    by_patient = defaultdict(list)
    for entry in session.execute(posting_query().where(BillingEntry.patient_id.in_(pids))
                                 .order_by(BillingEntry.posted_on, BillingEntry.id)):
        by_patient[entry.patient_id].append(entry)
    balances = {pid: open_charges(entries)[0] for pid, entries in by_patient.items()}
    items = []
    for plan, first, last, dob in rows:
        outstanding = balances.get(plan.patient_id, {}).get(plan.charge_id, (None, 0))[1]
        terms = schedule(plan, outstanding)
        pending = [part for part in terms["installments"] if part["remaining_cents"]]
        if pending:
            next_due = pending[0]["due_on"]
            items.append(dict(patient_id=plan.patient_id, patient=f"{first} {last}", date_of_birth=dob, charge_id=plan.charge_id,
                due_on=next_due, due_cents=pending[0]["remaining_cents"], remaining_cents=terms["remaining_cents"],
                past_due_cents=sum(part["remaining_cents"] for part in pending if part["due_on"] < today)))
    return sorted(items, key=lambda row: (row["due_on"], row["patient"], row["charge_id"]))

def assistance_count(session):
    return session.scalar(select(func.count()).select_from(AssistanceApplication)
                          .join(Patient, Patient.id == AssistanceApplication.patient_id)
                          .where(AssistanceApplication.status == "pending", Patient.archived_at.is_(None)))


def billing_overview(session, today):
    from backend.claim_work import claim_summaries
    claims = claim_summaries()
    totals = reconcile(session, today, today)
    return {
        "receivable_cents": totals["receivable_cents"], "credit_cents": totals["credit_cents"],
        "denied": session.scalar(select(func.count()).select_from(claims).where(claims.c.stage == "denied")),
        "past_due": sum(row["past_due_cents"] > 0 for row in installment_worklist(session, today)),
        "assistance": assistance_count(session),
    }
