"""Post sample patient accounts against dated, signed visits in the fictional practice."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import insert, select

from backend.models import AssistanceApplication, BillingEntry, Encounter, FinancialDocument, InsuranceCoverage, Patient


def seed_patient_accounts(session, as_of):
    # Include a representative statement from each year of direct care, through the latest billable visit.
    visits = session.execute(
        select(Encounter.patient_id, Encounter.visit_date, Encounter.reason_for_visit)
        .where(Encounter.finalized_at.is_not(None), Encounter.visit_date <= as_of - timedelta(days=3))
        .order_by(Encounter.patient_id, Encounter.visit_date.desc(), Encounter.id.desc())
    )
    by_patient = defaultdict(dict)
    for patient_id, visit_date, service in visits:
        by_patient[patient_id].setdefault(visit_date.year, (visit_date, service))

    seeded_application = False
    entries = []
    for patient_id, years in by_patient.items():
        copay = (15, 20, 25, 30)[patient_id % 4]
        patient = session.get(Patient, patient_id)
        covered = patient_id % 7 != 0
        latest, _ = next(iter(years.values()))
        if covered:
            session.add(InsuranceCoverage(
                patient_id=patient_id, payer="Blue Ridge Health Plan" if patient_id % 2 else "Piedmont Choice",
                member_id=f"DEMO-{patient_id:07d}", group_number="DEMO-PC", relationship="self",
                subscriber=f"{patient.first_name} {patient.last_name}",
                effective_on=min(day for day, _ in years.values()), revision=1,
            ))
        for service_date, reason in years.values():
            posting_date = service_date + timedelta(days=2)
            if service_date == latest and patient_id % 5 == 0:
                session.add(FinancialDocument(
                    patient_id=patient_id, issued_on=posting_date, title="Office visit statement",
                    body=f"Service date {service_date}. Visit copay ${copay}.00. Pending account review.",
                    shared_on=None,
                ))
                continue
            patient_share = copay + (35 if patient_id == 1 and service_date == latest else 0)
            charge = 145 if covered else patient_share
            transactions = [("charge", f"Office visit · {reason}", charge)]
            if covered:
                transactions.extend([("adjustment", "Contracted rate adjustment", 40),
                                     ("insurance", "Health plan payment", charge - 40 - patient_share)])
            paid = service_date < latest or patient_id % 3 != 0
            if paid:
                transactions.append(("payment", f"Office visit payment · {reason}", copay))
            for kind, description, amount in transactions:
                entries.append(dict(patient_id=patient_id, service_on=service_date, posted_on=posting_date,
                                    kind=kind, reference=f"seed-{service_date}-{kind}",
                                    description=description[:200], amount_cents=amount * 100))
            if service_date == latest and not seeded_application and patient_id > 3 and not paid:
                session.add(AssistanceApplication(
                    patient_id=patient_id, household_size=2, annual_income=27000, submitted_on=as_of,
                    note="My work hours changed. I would like help with my visit balance.",
                    status="pending", award_cents=0,
                ))
                seeded_application = True
    if entries:
        session.execute(insert(BillingEntry), entries)
