from datetime import date
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from backend.browser_demo import BROWSER_PASSWORD, create_browser_engine, seed_browser_database
from backend.main import app


class PatientAccountsTests(TestCase):
    def setUp(self):
        engine = create_browser_engine()
        self.addCleanup(engine.dispose)
        seed_browser_database(engine)
        self.enterContext(patch("backend.main.engine", engine))
        self.client = self.enterContext(TestClient(app))
        def login(user):
            token = self.client.post("/auth/login", json={"username": user, "password": BROWSER_PASSWORD}).json()["access_token"]
            return {"Authorization": "Bearer " + token}
        self.admin, self.clinician, self.patient, self.other = map(login, ("admin","clinician","jordan.lee","maria.thompson"))

    def get_account(self):
        return self.client.get("/portal/billing", headers=self.patient).json()

    def post_entry(self, kind, cents):
        data = dict(kind=kind, amount_cents=cents, service_on=date.today().isoformat(), description="Office visit", reference=str(uuid4()))
        for _ in range(2):
            self.assertEqual(self.client.post("/patients/1/billing/entries", headers=self.admin, json=data).status_code, 204)

    def test_statements_receipts_yearly_payments_and_permissions(self):
        self.post_entry("charge", 15000)
        self.post_entry("insurance", 9000)
        self.post_entry("payment", 2000)
        result = self.get_account()
        self.assertEqual(result["balance_cents"], 4000)
        self.assertEqual([(row["type"], row["change_cents"], row["balance_cents"]) for row in result["activity"]],
                         [("Patient payment", -2000, 4000), ("Insurance payment", -9000, 6000),
                          ("Charge", 15000, 15000)])
        self.assertEqual(self.client.get("/portal/billing", headers=self.other).json()["activity"], [])
        docs = {d["kind"]: d for d in result["documents"]}
        self.assertEqual(docs["Annual payment summary"]["fields"]["Total patient payments"], "$20.00")
        self.assertEqual(docs["Billing statement"]["fields"]["Closing balance"], "$40.00")
        self.assertEqual(docs["Itemized receipt"]["fields"]["Patient payment"], "$20.00")
        self.assertEqual(self.client.get("/portal/billing",headers=self.other).json()["documents"], [])
        for who in (self.patient, self.other, self.clinician):
            self.assertEqual(self.client.get("/patients/1/billing",headers=who).status_code, 403)
            self.assertEqual(self.client.get("/admin/billing/applications",headers=who).status_code, 403)
        self.assertFalse(any(d["kind"] in docs for d in self.client.get("/patients/1/documents",headers=self.clinician).json()))

    def test_coverage_revision_and_assistance_decision(self):
        coverage = dict(payer="Demo plan", member_id="DEMO-1", subscriber="Jordan Lee", relationship="self",
                        effective_on=date.today().isoformat(), revision=0)
        self.assertEqual(self.client.put("/portal/billing/insurance",headers=self.patient,json=coverage).status_code, 204)
        self.assertEqual(self.client.put("/portal/billing/insurance",headers=self.patient,json=coverage).status_code, 409)
        self.assertEqual(self.get_account()["insurance"]["revision"], 1)
        self.post_entry("charge", 5000)
        payload = dict(household_size=2, annual_income=31000)
        for status in (201,409):
            self.assertEqual(self.client.post("/portal/billing/assistance",headers=self.patient,json=payload).status_code,status)
        row = self.client.get("/admin/billing/applications",headers=self.admin).json()[0]
        path = "/patients/1/billing/applications/" + str(row["id"]) + "/decision"
        decision = dict(status="approved",decision_note="Partial assistance approved.",award_cents=7500)
        self.assertEqual(self.client.post(path, headers=self.admin,json=decision).status_code,422)
        decision["award_cents"] = 3000
        for status in (204,409):
            self.assertEqual(self.client.post(path, headers=self.admin,json=decision).status_code,status)
        result = self.get_account()
        self.assertEqual((result["balance_cents"],result["applications"][0]["status"]), (2000,"approved"))
        self.assertFalse(any(d["kind"] == "Annual payment summary" for d in result["documents"]))
