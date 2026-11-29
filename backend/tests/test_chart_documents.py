from datetime import date
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.browser_demo import BROWSER_PASSWORD, create_browser_engine, seed_browser_database
from backend.main import app
from backend.models import Encounter, OutsideRecord


class ChartDocumentsTests(TestCase):
    def setUp(self):
        engine = create_browser_engine()
        self.addCleanup(engine.dispose)
        seed_browser_database(engine)
        self.enterContext(patch("backend.main.engine", engine))
        self.client = self.enterContext(TestClient(app))
        with Session(engine) as session:
            session.add(Encounter(patient_id=1, visit_date=date.today(), reason_for_visit="Unsigned visit"))
            record = OutsideRecord(patient_id=1, service_on=date.today(), received_on=date.today(),
                                   organization="Valley Clinic", author="A. Lane", title="Transfer letter",
                                   kind="Transfer", reason="Continuity", findings="Prior care", plan="Follow up")
            session.add(record)
            session.commit()
            self.record_id = record.id

    def login(self, username):
        response = self.client.post("/auth/login", json={"username": username, "password": BROWSER_PASSWORD})
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def test_vital_documents_use_patient_facing_units(self):
        staff, patient = self.login("clinician"), self.login("jordan.lee")
        reading = {"height_cm": 177.8, "weight_kg": 45.359237, "recorded_on": date.today().isoformat()}
        saved = self.client.post("/patients/1/vitals", headers=staff, json=reading)
        self.assertEqual(saved.status_code, 201, saved.text)
        for path, headers in (("/patients/1/documents", staff), ("/portal/documents", patient)):
            docs = self.client.get(path, headers=headers).json()
            self.assertTrue(any(d["fields"].get("Height (in)") == "70" and
                                d["fields"].get("Weight (lb)") == "100" for d in docs))

    def test_release_rules_and_patient_scoping(self):
        provider = self.login("clinician")
        jordan = self.login("jordan.lee")
        maria = self.login("maria.thompson")
        staff = self.client.get("/patients/1/documents", headers=provider)
        self.assertEqual(staff.status_code, 200)
        self.assertIn("Unsigned visit", staff.text)
        self.assertIn("Hemoglobin 14.2", staff.text)
        portal = self.client.get("/portal/documents", headers=jordan)
        self.assertEqual(portal.status_code, 200)
        self.assertIn("LDL 121", portal.text)
        self.assertNotIn("Unsigned visit", portal.text)
        self.assertNotIn('"Subjective"', portal.text)
        self.assertNotIn("Hemoglobin 14.2", portal.text)
        self.assertNotIn("Transfer letter", portal.text)
        share = f"/patients/1/documents/outside/{self.record_id}/sharing"
        self.assertEqual(self.client.put(share.replace("/1/", "/2/", 1), headers=provider, json={"shared": True}).status_code, 404)
        for accessible in (True, False):
            self.assertEqual(self.client.put(share, headers=provider, json={"shared": accessible}).status_code, 204)
            self.assertEqual("Transfer letter" in self.client.get("/portal/documents", headers=jordan).text, accessible)
            self.assertNotIn("Transfer letter", self.client.get("/portal/documents", headers=maria).text)
        self.assertEqual(self.client.get("/patients/1/documents", headers=maria).status_code, 403)

    def test_only_admin_and_owner_can_view_a_shared_statement(self):
        admin, provider, patient = [self.login(user) for user in ("admin", "clinician", "jordan.lee")]
        base = "/patients/1/documents"
        payload = {"issued_on": date.today().isoformat(), "title": "Patient responsibility", "body": "Balance $25."}
        self.assertEqual(self.client.post(base + "/financial", headers=provider, json=payload).status_code, 403)
        response = self.client.post(base + "/financial", headers=admin, json=payload)
        self.assertEqual(response.status_code, 201)
        share = f"{base}/financial/{response.json()['id']}/sharing"
        self.assertNotIn("Balance $25", self.client.get("/portal/documents", headers=patient).text)
        self.assertEqual(self.client.put(share, headers=provider, json={"shared": True}).status_code, 403)
        self.assertEqual(self.client.put(share, headers=admin, json={"shared": True}).status_code, 204)
        for path, role, visible in [(base, admin, True), (base, provider, False), ("/portal/documents", patient, True),
                                    ("/patients/1/portal-preview/documents", provider, False),
                                    ("/patients/1/portal-preview/documents", admin, True)]:
            response = self.client.get(path, headers=role)
            self.assertEqual(response.status_code, 200)
            self.assertEqual("Balance $25" in response.text, visible)
