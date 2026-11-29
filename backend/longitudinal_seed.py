"""Calendar, serial observations and outside correspondence for fictional charts."""
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time, timedelta
from random import Random

from backend.models import OutsideRecord

DAY = timedelta(days=1)


def anniversary(day: date, year: int) -> date:
    return day.replace(year=year, day=min(day.day, monthrange(year, day.month)[1]))


class ClinicCalendar:
    """Reserve nonoverlapping half-hour slots around the existing demo schedule."""

    def __init__(self, existing):
        self.booked = defaultdict(list)
        for day, hour, duration in existing:
            start = hour.hour * 60 + hour.minute
            self.booked[day].append((start, start + duration))

    def reserve(self, day, rng, *, latest=None):
        slots = [minutes for minutes in range(8 * 60, 17 * 60, 30) if minutes != 12 * 60]
        rng.shuffle(slots)
        while latest is None or day <= latest:
            # The practice holds Saturday clinics and is closed on Sundays.
            if day.weekday() != 6:
                for start in slots:
                    if all(end <= start or begin >= start + 30 for begin, end in self.booked[day]):
                        self.booked[day].append((start, start + 30))
                        return day, time(start // 60, start % 60)
            day += DAY
        return None


def visit_slots(patient, as_of, chronic_count, calendar, rng):
    age_limit = anniversary(patient.date_of_birth, patient.date_of_birth.year + 18)
    oldest = max(age_limit, anniversary(as_of, as_of.year - 7))
    if patient.id == 3:
        tenure = 8  # Devin has just completed intake.
    elif patient.id == 2:
        tenure = (as_of - oldest).days
    elif patient.id % 17 == 4:
        return []  # Transferred chart; intake is booked separately.
    else:
        tenure = rng.choice((rng.randint(3, 23), rng.randint(90, 700),
                             rng.randint(700, 1500), rng.randint(1500, 2555)))
    first = min(as_of - DAY, max(oldest, as_of - tenure * DAY))
    # A birthday today can precede the first available adult-clinic slot.
    if first < age_limit:
        return []
    last = max(first, as_of - rng.randint(35, 115) * DAY)
    days = [first]
    if chronic_count and (last - first).days >= 120 and (patient.id == 2 or rng.random() < .55):
        days.append(first + rng.randint(35, 68) * DAY)
    while True:
        interval = rng.randint(125, 255) if chronic_count else rng.randint(290, 510)
        day = days[-1] + interval * DAY
        if day > last - 60 * DAY:
            break
        days.append(day)
    if last - days[-1] >= 60 * DAY:
        days.append(last)
    slots = []
    for day in days:
        slot = calendar.reserve(day, rng, latest=as_of - DAY)
        if slot:
            slots.append(slot)
    return slots


@dataclass(frozen=True)
class Series:
    start: float
    change: float
    noise: float
    low: float
    high: float


# Individual variation is drawn once. Small visit-to-visit variations are
# superimposed on a personal course, including stable and rising courses.
LAB_SERIES = {
    "I10": (.70, 1.13, -.04, .15, .035, .55, 1.55),
    "E78.5": (115, 177, -38, 12, 5, 65, 195),
    "E11.9": (6.7, 8.7, -1.25, .65, .16, 5.9, 9.8),
    "E03.9": (2.1, 6.2, -2.4, .6, .25, .7, 7.3),
    "D50.9": (10.0, 11.8, -.45, 2.0, .23, 9.3, 14.1),
    "E55.9": (14, 23, -2, 12, 1.5, 10, 39),
    "R73.03": (5.8, 6.2, -.25, .25, .09, 5.5, 6.4),
}


class Course:
    def __init__(self, patient_id, first, as_of, hypertension, weight):
        self.patient_id = patient_id
        self.first = first
        self.as_of = as_of
        self.series = {}
        rng = Random(14701 + patient_id)
        for key, (lo, hi, down, up, noise, floor, ceiling) in LAB_SERIES.items():
            self.series[key] = Series(rng.uniform(lo, hi), rng.uniform(down, up), noise, floor, ceiling)
        self.series["sbp"] = Series(rng.randint(137, 155) if hypertension else rng.randint(109, 128),
                                    rng.uniform(-18, 4) if hypertension else rng.uniform(-4, 5), 4, 96, 170)
        self.series["dbp"] = Series(rng.randint(82, 94) if hypertension else rng.randint(66, 80),
                                    rng.uniform(-10, 2) if hypertension else rng.uniform(-3, 3), 3, 55, 104)
        self.series["weight"] = Series(weight, rng.uniform(-5, 5), .8, 40, 190)
        self.series["pulse"] = Series(rng.randint(62, 84), rng.uniform(-4, 4), 4, 50, 100)
        self.regimens = {}
        self.response = rng.uniform(.55, 1.15)
        self.series["hdl"] = Series(rng.randint(39, 67), rng.uniform(-2, 3), 2, 32, 80)
        self.series["potassium"] = Series(rng.uniform(3.8, 4.7), rng.uniform(-.1, .1), .12, 3.4, 5.0)

    def set_regimens(self, medications):
        # A recorded change affects subsequent observations gradually. A
        # patient's underlying course and measurement variability still apply.
        effects = {
            "Metformin": ("E11.9", .55, 100), "Atorvastatin": ("E78.5", 24, 70),
            "Levothyroxine": ("E03.9", 1.1, 65), "Amlodipine": ("sbp", 8, 35),
            "Lisinopril": ("sbp", 8, 35), "Losartan": ("sbp", 8, 35),
            "Rosuvastatin": ("E78.5", 24, 70), "Ferrous sulfate": ("D50.9", -1.2, 100),
            "Cholecalciferol": ("E55.9", -7, 90),
        }
        for med in medications:
            if med.name not in effects:
                continue
            key, effect, days = effects[med.name]
            if med.end_date:
                effect *= .65
            entry = (med.start_date, med.end_date, effect * self.response, days)
            self.regimens.setdefault(key, []).append(entry)
            if key == "sbp":
                self.regimens.setdefault("dbp", []).append((entry[0], entry[1], entry[2] / 2, days))

    def value(self, key, day):
        line = self.series[key]
        rng = Random(f"{self.patient_id}/{key}/{day}")
        elapsed = (day - self.first).days
        fraction = min(1, max(0, elapsed / max(180, (self.as_of - self.first).days)))
        value = line.start + line.change * fraction + rng.uniform(-line.noise, line.noise)
        for start, end, effect, days in self.regimens.get(key, ()):
            ramp = max(0, min(1, (day - start).days / days))
            if end and day > end:
                ramp *= max(0, 1 - (day - end).days / days)
            value -= effect * ramp
        return max(line.low, min(line.high, value))

    def lab(self, code, day):
        value = self.value(code, day)
        if code == "I10":
            return f"Creatinine {value:.2f} mg/dL; potassium {self.value('potassium', day):.1f} mmol/L."
        if code == "E78.5":
            return f"LDL {value:.0f} mg/dL; HDL {self.value('hdl', day):.0f} mg/dL."
        if code == "D50.9":
            return f"Hemoglobin {value:.1f} g/dL; MCV {round(77 + (value - 10) * 2)} fL."
        return {"E11.9": f"Hemoglobin A1c {value:.1f}%.", "R73.03": f"Hemoglobin A1c {value:.1f}%.",
                "E03.9": f"TSH {value:.2f} mIU/L.", "E55.9": f"25-hydroxy vitamin D {value:.0f} ng/mL."}[code]


PRIMARY_OFFICES = (
    ("Willow Bend Family Medicine", "Avery Sloan, DO"),
    ("Juniper Row Primary Care", "Ellis Morrow, MD"),
    ("Alder Vale Community Clinic", "Robin Ames, PA-C"),
    ("Pine Hollow Internal Medicine", "Mara Bell, MD"),
    ("Cedar Brook Family Practice", "Lee Corbin, FNP"),
)
# Specialty, source, signer, reason, observations and handoff from that consult.
CONSULTS = {
    "E11.9": ("Ophthalmology", "Birch Lane Eye Group", "J. Hale, MD",
              "Dilated retinal examination for established diabetes.",
              "Maculae flat. No microaneurysms or retinal hemorrhages in either eye.",
              "Return for dilated follow-up in one year. Copy of examination sent to primary care."),
    "M17.11": ("Physical therapy", "Laurel Step Rehabilitation", "M. Ross, DPT",
               "Right knee pain limits stair climbing.",
               "Step-down reproduces medial knee discomfort. Uses the railing for descent. Demonstrated sit-to-stand exercises without increased pain.",
               "Continue the home exercise program. Reassess stair tolerance in primary care."),
    "M54.50": ("Physical therapy", "Laurel Step Rehabilitation", "D. Navarro, DPT",
               "Back pain with prolonged sitting.",
               "Lumbar flexion limited by discomfort. Lower-extremity strength symmetric. Able to demonstrate the home mobility sequence.",
               "Try brief movement breaks and bring the activity log to the next visit."),
    "G47.33": ("Sleep medicine", "Ash Grove Sleep Center", "E. Rowan, MD",
               "Mask leak and fragmented sleep on positive airway pressure.",
               "Device download showed intermittent large leak. Patient reproduced the poor seal with the usual mask in clinic.",
               "Refitted mask. Sleep clinic will review a repeat download; PCP to ask about comfort."),
    "G43.909": ("Neurology", "Meadow Branch Neurology", "T. Wren, MD",
                "Recurrent headaches affecting work and home routines.",
                "Episodes last several hours with light sensitivity. Between attacks, visual fields and limb strength intact on examination.",
                "Keep a diary of headache days and missed activities for the next review."),
    "J45.909": ("Pulmonology", "Fieldstone Pulmonary Group", "R. Hart, MD",
                "Interval wheezing and review of inhaler use.",
                "Lungs clear at rest. Patient demonstrated inhaler technique; timing of inhalation reviewed.",
                "Record nighttime symptoms and bring inhalers to the next primary care review."),
    "K21.9": ("Gastroenterology", "Copper Elm Digestive Care", "N. Baird, MD",
              "Recurrent post-meal heartburn.",
              "Symptoms most noticeable after a late evening meal. Denied dysphagia, melena or unintentional weight loss at this evaluation.",
              "Track breakthrough symptoms and review medication timing with primary care."),
    "L30.9": ("Dermatology", "Silver Birch Dermatology", "F. Ames, MD",
              "Itchy patches recur after exposure to fragranced products.",
              "Dry erythematous patches in the antecubital folds. No drainage or crusting today.",
              "Use a fragrance-free moisturizer and document exposures before the next flare."),
    "G56.01": ("Hand therapy", "Laurel Step Rehabilitation", "K. Chen, OTR/L",
               "Intermittent right hand numbness with repetitive tasks.",
               "No visible thenar wasting. Discussed wrist posture and fitted a neutral night splint.",
               "Report persistent numbness or loss of grip. Review response to night splinting."),
}


def transfer_documents(chart, course, intake, as_of, rng):
    """Build records only from facts documented by the service date."""
    transfer = min(intake, as_of) - rng.randint(1, 5) * DAY
    service = transfer - rng.randint(12, 72) * DAY
    office, author = rng.choice(PRIMARY_OFFICES)
    known = [(c, p) for c, p in zip(chart.conditions, chart.problems)
             if p.onset_date <= service and (p.resolved_date is None or service < p.resolved_date)]
    names = ", ".join(c.name.lower() for c, _ in known)
    meds = [m for m in chart.medications if m.start_date <= service and (m.end_date is None or m.end_date >= service)]
    regimen = ", ".join(f"{m.name} {m.dose} {m.frequency.lower()}" for m in meds)
    findings = (f"Followed here for {names}." if names else "No ongoing condition identified on the last problem-list review.")
    findings += (f" Medication reconciliation at that visit: {regimen}." if meds else
                 " No standing prescription documented on the medication list supplied.")
    findings += f" Office BP {round(course.value('sbp', service))}/{round(course.value('dbp', service))} mmHg."
    reason, plan = rng.choice((
        ("Changing primary care after moving closer to the receiving practice.", "Review dates of preventive services and reconcile prescriptions at intake."),
        ("Transferring care after a change in insurance network.", "Confirm medication access under the new plan and update the pharmacy at intake."),
        ("Patient requested continuity records when the previous clinician retired.", "Compare the enclosed list with the bottles in use at home. Patient keeps a copy of prior results."),
        ("Patient requested a practice closer to home for ongoing care.", "Review outstanding follow-up needs with the receiving clinician at the first appointment."),
    ))
    common = dict(patient_id=chart.patient.id, organization=office, author=author, received_on=transfer)
    documents = [OutsideRecord(**common, kind="Primary care transfer", title="Last primary care visit and transfer summary",
                               service_on=service, reason=reason, findings=findings, plan=plan)]
    candidates = [c for c, p in known if c.lab and p.onset_date <= service - 14 * DAY]
    if candidates:
        c = rng.choice(candidates)
        draw = service - 10 * DAY
        baseline = course.lab(c.code, draw)
        documents.append(OutsideRecord(**common, kind="Outside laboratory report", title=c.lab[0],
            service_on=draw, reason=c.lab[1] + ".", findings=baseline, plan="Result filed with the sending clinician and included in the transfer packet."))
    options = [(c, p) for c, p in zip(chart.conditions, chart.problems)
               if c.code in CONSULTS and p.onset_date <= as_of - 32 * DAY]
    if options and (chart.patient.id == 2 or rng.random() < .72):
        c, p = rng.choice(options)
        # Some consultations belong to the transfer packet; others arrive years later.
        target = rng.choice([service, as_of - rng.randint(22, 370) * DAY])
        consult = max(p.onset_date + 10 * DAY, target - rng.randint(3, 28) * DAY)
        received = max(transfer, consult + rng.randint(1, 7) * DAY)
        specialty, practice, signer, question, exam, followup = CONSULTS[c.code]
        documents.append(OutsideRecord(patient_id=chart.patient.id, kind="Specialist consultation",
            title=specialty + " consultation", organization=practice, author=signer,
            service_on=consult, received_on=received, reason=question, findings=exam, plan=followup))
    return documents


# A concrete patient report and an agreed next step for visits without a new
# prescription. Rotate through a patient's own concerns across preventive visits.
WELL_VISITS = (
    ("Sleep and daily routine", "Often goes to bed at different times and feels tired after a short night.",
     "Sleep varies with bedtime; no unintended daytime sleep episodes reported.",
     "Keep a two-week sleep diary and bring it if fatigue persists."),
    ("Preventive care review", "Brought a vaccination card and asked which entries the office has on file.",
     "Preventive history reviewed; some dates still need confirmation.",
     "Send the missing vaccination dates so the chart can be reconciled."),
    ("Physical activity review", "Has been trying shorter, more frequent walks and wants to keep that routine.",
     "Reports being able to walk the usual route without chest discomfort or unusual breathlessness.",
     "Record weekly walking time and discuss barriers at the next routine visit."),
    ("Interval health review", "Brought a family history update and asked how to keep it current.",
     "Reviewed the available family history together; ages at diagnosis are incomplete.",
     "Ask relatives about ages at diagnosis and send an update through the portal."),
)
FUNCTION = {
    "M17.11": ("Using the railing going downstairs", "Can rise from the kitchen chair without pushing off",
               "Record which stairs still require the railing."),
    "G43.909": ("Lost part of a workday to a headache", "Has been recording headache days on a calendar",
                "Bring the calendar so headache days and missed activities can be compared."),
    "M54.50": ("Sitting through long car rides is uncomfortable", "Short standing breaks have helped on longer rides",
               "Track sitting tolerance and continue the home mobility routine."),
    "G47.33": ("Mask movement sometimes interrupts sleep", "Can usually reseat the mask without removing it",
               "Bring the mask and device download to sleep follow-up."),
    "J45.909": ("Cold air occasionally brings on wheezing", "Has started noting nights when coughing interrupts sleep",
                "Bring all inhalers and the nighttime symptom log for review."),
    "K21.9": ("Heartburn recurs after late meals", "Has recorded which evening meals precede symptoms",
              "Bring the diary and note any swallowing difficulty."),
    "F41.9": ("Worry makes it hard to settle at night", "Has been using a short wind-down routine on stressful days",
              "Track sleep and the effect of worry on usual activities."),
    "F32.A": ("Some days it is difficult to start routine tasks", "Has resumed one regular activity with a friend",
              "Review energy, interest and ability to complete usual activities at follow-up."),
    "J30.9": ("Congestion is worse when the windows are open", "Has been keeping track of outdoor triggers",
              "Record troublesome days and whether medication was needed."),
    "G56.01": ("Hand tingling sometimes wakes the patient", "Has been tracking tasks that bring on right hand tingling",
               "Review nighttime symptoms and any change in grip at follow-up."),
    "K58.9": ("Abdominal discomfort varies with meal timing", "Has begun noting symptoms alongside meals",
              "Bring the food and symptom diary for review."),
}
