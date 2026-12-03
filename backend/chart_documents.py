"""Patient-scoped document index with explicit staff and portal projections."""
from datetime import date
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.record_intake import STATUS as RECORD_STATUS
from backend.billing import account_documents, entries_for
from backend.vital_units import CM_PER_INCH, KG_PER_POUND, display_measurement
from backend.models import (
    Allergy, Appointment, CareGoal, CareGoalProgress, FollowUpTask, Encounter, EncounterAddendum, FinancialDocument, ImagingReport,
    Immunization, LabOrder, LabResult, LabVisit, Medication, OutsideRecord, Patient, SubmittedRecord,
    PatientBackground, Problem, Referral, Vital,
)
from backend.patient_lifecycle import lock_active_patient


class Document(BaseModel):
    kind: str
    id: int
    day: date | None
    title: str
    source: str
    status: str
    fields: dict[str, str]


class FinancialCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=4000)
    issued_on: date
    share: bool = False

    @field_validator("issued_on")
    @classmethod
    def issued_in_past(cls, value):
        if value > date.today():
            raise ValueError("Issue date cannot be in the future")
        return value


class ShareChange(BaseModel):
    shared: bool


def set_shared(session, patient_id, kind: Literal["outside", "financial"], identifier, shared):
    lock_active_patient(session, patient_id)
    model = OutsideRecord if kind == "outside" else FinancialDocument
    row = session.scalar(select(model).where(model.id == identifier, model.patient_id == patient_id).with_for_update())
    if row is None:
        raise HTTPException(404, detail="Document not found in this chart.")
    row.shared_on = (row.shared_on or date.today()) if shared else None


def list_documents(session: Session, patient_id: int, *, portal: bool, financial: bool):
    if session.get(Patient, patient_id) is None:
        raise HTTPException(404, detail="Patient not found")
    records = []

    def rows(model, *conditions):
        return session.scalars(select(model).where(model.patient_id == patient_id, *conditions))

    def related(model):
        query = select(model).join(Encounter, model.encounter_id == Encounter.id).where(Encounter.patient_id == patient_id)
        if portal:
            query = query.where(Encounter.finalized_at.is_not(None))
        return session.scalars(query)

    def add(kind, id_, day, title, source, status, fields):
        records.append(Document(kind=kind, id=id_, day=day, title=title, source=source, status=status,
            fields={label: str(value) for label, value in fields.items() if value is not None and value != ""}))

    practice = "Primary care"
    _add_received_documents(rows, portal, add)
    for n in rows(Encounter, *([Encounter.finalized_at.is_not(None)] if portal else [])):
        fields = {} if portal else {"Subjective": n.subjective, "Objective": n.objective, "Assessment": n.assessment, "Plan": n.plan}
        fields["Patient instructions"] = n.patient_instructions
        add("Visit notes", n.id, n.visit_date, n.reason_for_visit, practice,
            "Visit summary" if portal else ("Signed" if n.finalized_at else "Draft"), fields)
    if not portal:
        for a in related(EncounterAddendum):
            add("Visit addenda", a.id, a.created_at.date(), "Addendum to visit note", practice, "Signed", {"Addendum": a.content})
        b = session.get(PatientBackground, patient_id)
        if b:
            add("Background", patient_id, b.reviewed_on, "Patient background", practice, "Reviewed", {
                "Medical history": b.medical_history, "Surgical history": b.surgical_history,
                "Family history": b.family_history, "Social history": b.social_history, "Care preferences": b.care_context})
    _add_lab_documents(session, patient_id, portal, add)
    for r in rows(ImagingReport, *([ImagingReport.shared_on <= date.today()] if portal else [])):
        add("Imaging", r.id, r.performed_on, r.study, r.source, "Shared" if r.shared_on else "Staff only",
            {"Modality": r.modality, "Reported": r.reported_on, "Indication": r.indication,
             "Findings": r.findings, "Impression": r.impression})
    for r in rows(Immunization, *([Immunization.voided_at.is_(None)] if portal else [])):
        fields = {"Manufacturer": r.manufacturer_name, "Lot": r.lot_number, "Dose number": r.dose_number,
                  "Route": r.route, "Site": r.site, "CVX": r.cvx_code}
        if not portal:
            fields.update({"Notes": r.notes, "Void reason": r.void_reason})
        add("Immunizations", r.id, r.administered_on, r.vaccine_name, r.source.replace("_", " "), "Voided" if r.voided_at else "Recorded", fields)
    for v in rows(Vital):
        fields = {"Systolic BP (mmHg)": v.systolic_bp, "Diastolic BP (mmHg)": v.diastolic_bp, "Pulse (bpm)": v.heart_rate,
                  "Temperature (°C)": v.temperature_c, "Respirations/min": v.respiratory_rate, "Oxygen saturation (%)": v.oxygen_saturation,
                  "Height (in)": display_measurement(v.height_cm, CM_PER_INCH),
                  "Weight (lb)": display_measurement(v.weight_kg, KG_PER_POUND)}
        if not portal:
            fields["Notes"] = v.notes
        add("Vitals", v.id, v.recorded_on, "Vital signs", practice, "Recorded", fields)
    for r in related(Referral):
        fields = {"Priority": r.priority, "Seen on": r.seen_on}
        if not portal:
            fields.update({"Reason": r.reason, "Follow-up": r.follow_up_summary, "Cancellation reason": r.cancellation_reason})
        add("Referrals", r.id, r.requested_at.date(), r.specialty, practice, r.status.capitalize(), fields)
    for m in rows(Medication):
        add("Medications", m.id, m.prescribed_on or m.start_date, m.name, practice, m.status.capitalize(),
            {"Prescribed": m.prescribed_on, "Started": m.start_date, "Ended": m.end_date, "Strength": m.strength,
             "Dose": m.dose, "Frequency": m.frequency, "Instructions": m.instructions})
    for p in rows(Problem):
        add("Conditions", p.id, p.onset_date, p.name, practice, p.status.capitalize(), {"Resolved": p.resolved_date})
    for a in rows(Allergy):
        add("Allergies", a.id, a.onset_date, a.allergen, practice, a.status.capitalize(), {"Reaction": a.reaction, "Severity": a.severity})
    for g in rows(CareGoal):
        add("Care goals", g.id, g.created_at.date(), g.title, practice, g.status.capitalize(), {"Target": g.target_date})
    for a in rows(Appointment):
        add("Appointments", a.id, a.scheduled_date, a.reason_for_visit, practice,
            a.status.replace("_", " ").capitalize(), {"Time": a.start_time.strftime("%H:%M")})
    if not portal:
        for task in rows(FollowUpTask):
            add("Care tasks", task.id, task.created_at.date(), task.title, practice, task.status.capitalize(),
                {"Details": task.details, "Due": task.due_date, "Completion": task.completion_note})
        for progress, title in session.execute(select(CareGoalProgress, CareGoal.title).join(CareGoal)
                                               .where(CareGoal.patient_id == patient_id)):
            add("Goal progress", progress.id, progress.recorded_at.date(), title, practice, "Recorded", {"Progress": progress.note})
    for v in rows(LabVisit):
        add("Lab visits", v.id, v.checked_in_at.date(), "Phlebotomy visit", "Lab desk", "Checked out" if v.checked_out_at else "Checked in",
            {"Arrived": v.checked_in_at, "Departed": v.checked_out_at})
    if financial:
        _add_financial_documents(session, patient_id, portal, rows, add)
    return sorted(records, key=lambda d: (d.day or date.min, d.kind, d.id), reverse=True)


def _add_received_documents(rows, portal, add):
    for r in rows(SubmittedRecord):
        add("Patient submissions", r.id, r.service_on or r.submitted_on, r.title, r.organization or "Patient supplied",
            RECORD_STATUS[r.status], {"Submitted": r.submitted_on, "Record date": r.service_on, "File": r.filename,
            "Size": f"{r.size:,} bytes", "Reviewed": r.reviewed_on, "Message from staff": r.review_note})
    for d in rows(OutsideRecord, *([OutsideRecord.shared_on <= date.today()] if portal else [])):
        add("Outside records", d.id, d.service_on, d.title, d.organization, "Shared" if d.shared_on else "Staff only",
            {"Document": d.kind, "Author": d.author, "Received": d.received_on, "Reason": d.reason, "Findings": d.findings, "Plan": d.plan})


def _add_lab_documents(session, patient_id, portal, add):
    labrows = select(LabOrder, LabResult).select_from(LabOrder).join(Encounter, Encounter.id == LabOrder.encounter_id).outerjoin(LabResult, LabResult.lab_order_id == LabOrder.id).where(Encounter.patient_id == patient_id)
    if portal:
        labrows = labrows.where(Encounter.finalized_at.is_not(None))
    for o, result in session.execute(labrows):
        fields = {"Collection due": o.due_on, "Collected in office": o.specimen_collected_on}
        if not portal:
            fields.update({"Priority": o.priority, "Clinical reason": o.clinical_reason, "Cancellation reason": o.cancellation_reason})
        add("Lab orders", o.id, o.ordered_at.date(), o.test_name, "Primary care", o.status.capitalize(), fields)
        if result and (not portal or result.released_at):
            add("Lab results", result.id, result.reported_at.date(), o.test_name, "Primary care",
                "Shared" if result.released_at else "Awaiting release", {"Collected": result.collected_on, "Result": result.result_text})


def _add_financial_documents(session, patient_id, portal, rows, add):
    for d in account_documents(entries_for(session, patient_id)):
        add(d["kind"], d["id"], d["day"], d["title"], "Patient accounts", "Shared", d["fields"])
    for b in rows(FinancialDocument, *([FinancialDocument.shared_on <= date.today()] if portal else [])):
        add("Financial", b.id, b.issued_on, b.title, "Patient accounts", "Shared" if b.shared_on else "Staff only", {"Statement": b.body})
