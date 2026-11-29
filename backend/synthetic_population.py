"""Deterministic, fictional outpatient charts for the public and local examples.

This is an authored scenario generator, not a population prevalence model or
clinical recommendation engine. It never imports real patient records.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from random import Random

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from backend.vital_units import KG_PER_POUND, display_measurement
from backend.chart_context_seed import daily_context, seed_chart_backgrounds
from backend.longitudinal_seed import (
    DAY, ClinicCalendar, Course, CONSULTS, FUNCTION, WELL_VISITS, transfer_documents, visit_slots,
)
from backend.diagnosis_indications import diagnosis_snapshot
from backend.encounter_medications import SNAPSHOT_FIELDS as MEDICATION_FIELDS
from backend.encounter_vitals import SNAPSHOT_FIELDS as VITAL_FIELDS
from backend.vaccine_seed import seed_vaccination_history
from backend.models import (
    AssistanceApplication, BillingEntry, InsuranceCoverage, FinancialDocument, Allergy, Appointment, AppointmentChangeRequest, AppointmentStatusChange, CareGoal, CareGoalProgress,
    Encounter, EncounterMedication, EncounterProblem, EncounterVital, FollowUpTask, ImagingReport, OutsideRecord, LabOrder, LabOrderIndication,
    LabResult, Medication, MedicationIndication, Patient, Problem, Referral, Vital,
)

POPULATION_SIZE = 400
REFERENCE_PATIENTS = 3
SEED = 20261125
CODE_RELEASE = "FY2027"

FIRST_NAMES = (
    "Amara Beatrice Camila Celeste Daphne Elena Farah Gabriela Hannah Imani "
    "Isabel Jade Keiko Leila Lucia Maya Nadia Naomi Noor Priya Rosa Samira "
    "Sofia Talia Valerie Vivian Yara Zoe Adrian Antonio Caleb Daniel Elias "
    "Emilio Ethan Felix Gabriel Hassan Hugo Isaac Julian Kai Leon Malik "
    "Mateo Micah Nikhil Omar Rafael Ravi Samuel Theo Victor Wesley Yusuf "
    "Alex Casey Ellis Jamie Morgan Quinn Riley Sage Taylor"
).split()
LAST_NAMES = (
    "Adams Ahmed Alvarez Anderson Baker Bennett Brown Campbell Carter Chen "
    "Choi Collins Cooper Cruz Davis Diaz Edwards Evans Flores Garcia Gomez "
    "Gonzalez Green Hall Harris Hernandez Hill Hughes Jackson Kim Kumar "
    "Lewis Martin Mitchell Morales Nguyen Ortiz Patel Perez Phillips "
    "Ramirez Rivera Robinson Ross Santos Shah Singh Smith Sullivan "
    "Torres Turner Walker White Wilson Wong Young"
).split()


@dataclass(frozen=True)
class Condition:
    code: str
    title: str
    name: str
    minimum_age: int
    concern: str
    goal: str
    medication: tuple[str, str, str, str] | None = None
    lab: tuple[str, str] | None = None
    referral: tuple[str, str] | None = None


# Code descriptions are checked against the pinned official catalog in tests.
# Medication and test associations are explicit authored scenarios, never inferred
# from a drug or test name. None of these examples constitutes treatment advice.
CONDITIONS = (
    Condition("I10", "Essential (primary) hypertension", "Essential hypertension", 30,
              "Home blood pressure readings were brought to the visit.",
              "Review the home blood pressure log",
              ("Amlodipine", "5 mg", "oral", "Daily"),
              ("Basic metabolic panel", "Review renal function in hypertension")),
    Condition("E78.5", "Hyperlipidemia, unspecified", "Hyperlipidemia", 30,
              "Discussed previous cholesterol results and interval activity.",
              "Review lipid results at follow-up",
              ("Atorvastatin", "20 mg", "oral", "Nightly"),
              ("Lipid panel", "Lipid monitoring")),
    Condition("E11.9", "Type 2 diabetes mellitus without complications", "Type 2 diabetes", 35,
              "Reviewed glucose readings and barriers to routine meals.",
              "Bring the glucose log to the next review",
              ("Metformin", "500 mg", "oral", "Twice daily"),
              ("Hemoglobin A1c", "Glycemic monitoring")),
    Condition("E03.9", "Hypothyroidism, unspecified", "Hypothyroidism", 18,
              "Discussed energy level and medication-taking routine.",
              "Review thyroid laboratory results",
              ("Levothyroxine", "50 mcg", "oral", "Daily"),
              ("TSH", "Thyroid monitoring")),
    Condition("J45.909", "Unspecified asthma, uncomplicated", "Asthma", 18,
              "Reviewed intermittent respiratory symptoms and inhaler use.",
              "Review symptom frequency and inhaler technique",
              ("Budesonide", "180 mcg", "inhalation", "One inhalation twice daily")),
    Condition("J30.9", "Allergic rhinitis, unspecified", "Allergic rhinitis", 18,
              "Reports intermittent nasal congestion with environmental triggers.",
              "Track symptom triggers",
              ("Cetirizine", "10 mg", "oral", "Daily as needed")),
    Condition("K21.9", "Gastro-esophageal reflux disease without esophagitis", "Gastroesophageal reflux", 18,
              "Discussed intermittent reflux symptoms and meal timing.",
              "Review reflux symptom diary",
              ("Omeprazole", "20 mg", "oral", "Daily")),
    Condition("G43.909", "Migraine, unspecified, not intractable, without status migrainosus", "Migraine", 18,
              "Reviewed headache frequency, duration and reported triggers.",
              "Record headache frequency before the next visit"),
    Condition("F41.9", "Anxiety disorder, unspecified", "Anxiety", 18,
              "Discussed sleep, daily routines and current stressors.",
              "Review coping strategies and functional symptoms",
              ("Sertraline", "50 mg", "oral", "Daily"),
              referral=("Behavioral health", "Discuss counseling options")),
    Condition("M17.11", "Unilateral primary osteoarthritis, right knee", "Right knee osteoarthritis", 50,
              "Reports intermittent knee discomfort with stairs and longer walks.",
              "Review mobility and functional goals",
              referral=("Physical therapy", "Assess knee mobility and function")),
    Condition("M54.50", "Low back pain, unspecified", "Low back pain", 18,
              "Discussed intermittent back discomfort during daily activities.",
              "Review activity tolerance",
              referral=("Physical therapy", "Evaluate functional mobility")),
    Condition("G47.33", "Obstructive sleep apnea (adult) (pediatric)", "Obstructive sleep apnea", 30,
              "Reviewed sleep quality and reported positive airway pressure use.",
              "Review sleep equipment use",
              referral=("Sleep medicine", "Review sleep treatment follow-up")),
    Condition("D50.9", "Iron deficiency anemia, unspecified", "Iron deficiency anemia", 18,
              "Discussed fatigue, previous laboratory findings and follow-up.",
              "Review repeat blood counts",
              medication=("Ferrous sulfate", "325 mg", "oral", "Every other day"),
              lab=("Complete blood count", "Anemia follow-up")),
    Condition("E55.9", "Vitamin D deficiency, unspecified", "Vitamin D deficiency", 18,
              "Reviewed prior vitamin D results and supplement history.",
              "Review vitamin D results",
              medication=("Cholecalciferol", "1,000 IU", "oral", "Daily"),
              lab=("25-hydroxy vitamin D", "Vitamin D monitoring")),
    Condition("J06.9", "Acute upper respiratory infection, unspecified", "Upper respiratory infection", 18,
              "Previous respiratory symptoms have resolved.",
              "Review only if symptoms recur"),
)


# Additional, selectively assigned authored scenarios. They are not diagnoses
# calculated for actual patients, and the generator excludes conflicting labels.
ADDITIONAL_CONDITIONS = (
    Condition("R73.03", "Prediabetes", "Prediabetes", 30,
              "Discussed prior borderline glucose measurements and meal routines.",
              "Review interval glucose measurements",
              lab=("Hemoglobin A1c", "Prediabetes follow-up")),
    Condition("E66.9", "Obesity, unspecified", "Obesity", 18,
              "Discussed weight history and patient-defined functional goals.",
              "Review agreed health and activity goals"),
    Condition("F32.A", "Depression, unspecified", "Depression", 18,
              "Discussed mood, sleep, daily functioning and supports.",
              "Review functioning and mood at follow-up",
              referral=("Behavioral health", "Discuss ongoing support")),
    Condition("L30.9", "Dermatitis, unspecified", "Dermatitis", 18,
              "Reports intermittent pruritic skin patches; reviewed exposure history.",
              "Review skin symptoms and documented triggers"),
    Condition("G56.01", "Carpal tunnel syndrome, right upper limb", "Right carpal tunnel syndrome", 25,
              "Reports intermittent right hand paresthesias during repetitive tasks.",
              "Review hand symptoms and functional limitations"),
    Condition("M81.0", "Age-related osteoporosis without current pathological fracture", "Age-related osteoporosis", 65,
              "Reviewed previous bone density testing and fall history.",
              "Review bone health and functional safety"),
    Condition("K76.0", "Fatty (change of) liver, not elsewhere classified", "Hepatic steatosis", 35,
              "Reviewed prior liver imaging and laboratory history.",
              "Review prior liver assessment and interval laboratory results"),
    Condition("K58.9", "Irritable bowel syndrome, unspecified", "Irritable bowel syndrome", 18,
              "Reports intermittent abdominal discomfort and variable bowel habits.",
              "Review symptom diary and functional impact"),
)

ALTERNATE_REGIMENS = {
    "I10": ("Losartan", "50 mg", "oral", "Daily"),
    "E78.5": ("Rosuvastatin", "10 mg", "oral", "Nightly"),
    "E03.9": ("Levothyroxine", "75 mcg", "oral", "Daily"),
    "K21.9": ("Pantoprazole", "20 mg", "oral", "Daily"),
}

HISTORICAL_MEDICATIONS = {
    "E11.9": ("Metformin", "500 mg", "oral", "Daily with supper", "Increased to twice daily after the evening dose was tolerated."),
    "E03.9": ("Levothyroxine", "25 mcg", "oral", "Daily", "Lower dose replaced after thyroid laboratory review."),
    "I10": ("Lisinopril", "10 mg", "oral", "Daily", "Previous medication stopped after persistent cough."),
    "E78.5": ("Atorvastatin", "10 mg", "oral", "Nightly", "Previous strength replaced at medication review."),
    "K21.9": ("Famotidine", "20 mg", "oral", "Daily as needed", "Previous regimen changed after symptom review."),
    "F41.9": ("Escitalopram", "5 mg", "oral", "Daily", "Previous medication stopped after reported intolerance."),
}

VISIT_DETAILS = {
    "I10": ("Home readings vary with schedule; no new symptoms reported.",
            "Brought several home readings but some dates are missing.",
            "Reviewed difficulty keeping a consistent home measurement routine."),
    "E11.9": ("Glucose log is incomplete on busy days.",
              "Reports that meal timing varies; discussed recorded readings.",
              "Brought interval glucose records and questions about their variation."),
    "M17.11": ("Stairs and prolonged standing remain difficult; shorter walks are better tolerated.",
               "Reports morning stiffness and limits on longer walks.",
               "Discussed variable knee discomfort during usual household activities."),
    "M54.50": ("Back symptoms vary with prolonged sitting and activity.",
               "Discussed limits on bending and lifting during daily tasks.",
               "Reports intermittent flares with longer periods of standing."),
    "G43.909": ("Reviewed headache diary; timing varies with sleep and daily routine.",
                "Reports intermittent headaches that interfere with some planned activities.",
                "Discussed prior headache episodes and changes in their frequency."),
    "G47.33": ("Reports variable sleep quality and questions about equipment comfort.",
               "Discussed the practical barriers to maintaining the sleep routine.",
               "Reviewed reported device use and daytime symptoms."),
    "F41.9": ("Reports stress around changing daily responsibilities; discussed supports.",
              "Sleep and concentration vary during stressful periods.",
              "Reviewed which daily activities are most affected by symptoms."),
    "K21.9": ("Symptoms vary with meal timing and lying down after meals.",
              "Reviewed intermittent symptoms and the previous medication history.",
              "Reports fewer symptoms on some days; discussed the symptom diary."),
}


def _add_complexity(chart: "Chart", rng: Random) -> None:
    existing = {condition.code for condition in chart.conditions}
    active_count = len(existing - {"J06.9"})
    if active_count >= 4:
        return
    bmi = chart.weight / (chart.height / 100) ** 2
    eligible = []
    for condition in ADDITIONAL_CONDITIONS:
        if chart.age < condition.minimum_age:
            continue
        if condition.code == "R73.03" and ("E11.9" in existing or bmi < 25):
            continue
        if condition.code == "E66.9" and bmi < 30:
            continue
        if condition.code == "K76.0" and not (bmi >= 30 or "E11.9" in existing):
            continue
        eligible.append(condition)
    if eligible and rng.random() < (.57 if active_count else .22):
        chosen = rng.choice(eligible)
        chart.conditions.append(chosen)


@dataclass
class Chart:
    patient: Patient
    age: int
    conditions: list[Condition]
    height: float
    weight: float
    visits: list[Appointment] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    medications: list[Medication] = field(default_factory=list)
    documents: list[OutsideRecord] = field(default_factory=list)


def _age(rng: Random) -> int:
    band = rng.choices([(18, 29), (30, 44), (45, 64), (65, 79), (80, 94)],
                       weights=[17, 26, 31, 21, 5])[0]
    return rng.randint(*band)


def _dob(age: int, as_of: date, rng: Random) -> date:
    # A birthday in the preceding 365-day window gives the selected age exactly,
    # without constructing invalid February 29 dates.
    birth = date(as_of.year - age, rng.randint(1, 12), rng.randint(1, 28))
    if (birth.month, birth.day) > (as_of.month, as_of.day):
        birth = birth.replace(year=birth.year - 1)
    return birth


def _conditions(age: int, rng: Random) -> list[Condition]:
    counts = [0, 1, 2, 3, 4]
    weights = ([52, 32, 13, 3, 0] if age < 30 else
               [34, 36, 22, 7, 1] if age < 45 else
               [19, 32, 30, 15, 4] if age < 65 else
               [8, 22, 34, 25, 11])
    count = rng.choices(counts, weights=weights)[0]
    eligible = [c for c in CONDITIONS[:-1] if age >= c.minimum_age]
    selected = []
    for _ in range(count):
        weights = [3 if age >= 50 and c.code in ("I10", "E78.5", "E11.9", "M17.11") else 1
                   for c in eligible]
        chosen = rng.choices(eligible, weights=weights)[0]
        selected.append(chosen)
        eligible.remove(chosen)
    # A resolved episode provides a historical problem without asserting an active illness.
    if rng.random() < .23:
        selected.append(CONDITIONS[-1])
    return selected


def _chart(patient: Patient, age: int, rng: Random) -> Chart:
    height = round(min(199, max(145, rng.gauss(169, 10))), 1)
    bmi = min(43, max(18, rng.gauss(27.5 if age >= 40 else 25.5, 5)))
    return Chart(patient, age, _conditions(age, rng), height,
                 round(bmi * (height / 100) ** 2, 1))


def _timestamp(day: date, hour: int = 16) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=timezone.utc)


def _medication_courses(chart, rng, as_of):
    dates = [a.scheduled_date for a in chart.visits]
    for c, p in zip(chart.conditions, chart.problems):
        if not c.medication or (rng.random() > .88 and chart.patient.id != 2):
            continue
        # A drug may have been continued from the prior office, started at
        # intake, or changed at a later visit. Its indication must already exist.
        available = [day for day in dates if day >= p.onset_date]
        started = min(dates[-1] if dates else as_of - 7 * DAY, p.onset_date + rng.randint(0, 20) * DAY)
        if available and rng.random() < .55:
            started = rng.choice(available[:max(1, len(available) // 2)])
        regimen = c.medication
        if c.code in ALTERNATE_REGIMENS and rng.random() < .4:
            regimen = ALTERNATE_REGIMENS[c.code]
        name, dose, route, frequency = regimen
        base = dict(patient_id=chart.patient.id, route=route)
        if chart.patient.id == 2 and c.code == "I10" and available:
            started = available[0]
        if chart.patient.id == 2 and c.code == "E11.9" and len(available) > 1:
            started = available[1]
        if (c.code in HISTORICAL_MEDICATIONS and started - p.onset_date >= 30 * DAY
                and (rng.random() < .58 or (chart.patient.id == 2 and c.code == "E11.9"))):
            old, strength, old_route, freq, why = HISTORICAL_MEDICATIONS[c.code]
            if c.code == "E78.5" and old != name:
                why = "Previous statin replaced at the formulary review."
            chart.medications.append(Medication(patient_id=chart.patient.id, name=old, dose=strength,
                strength=strength, route=old_route, frequency=freq, status="discontinued",
                prescribed_on=p.onset_date, start_date=p.onset_date, end_date=started - DAY, instructions=why,
                indications=[MedicationIndication(**diagnosis_snapshot(p))]))
        chart.medications.append(Medication(**base, name=name, dose=dose, strength=dose,
            frequency=frequency, status="active", prescribed_on=started, start_date=started,
            indications=[MedicationIndication(**diagnosis_snapshot(p))]))
        if c.code == "J45.909":
            chart.medications.append(Medication(patient_id=chart.patient.id, name="Albuterol",
                strength="90 mcg/actuation", dose="2 puffs", route="inhalation",
                frequency="Every 4 to 6 hours as needed for wheezing", status="active",
                prescribed_on=started, start_date=started, indications=[MedicationIndication(**diagnosis_snapshot(p))]))


def _medication_note(chart, day, previous):
    changes = []
    replaced = set()
    for old in chart.medications:
        if old.end_date is None or not previous or not previous <= old.end_date < day:
            continue
        for new in chart.medications:
            if new.name == old.name and new.start_date == old.end_date + DAY:
                changes.append(f"{new.name} changed from {old.dose} {old.frequency.lower()} "
                               f"to {new.dose} {new.frequency.lower()} on {new.start_date}. {old.instructions}")
                replaced.update((old, new))
    for m in chart.medications:
        if m in replaced:
            continue
        if m.end_date and previous and previous <= m.end_date < day:
            changes.append(f"{m.name} {m.dose} stopped. {m.instructions}")
        if previous and previous < m.start_date <= day:
            changes.append(f"Started {m.name} {m.dose} {m.frequency.lower()} on {m.start_date}.")
    if changes:
        return " ".join(changes)
    current = [m for m in chart.medications if m.start_date <= day and (m.end_date is None or m.end_date >= day)]
    return ("Medication reconciliation: " + ", ".join(f"{m.name} {m.dose} {m.frequency.lower()}" for m in current) + "."
            if current else "No standing prescription on the reconciled list today.")


def _reference_documents(session, patient_id, as_of):
    # Jordan's browser workflows have a hand-authored set of prescriptions,
    # results and dates. Use the wrist report actually filed in this chart.
    service = as_of - 42 * DAY
    session.add(OutsideRecord(patient_id=patient_id, service_on=service, received_on=as_of - 32 * DAY,
        organization="Willow Bend Family Medicine", author="Avery Sloan, DO", kind="Primary care transfer",
        title="Hypertension follow-up and transfer summary", reason="Moving primary care closer to home.",
        findings="Home systolic readings usually in the 140s. Clinic BP 146/90 mmHg. Patient keeps a paper log. No exertional chest pain reported.",
        plan="Bring the log and medication bottles to establish care. Confirm the antihypertensive dose against the current pharmacy label."))
    report = session.scalar(select(ImagingReport).where(ImagingReport.patient_id == patient_id, ImagingReport.study == "Wrist radiographs"))
    if report:
        day = report.reported_on + 42 * DAY
        session.add(OutsideRecord(patient_id=patient_id, service_on=day, received_on=max(day + DAY, as_of - 32 * DAY),
            organization="Fern Ridge Orthopedics", author="Morgan Dale, PA-C", kind="Specialist consultation",
            title="Distal radius fracture follow-up", reason="Recheck after closed treatment of a nondisplaced wrist fracture.",
            findings="Cast removed. No focal tenderness over the distal radius. Mild stiffness with wrist extension; sensation intact in all digits.",
            plan="Begin gentle range of motion. Contact orthopedics if pain recurs or hand use fails to improve."))


def _seed_appointment_requests(session: Session, as_of: date) -> None:
    examples = (
        ("reschedule", 2, time(15, 42)), ("cancel", 2, time(18, 16)),
        ("reschedule", 1, time(13, 8)), ("cancel", 1, time(21, 27)),
    )
    candidates = session.execute(
        select(Appointment, AppointmentStatusChange)
        .join(AppointmentStatusChange, AppointmentStatusChange.appointment_id == Appointment.id)
        .where(Appointment.status == "scheduled", Appointment.scheduled_date >= as_of,
               AppointmentStatusChange.previous_status.is_(None), AppointmentStatusChange.new_status == "scheduled")
        .order_by(Appointment.scheduled_date, Appointment.start_time, Appointment.id)
    )
    patients, visit_dates = set(), set()
    for visit, booking in candidates:
        if visit.patient_id in patients or visit.scheduled_date in visit_dates:
            continue
        kind, days_ago, sent_time = examples[len(patients)]
        sent = datetime.combine(as_of - days_ago * DAY, sent_time, tzinfo=timezone.utc)
        # Each patient could see the original booking before asking to change it.
        if booking.changed_at.date() >= sent.date():
            booking.changed_at = sent - 7 * DAY
        session.add(AppointmentChangeRequest(appointment_id=visit.id, patient_id=visit.patient_id,
                                             kind=kind, status="pending", created_at=sent))
        patients.add(visit.patient_id)
        visit_dates.add(visit.scheduled_date)
        if len(patients) == len(examples):
            break


def add_clinic_population(session: Session, *, as_of: date,
                          total: int = POPULATION_SIZE,
                          reference_patients: tuple[Patient, ...] = (),
                          browser_index_patient: Patient | None = None) -> None:
    """Add charts to a fresh seed transaction; caller owns commit/rollback.

    Reference patients are already inserted. Optional sparse reference charts
    (Maria and Devin) receive history without replacing their existing records.
    """
    if not REFERENCE_PATIENTS <= total <= POPULATION_SIZE:
        raise ValueError("Unsupported synthetic population size")
    if total == REFERENCE_PATIENTS:
        return

    rng = Random(SEED)
    names = set()
    charts = []
    for _ in range(total - REFERENCE_PATIENTS):
        age = _age(rng)
        sex = rng.choices(["female", "male", "unknown", "intersex"],
                          weights=[48, 48, 3, 1])[0]
        if sex in ("female", "male"):
            usual = "she/her" if sex == "female" else "he/him"
            alternate = "he/him" if sex == "female" else "she/her"
            pronouns = rng.choices([usual, alternate, "they/them", None],
                                  weights=[90, 2, 5, 3])[0]
        else:
            pronouns = rng.choice(["she/her", "he/him", "they/them", None])
        # Mix conventionally gendered and gender-neutral names. A name is
        # never used as a clinical input.
        neutral = FIRST_NAMES[FIRST_NAMES.index("Alex"):]
        if pronouns == "she/her":
            candidates = FIRST_NAMES[:FIRST_NAMES.index("Adrian")] + neutral
        elif pronouns == "he/him":
            candidates = FIRST_NAMES[FIRST_NAMES.index("Adrian"):]
        else:
            candidates = FIRST_NAMES
        while True:
            first, last = rng.choice(candidates), rng.choice(LAST_NAMES)
            if (first, last) not in names:
                names.add((first, last))
                break
        # Preserve individual variation while avoiding an automatic clinical
        # inference from a person's name or pronouns.
        patient = Patient(first_name=first, last_name=last, date_of_birth=_dob(age, as_of, rng),
                          sex_at_birth=sex, pronouns=pronouns)
        charts.append(_chart(patient, age, rng))
    session.add_all([chart.patient for chart in charts])
    session.flush()
    for patient in reference_patients:
        age = as_of.year - patient.date_of_birth.year - (
            (as_of.month, as_of.day) < (patient.date_of_birth.month, patient.date_of_birth.day))
        charts.append(_chart(patient, age, rng))

    # A separate random stream preserves the original generated identities.
    complexity = Random(SEED + 71)
    for chart in charts:
        _add_complexity(chart, complexity)

    calendar = ClinicCalendar(session.execute(select(Appointment.scheduled_date, Appointment.start_time, Appointment.duration_minutes)))
    courses = {}
    for chart in charts:
        pid = chart.patient.id
        rng = Random(SEED + pid * 37)
        if pid == 2:
            chart.conditions = [CONDITIONS[i] for i in (2, 0, 9)]
        if pid == 3:
            chart.conditions = [CONDITIONS[5]]
        chronic = [c for c in chart.conditions if c.code != "J06.9"]
        slots = visit_slots(chart.patient, as_of, len(chronic), calendar, rng)
        first = slots[0][0] if slots else as_of
        latest = slots[-1][0] if slots else as_of
        courses[pid] = Course(pid, first, as_of, any(c.code == "I10" for c in chronic), chart.weight)
        for day, slot in slots:
            chart.visits.append(Appointment(patient_id=pid, scheduled_date=day, start_time=slot,
                duration_minutes=30, reason_for_visit="Establish care", status="completed"))
        for index, condition in enumerate(chart.conditions):
            resolved = condition.code == "J06.9"
            onset = first - rng.randint(120, 800) * DAY
            if resolved:
                onset = latest - rng.randint(20, 90) * DAY
                if len(slots) >= 3:
                    onset = rng.choice(slots[1:-1])[0] - 2 * DAY
            elif index and condition.code != "I10" and len(slots) > 2 and rng.random() < .58:
                onset = rng.choice(slots[1:])[0]
            chart.problems.append(Problem(patient_id=pid, name=condition.name,
                icd10_code=condition.code, icd10_title=condition.title, icd10_release=CODE_RELEASE,
                status="resolved" if resolved else "active", onset_date=onset,
                resolved_date=onset + 8 * DAY if resolved else None))
        session.add_all(chart.visits + chart.problems)
        if rng.random() < .19 and pid != 2:
            allergen, reaction, severity = rng.choice([
                ("Penicillin", "Rash", "moderate"), ("Latex", "Hives", "moderate"),
                ("Adhesive tape", "Local skin irritation", "mild"),
                ("Shellfish", "Hives", "moderate"), ("Nickel", "Contact rash", "mild"),
            ])
            session.add(Allergy(patient_id=pid, allergen=allergen, reaction=reaction,
                                severity=severity, status="active", onset_date=first - 130 * DAY))

    session.flush()
    encounters = []
    goals = []
    upcoming = []
    for i, chart in enumerate(charts):
        pid = chart.patient.id
        rng = Random(SEED + pid * 43)
        course = courses[pid]
        active = [(c, p) for c, p in zip(chart.conditions, chart.problems) if p.status == "active"]
        _medication_courses(chart, rng, as_of)
        session.add_all(chart.medications)
        course.set_regimens(chart.medications)
        docs = transfer_documents(chart, course, course.first, as_of, rng)
        chart.documents = docs
        session.add_all(docs)
        prior_results = {}
        for doc in docs:
            if doc.kind == "Outside laboratory report":
                prior_results[doc.title] = [(doc.service_on, doc.findings)]
        employment, barrier = daily_context(chart.patient, as_of)
        previous = None
        previous_bp = None
        for j, appointment in enumerate(chart.visits):
            day = appointment.scheduled_date
            start = datetime.combine(day, appointment.start_time, tzinfo=timezone.utc) + timedelta(hours=5)
            stamp = start + timedelta(minutes=30)
            for prior, status, at in (
                (None, "scheduled", start - timedelta(days=rng.randint(3, 22))),
                ("scheduled", "checked_in", start - timedelta(minutes=5)),
                ("checked_in", "completed", stamp),
            ):
                session.add(AppointmentStatusChange(appointment_id=appointment.id,
                            previous_status=prior, new_status=status, changed_at=at))
            sbp, dbp, pulse = (round(course.value(k, day)) for k in ("sbp", "dbp", "pulse"))
            weight = round(course.value("weight", day), 1)
            vital = Vital(patient_id=pid, recorded_on=day, systolic_bp=sbp, diastolic_bp=dbp,
                          heart_rate=pulse, respiratory_rate=rng.randint(12, 18),
                          temperature_c=round(rng.uniform(36.3, 37.2), 1),
                          oxygen_saturation=rng.randint(95, 100), height_cm=chart.height, weight_kg=weight)
            session.add(vital)
            present = [(c, p) for c, p in active if p.onset_date <= day]
            new = [c for c, p in present if p.onset_date == day]
            preventive = not present or (j > 0 and j % 4 == 0 and not new)
            primary = None if preventive else (new[0] if new else present[j % len(present)][0])
            if primary:
                reason = primary.name + (" evaluation" if new else " follow-up")
                concern = rng.choice(VISIT_DETAILS.get(primary.code, (primary.concern,)))
                assessment = primary.name + "."
                plan = primary.goal + "."
                if primary.code in FUNCTION:
                    first_report, follow_report, plan = FUNCTION[primary.code]
                    concern += " " + (first_report if j < 2 else follow_report) + "."
                if primary.code == "I10" and previous_bp:
                    assessment += f" Office BP today {sbp}/{dbp}, previously {previous_bp}. Reviewed the home record."
                if primary.lab and primary.lab[0] in prior_results:
                    history = prior_results[primary.lab[0]]
                    when, value = history[-1]
                    assessment += f" Last available result ({when}): {value}"
                    if len(history) >= 2:
                        earlier, baseline = history[-2]
                        assessment += f" Previous measurement ({earlier}): {baseline}"
            else:
                reason, concern, assessment, plan = WELL_VISITS[(pid + j) % len(WELL_VISITS)]
            respiratory = next((p for p in chart.problems if p.icd10_code == "J06.9"), None)
            if respiratory and respiratory.onset_date <= day < respiratory.resolved_date:
                reason = "Cough and nasal congestion"
                concern = "Two days of congestion, scratchy throat and a dry cough. Drinking normally. No shortness of breath at rest."
                assessment = "Upper respiratory infection. Speaking comfortably and maintaining oral intake."
                plan = "Reviewed supportive care and when to call for persistent fever, breathing difficulty or worsening symptoms."
            elif respiratory and previous and previous < respiratory.resolved_date <= day:
                assessment += " Cough and congestion have resolved since the prior illness."
            if j == 0:
                reason = "Establish care"
                concern = f"Transferring from {docs[0].organization}. " + concern
                plan += " Reviewed the transfer summary."
            if j == len(chart.visits) - 1:
                concern += " " + employment + " " + barrier
            for doc in docs:
                if doc.kind == "Specialist consultation" and doc.received_on <= day and (previous is None or previous < doc.received_on):
                    assessment += f" Reviewed {doc.organization} letter dated {doc.service_on}. {doc.findings}"
                    plan += " " + doc.plan
            assessment += " " + _medication_note(chart, day, previous)
            appointment.reason_for_visit = reason
            objective = f"BP {sbp}/{dbp} mmHg, pulse {pulse} bpm, weight {display_measurement(weight, KG_PER_POUND)} lb."
            if previous_bp and not primary:
                objective += f" Prior office BP {previous_bp} mmHg."
            instructions = plan if reason == "Cough and nasal congestion" else (primary.goal + "." if primary else WELL_VISITS[(pid + j) % len(WELL_VISITS)][3])
            tests = []
            latest = j == len(chart.visits) - 1
            for c, problem in present:
                if not c.lab:
                    continue
                if c != primary and rng.random() > (.76 if latest else .30):
                    continue
                pending = latest and day <= as_of - 35 * DAY and rng.random() < .12
                result = None if pending else course.lab(c.code, day)
                tests.append((c, problem, result))
                plan += f" Requested {c.lab[0]}."
                if result:
                    prior_results.setdefault(c.lab[0], []).append((day, result))
            note = Encounter(patient_id=pid, appointment_id=appointment.id,
                visit_date=day, reason_for_visit=reason, subjective=concern, objective=objective,
                assessment=assessment, plan=plan, patient_instructions=(
                    instructions +
                    (" Watch for the office message with your results." if tests else "")), finalized_at=stamp)
            session.add(note)
            encounters.append((chart, note, vital, tests))
            if latest and present and rng.random() < .28:
                goal = CareGoal(patient_id=pid, title=present[0][0].goal,
                                target_date=as_of + rng.randint(14, 90) * DAY,
                                status="active", created_at=stamp)
                session.add(goal)
                goals.append((chart, goal))
            previous = day
            previous_bp = f"{sbp}/{dbp}"

        if not chart.visits or i < 6 or i % 4 == 0:
            # The two reference charts used for archive smoke checks have no
            # outstanding appointments in the original local seed.
            if pid in (1, 3) and chart.visits:
                continue
            if i < 6:
                day, slot = as_of, time(11 + i // 2, 30 * (i % 2))
            else:
                day, slot = calendar.reserve(as_of + rng.randint(1, 28) * DAY, rng)
            reason = "Establish care" if not chart.visits else (active[0][0].name + " follow-up" if active else "Routine visit")
            appointment = Appointment(patient_id=pid, scheduled_date=day, start_time=slot,
                                      duration_minutes=30, reason_for_visit=reason, status="scheduled")
            session.add(appointment)
            upcoming.append(appointment)

    session.flush()
    orders = []
    vital_links = []
    problem_links = []
    rng = Random(SEED + 189)
    escalations = 0
    for chart, note, vital, tests in encounters:
        linked = note.finalized_at - timedelta(minutes=10)
        vital_links.append(dict(encounter_id=note.id, vital_id=vital.id, linked_at=linked,
            **{field + "_at_link": getattr(vital, field) for field in VITAL_FIELDS}))
        for condition, problem in zip(chart.conditions, chart.problems):
            if problem.onset_date > note.visit_date:
                continue
            resolved = problem.resolved_date is not None and problem.resolved_date <= note.visit_date
            problem_links.append(dict(encounter_id=note.id, problem_id=problem.id, problem_name_at_link=problem.name,
                icd10_code_at_link=problem.icd10_code, icd10_release_at_link=problem.icd10_release,
                problem_status_at_link="resolved" if resolved else "active", linked_at=linked))
            if note.visit_date == chart.visits[-1].scheduled_date and condition.referral and rng.random() < .22:
                specialty, reason = condition.referral
                session.add(Referral(encounter_id=note.id, specialty=specialty, reason=reason,
                    priority="routine", status="requested", requested_at=linked))
        for c, problem, result in tests:
            name, reason = c.lab
            due = note.visit_date if result else note.visit_date + timedelta(days=(30, 60, 90)[chart.patient.id % 3])
            urgent = not result and due < as_of and escalations < 2
            if urgent:
                escalations += 1
                reason += f" On {as_of.isoformat()}, the clinician requested prompt collection after the monitoring date passed."
            order = LabOrder(encounter_id=note.id, due_on=due, test_name=name, priority="urgent" if urgent else "routine",
                             clinical_reason=reason, status="resulted" if result else "ordered",
                             ordered_at=linked, indications=[LabOrderIndication(**diagnosis_snapshot(problem))])
            session.add(order)
            if result:
                orders.append((order, note.visit_date, result))
    notes_by_patient = {}
    for chart, note, _, _ in encounters:
        notes_by_patient.setdefault(chart.patient.id, []).append(note)
    for chart in charts:
        for doc in chart.documents:
            if doc.kind != "Specialist consultation":
                continue
            onset = next(p.onset_date for c, p in zip(chart.conditions, chart.problems)
                         if c.code in CONSULTS and CONSULTS[c.code][3] == doc.reason)
            referring = [n for n in notes_by_patient.get(chart.patient.id, ())
                         if n.visit_date >= onset and 7 <= (doc.service_on - n.visit_date).days <= 270]
            if referring:
                visit = referring[-1]
                specialty = doc.title.removesuffix(" consultation")
                visit.plan += f" Refer to {specialty.lower()} for {doc.reason[0].lower() + doc.reason[1:]}"
                session.add(Referral(encounter_id=visit.id, specialty=specialty, reason=doc.reason,
                    priority="routine", status="completed", requested_at=visit.finalized_at - timedelta(minutes=5),
                    seen_on=doc.service_on, completed_at=_timestamp(doc.received_on), follow_up_summary=doc.plan))
    if vital_links:
        session.execute(insert(EncounterVital), vital_links)
    if problem_links:
        session.execute(insert(EncounterProblem), problem_links)
    for chart, goal in goals:
        session.add(CareGoalProgress(goal_id=goal.id, note="Discussed goal and planned follow-up.",
                                     recorded_at=goal.created_at + timedelta(minutes=1)))
        if rng.random() < .55:
            session.add(FollowUpTask(patient_id=chart.patient.id, care_goal_id=goal.id,
                                     title=goal.title, due_date=goal.target_date, status="open",
                                     created_at=goal.created_at + timedelta(minutes=2)))
    for appointment in upcoming:
        session.add(AppointmentStatusChange(appointment_id=appointment.id, previous_status=None,
                                             new_status="scheduled", changed_at=_timestamp(as_of, 7)))
    session.flush()
    _seed_appointment_requests(session, as_of)
    for order, day, result in orders:
        reported = _timestamp(day + timedelta(days=1))
        session.add(LabResult(lab_order_id=order.id, collected_on=day, result_text=result,
                              reported_at=reported,
                              released_at=reported + timedelta(hours=1) if (as_of - day).days > 90 or rng.random() < .85 else None))
    seed_chart_backgrounds(session, as_of=as_of)
    if browser_index_patient is not None:
        _reference_documents(session, browser_index_patient.id, as_of)
    session.flush()
    # A reviewed selection of fictional outside documents is patient-visible.
    for doc in session.scalars(select(OutsideRecord)):
        if doc.kind == "Outside laboratory report" or (doc.kind == "Specialist consultation" and doc.patient_id % 3 == 1):
            doc.shared_on = doc.received_on
    latest_visits = session.execute(select(Encounter.patient_id, func.max(Encounter.visit_date)).group_by(Encounter.patient_id))
    seeded_application = False
    for pid, last_visit in sorted(latest_visits):
        if last_visit > as_of - 3 * DAY:
            continue
        issued = last_visit + 2 * DAY
        amount = (15, 20, 25, 30)[pid % 4]
        paid = pid % 3 != 0
        # Released financial records reconcile to the same charges and credits used by Billing.
        patient = session.get(Patient, pid)
        if pid % 7:
            session.add(InsuranceCoverage(patient_id=pid, payer=("Blue Ridge Health Plan" if pid % 2 else "Piedmont Choice"),
                                          member_id=f"DEMO-{pid:07d}", group_number="DEMO-PC", relationship="self",
                                          subscriber=f"{patient.first_name} {patient.last_name}", effective_on=last_visit, revision=1))
        if pid % 5 == 0:
            session.add(FinancialDocument(patient_id=pid, issued_on=issued, title="Office visit statement",
                                          body=f"Service date {last_visit}. Visit copay ${amount}.00. Pending account review.",
                                          shared_on=None))
            continue
        insured = pid % 7 != 0
        patient_share = amount + (35 if pid == 1 else 0)
        charges = [("charge", "Primary care office visit", 145 if insured else patient_share)]
        if insured:
            charges.extend([("adjustment", "Contracted rate adjustment", 40),
                            ("insurance", "Health plan payment", 105 - patient_share)])
        if paid:
            charges.append(("payment", "Primary care office visit · patient payment", amount))
        for kind, description, dollars in charges:
            session.add(BillingEntry(patient_id=pid, service_on=last_visit, posted_on=issued, kind=kind,
                                     reference=f"seed-visit-{kind}", description=description, amount_cents=dollars * 100))
        if not seeded_application and pid > 3 and not paid:
            session.add(AssistanceApplication(patient_id=pid, household_size=2, annual_income=27000,
                        note="My work hours changed. I would like help with my visit balance.", submitted_on=as_of,
                        status="pending", award_cents=0))
            seeded_application = True
    seed_vaccination_history(session, as_of=as_of)
    # The reference enrichments above also attach terminology codes to the
    # regimens. Sign a snapshot of the list as it appeared on the visit date.
    signed_lists = [(note, chart.medications) for chart, note, _, _ in encounters]
    if browser_index_patient is not None:
        pid = browser_index_patient.id
        jordan_note = session.scalars(select(Encounter).where(Encounter.patient_id == pid)).one()
        jordan_vital = session.scalars(select(Vital).where(Vital.patient_id == pid, Vital.recorded_on == jordan_note.visit_date)).one()
        linked = jordan_note.finalized_at - timedelta(minutes=5)
        session.add(EncounterVital(encounter_id=jordan_note.id, vital_id=jordan_vital.id, linked_at=linked,
                    **{field + "_at_link": getattr(jordan_vital, field) for field in VITAL_FIELDS}))
        for problem in session.scalars(select(Problem).where(Problem.patient_id == pid)):
            session.add(EncounterProblem(encounter_id=jordan_note.id, problem_id=problem.id, linked_at=linked,
                        problem_name_at_link=problem.name, icd10_code_at_link=problem.icd10_code,
                        icd10_release_at_link=problem.icd10_release, problem_status_at_link=problem.status))
        signed_lists.append((jordan_note, session.scalars(select(Medication).where(Medication.patient_id == pid)).all()))
    medication_links = []
    for note, medications in signed_lists:
        for med in medications:
            if med.start_date > note.visit_date or (med.end_date and med.end_date < note.visit_date):
                continue
            snapshot = {field + "_at_link": getattr(med, field) for field in MEDICATION_FIELDS}
            snapshot.update(status_at_link="active", end_date_at_link=None,
                            instructions_at_link=None if med.end_date else med.instructions)
            indications = [dict(problem_id=x.problem_id, problem_name=x.problem_name, icd10_code=x.icd10_code,
                                icd10_release=x.icd10_release) for x in med.indications]
            medication_links.append(dict(encounter_id=note.id, medication_id=med.id,
                linked_at=note.finalized_at - timedelta(minutes=10), indications_at_link=indications, **snapshot))
    if medication_links:
        session.execute(insert(EncounterMedication), medication_links)


def extend_browser_population() -> None:
    """Extend only the fixed, freshly created tab-local demonstration dataset."""
    import sys
    from backend.database import engine
    from backend.lab_demo_seed import seed_lab_checkouts

    if sys.platform != "emscripten" or engine.dialect.name != "sqlite" or engine.url.database not in (None, "", ":memory:"):
        raise RuntimeError("Population extension is restricted to the browser demo")
    with Session(engine) as session:
        patients = session.scalars(select(Patient).order_by(Patient.id)).all()
        if [(p.first_name, p.last_name) for p in patients] != [
            ("Jordan", "Lee"), ("Maria", "Thompson"), ("Devin", "Brooks")
        ]:
            raise RuntimeError("Expected the original three reference charts")
        add_clinic_population(session, as_of=date.today(), reference_patients=tuple(patients[1:]),
                              browser_index_patient=patients[0])
        seed_lab_checkouts(session, reference_ids=[p.id for p in patients])
        if session.scalar(select(func.count()).select_from(Patient)) != POPULATION_SIZE:
            raise RuntimeError("Synthetic patient population did not initialize")
        session.commit()
