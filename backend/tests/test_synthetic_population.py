"""Invariants for the generated fictional clinic population."""
from collections import defaultdict
from datetime import date
from unittest import TestCase, skipUnless
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.icd10_catalog import CATALOG_PATH, lookup_code
from backend.models import (
    Base, AssistanceApplication, BillingEntry, FinancialDocument, InsuranceCoverage, Patient, Problem, Medication, MedicationIndication,
    Appointment, AppointmentChangeRequest, AppointmentStatusChange, Encounter, EncounterProblem,
    Vital, CareGoal, FollowUpTask, EncounterMedication, EncounterVital, OutsideRecord, Referral, LabOrder, LabOrderIndication, LabResult, PatientBackground, ImagingReport, Immunization,
)
from backend.synthetic_population import ADDITIONAL_CONDITIONS, CONDITIONS, POPULATION_SIZE, add_clinic_population
from backend.clinical_reference import reference_code
from backend.vaccine_seed import MEDICATION_NAMES, VACCINE_CODES


AS_OF = date(2026, 11, 25)


class SyntheticPopulationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(cls.engine)
        with Session(cls.engine) as session:
            refs = [
                Patient(first_name="Jordan", last_name="Lee", date_of_birth=date(1984, 3, 12),
                        sex_at_birth="unknown"),
                Patient(first_name="Maria", last_name="Thompson", date_of_birth=date(1957, 8, 24),
                        sex_at_birth="unknown"),
                Patient(first_name="Devin", last_name="Brooks", date_of_birth=date(2001, 11, 5),
                        sex_at_birth="unknown"),
            ]
            session.add_all(refs)
            session.flush()
            add_clinic_population(session, as_of=AS_OF, reference_patients=tuple(refs))
            session.commit()

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def test_prior_year_billing_uses_documented_visits_and_reconciles(self):
        with Session(self.engine) as session:
            entries = session.scalars(select(BillingEntry)).all()
            visits = set(session.execute(select(Encounter.patient_id, Encounter.visit_date)
                                         .where(Encounter.finalized_at.is_not(None))).all())
            totals = defaultdict(int)
            years = defaultdict(set)
            for entry in entries:
                self.assertIn((entry.patient_id, entry.service_on), visits)
                self.assertLessEqual(entry.service_on, entry.posted_on)
                self.assertLessEqual(entry.posted_on, AS_OF)
                years[entry.patient_id].add(entry.service_on.year)
                totals[entry.patient_id, entry.service_on.year] += (
                    entry.amount_cents if entry.kind == "charge" else -entry.amount_cents
                )
            self.assertTrue(any(len(history) > 1 for history in years.values()))
            for patient_id, history in years.items():
                for year in history - {max(history)}:
                    self.assertEqual(totals[patient_id, year], 0)

    def test_every_chart_has_an_account_and_each_signed_visit_is_accounted_for(self):
        with Session(self.engine) as session:
            patients = set(session.scalars(select(Patient.id)))
            documents = session.scalars(select(FinancialDocument)).all()
            registrations = [row for row in documents if row.title == "Billing account registration"]
            self.assertEqual(len(registrations), len(patients))
            self.assertEqual({row.patient_id for row in registrations}, patients)
            self.assertTrue(all(row.shared_on == row.issued_on <= AS_OF for row in registrations))
            visits = set(session.execute(select(Encounter.patient_id, Encounter.visit_date)
                         .where(Encounter.finalized_at.is_not(None))).all())
            charges = session.scalars(select(BillingEntry).where(BillingEntry.kind == "charge")).all()
            billed = {(row.patient_id, row.service_on) for row in charges}
            pending = {(row.patient_id, row.issued_on) for row in documents if row.title == "Insurance review in progress"}
            self.assertEqual(visits, billed | pending)
            self.assertFalse(billed & pending)
            self.assertTrue(patients - {pid for pid, _ in visits})
            self.assertEqual(len(charges), len(billed))
            covered = set(session.scalars(select(InsuranceCoverage.patient_id)))
            plan_payments = set(session.scalars(select(BillingEntry.patient_id).where(BillingEntry.kind == "insurance")))
            self.assertTrue(plan_payments <= covered < patients)
            applications = session.scalars(select(AssistanceApplication)).all()
            self.assertEqual({a.status for a in applications}, {"pending", "approved", "declined"})
            awards = dict(session.execute(select(BillingEntry.patient_id, BillingEntry.amount_cents)
                          .where(BillingEntry.kind == "assistance")).all())
            self.assertEqual(awards, {a.patient_id: a.award_cents for a in applications if a.status == "approved"})

    def test_pending_change_requests_match_distinct_upcoming_bookings(self):
        with Session(self.engine) as session:
            rows = session.execute(
                select(AppointmentChangeRequest, Appointment, AppointmentStatusChange)
                .join(Appointment, Appointment.id == AppointmentChangeRequest.appointment_id)
                .join(AppointmentStatusChange, AppointmentStatusChange.appointment_id == Appointment.id)
                .order_by(AppointmentChangeRequest.created_at)
            ).all()
            self.assertEqual([r.kind for r, _, _ in rows], ["reschedule", "cancel", "reschedule", "cancel"])
            self.assertEqual(len({r.patient_id for r, _, _ in rows}), 4)
            for request, visit, booking in rows:
                self.assertEqual(request.patient_id, visit.patient_id)
                self.assertEqual((request.status, visit.status), ("pending", "scheduled"))
                self.assertIsNone(request.reviewed_at)
                self.assertLess(booking.changed_at, request.created_at)
                self.assertLess(request.created_at.date(), AS_OF)
                self.assertGreaterEqual(visit.scheduled_date, AS_OF)

    def test_demo_checkout_visits_end_without_closing_orders_or_reseeding(self):
        from backend.lab_demo_seed import seed_lab_checkouts
        from backend.lab_desk import check_out, desk_queue
        from backend.models import LabVisit

        class ClinicDate(date):
            @classmethod
            def today(cls):
                return AS_OF

        self.enterContext(patch("backend.lab_demo_seed.date", ClinicDate))
        self.enterContext(patch("backend.lab_desk.date", ClinicDate))
        with Session(self.engine) as session:
            seed_lab_checkouts(session, reference_ids=[1, 2, 3])
            visits = [p for p in desk_queue(session) if p.visit_id]
            self.assertEqual(len(visits), 2)
            for patient in visits:
                self.assertNotIn(patient.patient_id, {1, 2, 3})
                self.assertTrue(patient.orders)
                visit = session.get(LabVisit, patient.visit_id)
                for item in patient.orders:
                    order = session.get(LabOrder, item.order_id)
                    self.assertEqual(order.specimen_collected_on, AS_OF)
                    self.assertLessEqual(item.due_on, AS_OF)
                    self.assertEqual(order.collected_by, visit.checked_in_by)
                    self.assertEqual(order.status, "ordered")
                check_out(session, visit.id, visit.checked_in_by)
            self.assertFalse(any(p.visit_id for p in desk_queue(session)))
            self.assertTrue(any(p.orders for p in desk_queue(session)))

    def test_population_and_longitudinal_coverage(self):
        with Session(self.engine) as session:
            patients = session.scalars(select(Patient)).all()
            ids = {p.id for p in patients}
            self.assertEqual(len(patients), POPULATION_SIZE)
            self.assertEqual(len({(p.first_name, p.last_name) for p in patients}), POPULATION_SIZE)
            seen = {p.patient_id for p in session.scalars(select(Encounter))}
            self.assertEqual({p.patient_id for p in session.scalars(select(Vital))}, seen)
            scheduled_intakes = {a.patient_id for a in session.scalars(select(Appointment).where(
                Appointment.status == "scheduled", Appointment.reason_for_visit == "Establish care"))}
            self.assertEqual(ids - seen, scheduled_intakes)
            self.assertGreater(len(scheduled_intakes), 10)
            ages = [AS_OF.year - p.date_of_birth.year -
                    ((AS_OF.month, AS_OF.day) < (p.date_of_birth.month, p.date_of_birth.day))
                    for p in patients]
            self.assertTrue(all(18 <= age <= 94 for age in ages))
            self.assertGreaterEqual(max(ages), 85)
            self.assertLessEqual(min(ages), 21)
            problems = session.scalars(select(Problem)).all()
            active_ids = {p.patient_id for p in problems if p.status == "active"}
            self.assertGreater(len(active_ids), 180)
            self.assertGreater(len(ids - active_ids), 40)
            self.assertGreaterEqual(len({p.icd10_code for p in problems}), 12)
            self.assertTrue(any(p.status == "resolved" for p in problems))

    def test_direct_history_and_dated_imports(self):
        with Session(self.engine) as session:
            patients = {p.id: p for p in session.scalars(select(Patient))}
            visits = defaultdict(list)
            for note in session.scalars(select(Encounter).order_by(Encounter.visit_date)):
                visits[note.patient_id].append(note)
                patient = patients[note.patient_id]
                self.assertGreaterEqual(note.visit_date, patient.date_of_birth.replace(year=patient.date_of_birth.year + 18))
                self.assertGreaterEqual(note.visit_date, AS_OF.replace(year=AS_OF.year - 7))
            self.assertEqual(visits[2][0].visit_date, AS_OF.replace(year=AS_OF.year - 7))
            self.assertGreater(len(visits[2]), 7)
            self.assertEqual(len(visits[3]), 1)
            documents = session.scalars(select(OutsideRecord)).all()
            handoffs = {d.patient_id: d for d in documents if d.kind == "Primary care transfer"}
            self.assertEqual(set(handoffs), set(patients))
            for row in documents:
                self.assertLessEqual(patients[row.patient_id].date_of_birth, row.service_on)
                self.assertLessEqual(row.service_on, row.received_on)
                self.assertLessEqual(row.received_on, AS_OF)
                self.assertTrue(row.organization and row.author and row.findings and row.plan)
            for pid, history in visits.items():
                self.assertLessEqual(handoffs[pid].received_on, history[0].visit_date)
            self.assertTrue({"Primary care transfer", "Specialist consultation", "Emergency department summary",
                             "Outside laboratory report"} <= {d.kind for d in documents})
            linked = session.execute(select(Referral, Encounter).join(Encounter, Referral.encounter_id == Encounter.id)
                                     .where(Referral.status == "completed")).all()
            self.assertGreater(len(linked), 10)
            for referral, encounter in linked:
                self.assertLess(encounter.visit_date, referral.seen_on)
                self.assertTrue(any(d.patient_id == encounter.patient_id and d.service_on == referral.seen_on
                                    and d.plan == referral.follow_up_summary for d in documents))

    def test_follow_up_tasks_postdate_the_goal(self):
        with Session(self.engine) as session:
            tasks = session.execute(select(FollowUpTask, CareGoal).join(CareGoal, FollowUpTask.care_goal_id == CareGoal.id)).all()
            self.assertTrue(tasks)
            for task, goal in tasks:
                self.assertGreaterEqual(task.created_at, goal.created_at)

    def test_historical_notes_match_vitals_and_regimens_on_that_day(self):
        with Session(self.engine) as session:
            notes = {n.id: n for n in session.scalars(select(Encounter))}
            vitals = {v.id: v for v in session.scalars(select(Vital))}
            meds = {m.id: m for m in session.scalars(select(Medication))}
            historical = False
            for link in session.scalars(select(EncounterMedication)):
                note, med = notes[link.encounter_id], meds[link.medication_id]
                self.assertEqual(note.patient_id, med.patient_id)
                self.assertLessEqual(med.start_date, note.visit_date)
                if med.end_date:
                    historical = True
                    self.assertLessEqual(note.visit_date, med.end_date)
                    self.assertIsNone(link.instructions_at_link)
                self.assertIsNone(link.end_date_at_link)
                self.assertEqual(link.status_at_link, "active")
                self.assertEqual(link.rxnorm_cui_at_link, med.rxnorm_cui)
            self.assertTrue(historical)
            for link in session.scalars(select(EncounterVital)):
                note, vital = notes[link.encounter_id], vitals[link.vital_id]
                self.assertEqual(note.patient_id, vital.patient_id)
                self.assertEqual(vital.recorded_on, note.visit_date)
                self.assertIn(f"{vital.systolic_bp}/{vital.diastolic_bp}", note.objective)
            # The old diabetes regimen appears in the signed intake and the
            # change is documented at a subsequent visit.
            notes_maria = [n for n in notes.values() if n.patient_id == 2]
            self.assertTrue(any("Metformin changed from" in n.assessment for n in notes_maria))
            self.assertTrue(any("Previous measurement" in n.assessment for n in notes_maria))

    def test_associations_are_same_patient_and_use_recorded_codes(self):
        with Session(self.engine) as session:
            problems = {p.id: p for p in session.scalars(select(Problem))}
            meds = {m.id: m for m in session.scalars(select(Medication))}
            notes = {n.id: n for n in session.scalars(select(Encounter))}
            orders = {o.id: o for o in session.scalars(select(LabOrder))}
            linked_meds = set()
            for link in session.scalars(select(MedicationIndication)):
                p = problems[link.problem_id]
                self.assertEqual(meds[link.medication_id].patient_id, p.patient_id)
                self.assertEqual(link.icd10_code, p.icd10_code)
                linked_meds.add(link.medication_id)
            self.assertEqual(linked_meds, set(meds))
            linked_orders = set()
            for link in session.scalars(select(LabOrderIndication)):
                p = problems[link.problem_id]
                self.assertEqual(notes[orders[link.lab_order_id].encounter_id].patient_id, p.patient_id)
                self.assertEqual(link.icd10_code, p.icd10_code)
                linked_orders.add(link.lab_order_id)
            self.assertEqual(linked_orders, set(orders))
            for link in session.scalars(select(EncounterProblem)):
                self.assertEqual(notes[link.encounter_id].patient_id, problems[link.problem_id].patient_id)
                self.assertEqual(link.icd10_code_at_link, problems[link.problem_id].icd10_code)
            self.assertGreater(len(meds), 100)
            self.assertGreater(len(orders), 80)

    def test_chronology_and_no_double_bookings(self):
        with Session(self.engine) as session:
            appointments = {a.id: a for a in session.scalars(select(Appointment))}
            slots = {(a.scheduled_date, a.start_time) for a in appointments.values()}
            self.assertEqual(len(slots), len(appointments))
            for note in session.scalars(select(Encounter)):
                a = appointments[note.appointment_id]
                self.assertEqual(note.visit_date, a.scheduled_date)
                self.assertEqual(note.patient_id, a.patient_id)
                self.assertEqual(a.status, "completed")
                self.assertLess(note.visit_date, AS_OF)
            for result in session.scalars(select(LabResult)):
                self.assertLessEqual(result.collected_on, result.reported_at.date())
                if result.released_at is not None:
                    self.assertLessEqual(result.reported_at, result.released_at)
            for vital in session.scalars(select(Vital)):
                self.assertGreater(vital.systolic_bp, vital.diastolic_bp)
                self.assertLess(vital.recorded_on, AS_OF)
            statuses = {}
            for change in session.scalars(select(AppointmentStatusChange).order_by(
                    AppointmentStatusChange.appointment_id, AppointmentStatusChange.changed_at)):
                statuses.setdefault(change.appointment_id, []).append(change.new_status)
            for a in appointments.values():
                expected = ["scheduled", "checked_in", "completed"] if a.status == "completed" else ["scheduled"]
                self.assertEqual(statuses[a.id], expected)

    @skipUnless(CATALOG_PATH.exists(), "Prepare the pinned ICD-10-CM catalog to verify reference titles")
    def test_condition_codes_and_titles_exist_in_official_catalog(self):
        for condition in (*CONDITIONS, *ADDITIONAL_CONDITIONS):
            with self.subTest(code=condition.code):
                code = lookup_code(condition.code)
                self.assertEqual(code.title, condition.title)


    def test_background_and_imaging_depth(self):
        with Session(self.engine) as session:
            patients = {p.id: p for p in session.scalars(select(Patient))}
            backgrounds = {p.patient_id: p for p in session.scalars(select(PatientBackground))}
            self.assertEqual(set(backgrounds), set(patients))
            for background in backgrounds.values():
                for value in (background.medical_history, background.surgical_history,
                              background.family_history, background.social_history, background.care_context):
                    self.assertGreater(len(value.strip()), 15)
                self.assertLessEqual(background.reviewed_on, AS_OF)
            self.assertGreater(len({b.social_history for b in backgrounds.values()}), 300)
            self.assertGreater(len({b.care_context for b in backgrounds.values()}), 50)
            reports = session.scalars(select(ImagingReport)).all()
            self.assertGreater(len(reports), 50)
            self.assertLess(len({r.patient_id for r in reports}), len(patients))
            self.assertGreaterEqual(len({r.modality for r in reports}), 3)
            self.assertTrue(any(r.shared_on is None for r in reports))
            for report in reports:
                self.assertLess(patients[report.patient_id].date_of_birth, report.performed_on)
                self.assertLessEqual(report.performed_on, report.reported_on)
                self.assertLessEqual(report.reported_on, backgrounds[report.patient_id].reviewed_on)
                if report.shared_on:
                    self.assertLessEqual(report.reported_on, report.shared_on)
                    self.assertLessEqual(report.shared_on, AS_OF)
                self.assertTrue(report.indication and report.findings and report.impression)
            problems = {}
            for p in session.scalars(select(Problem)):
                problems.setdefault(p.patient_id, set()).add(p.icd10_code)
            for codes in problems.values():
                self.assertFalse({"E11.9", "R73.03"} <= codes)
            for code, modality in (("M81.0", "DXA"), ("K76.0", "Ultrasound")):
                expected = {patient_id for patient_id, codes in problems.items() if code in codes}
                self.assertTrue(expected, code)
                actual = {r.patient_id for r in reports if r.modality == modality}
                self.assertTrue(expected <= actual)
            old_meds = session.scalars(select(Medication).where(Medication.status == "discontinued")).all()
            self.assertGreater(len(old_meds), 15)
            for medication in old_meds:
                self.assertLessEqual(medication.start_date, medication.end_date)
                self.assertTrue(medication.instructions)


    def test_vaccination_and_medication_reference_integrity(self):
        with Session(self.engine) as session:
            patients = {p.id: p for p in session.scalars(select(Patient))}
            records = list(session.scalars(select(Immunization)))
            self.assertGreater(len(records), 600)
            covered = {r.patient_id for r in records}
            self.assertGreater(len(covered), 300)
            self.assertLess(len(covered), len(patients))
            self.assertTrue(VACCINE_CODES <= {r.cvx_code for r in records})
            self.assertEqual(len(records), len({(r.patient_id, r.cvx_code, r.administered_on) for r in records}))
            for row in records:
                release, item = reference_code("cvx", row.cvx_code)
                self.assertEqual(row.cvx_release, release)
                self.assertEqual(row.vaccine_name, item["name"])
                self.assertLessEqual(patients[row.patient_id].date_of_birth, row.administered_on)
                self.assertLessEqual(row.administered_on, AS_OF)
                self.assertIsNone(row.voided_at)
                if row.manufacturer_code:
                    mvx_release, maker = reference_code("mvx", row.manufacturer_code)
                    self.assertEqual(row.manufacturer_name, maker["name"])
                    self.assertEqual(row.mvx_release, mvx_release)
            for medication in session.scalars(select(Medication)):
                if medication.name.casefold() in MEDICATION_NAMES:
                    self.assertIsNotNone(medication.rxnorm_cui)
                    release, item = reference_code("rxnorm", medication.rxnorm_cui)
                    self.assertEqual(item["name"].casefold(), medication.name.casefold())
                    self.assertEqual(item["kind"], "IN")
                    self.assertEqual(medication.rxnorm_release, release)
