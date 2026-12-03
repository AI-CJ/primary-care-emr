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

    def test_advance_credit_follows_charges_across_service_dates(self):
        def post(kind, cents, service_on, **extra):
            payload = dict(kind=kind, amount_cents=cents, description="Test posting",
                           service_on=service_on, reference=str(uuid4()), **extra)
            for _ in range(2):
                response = self.client.post("/patients/1/billing/entries", headers=self.admin, json=payload)
                self.assertEqual(response.status_code, 204, response.text)
            return self.get_account()["activity"][0]["id"]

        advance = post("payment", 10000, "2025-01-01")
        first = post("charge", 10000, "2025-02-01")
        patient = self.get_account()
        staff = self.client.get("/patients/1/billing", headers=self.admin).json()
        self.assertEqual(patient["charge_costs"], staff["charge_costs"])
        self.assertEqual(staff["charges"], [])
        self.assertEqual(patient["charge_costs"][0]["due_cents"], 0)
        self.assertEqual(patient["charge_costs"][0]["applied"]["payment"], 10000)
        statement = next(row for row in patient["documents"] if row["kind"] == "Billing statement")
        self.assertEqual(statement["fields"]["Closing balance"], "$0.00")

        second = post("charge", 5000, "2025-02-01")
        post("insurance", 2000, "2025-02-01", target_charge_id=second)
        post("adjustment", 500, "2025-02-01")
        patient = self.get_account()
        costs = {row["id"]: row for row in patient["charge_costs"]}
        self.assertEqual(set(costs), {first, second})
        self.assertEqual(sum(row["due_cents"] for row in costs.values()), 2500)
        post("payment", 3000, "2025-03-01")
        self.assertEqual(self.get_account()["unapplied_credit_cents"], 500)
        reverse = self.client.post(f"/patients/1/billing/entries/{advance}/reversal", headers=self.admin,
                                   json=dict(reason="Posted in error", reference=str(uuid4())))
        self.assertEqual(reverse.status_code, 204)
        patient = self.get_account()
        self.assertEqual(patient["balance_cents"], 9500)
        self.assertEqual(sum(row["due_cents"] for row in patient["charge_costs"]), 9500)
        self.assertEqual(patient["unapplied_credit_cents"], 0)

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

    def test_same_name_billing_accounts_use_each_charts_birth_date(self):
        from sqlalchemy.orm import Session
        from backend.main import engine
        from backend.models import Patient

        with Session(engine) as session, session.begin():
            first, second = session.get(Patient, 1), session.get(Patient, 2)
            second.first_name, second.last_name = first.first_name, first.last_name
            names = f"{first.first_name} {first.last_name}"
            expected = {p.id: p.date_of_birth.isoformat() for p in (first, second)}
        accounts = self.client.get("/admin/billing/accounts", params={"show": "all", "search": names}, headers=self.admin)
        self.assertEqual(accounts.status_code, 200)
        self.assertEqual(len(set(expected.values())), 2)
        self.assertEqual({row["patient_id"]: row["date_of_birth"] for row in accounts.json()["items"]}, expected)
        for headers, pid in ((self.patient, 1), (self.other, 2)):
            for path in ("/auth/me", "/portal/billing"):
                self.assertEqual(self.client.get(path, headers=headers).json()["date_of_birth"], expected[pid])
        self.assertIsNone(self.client.get("/auth/me", headers=self.admin).json()["date_of_birth"])

    def test_receivables_age_by_posting_and_reconcile_with_credits(self):
        from datetime import timedelta
        from sqlalchemy.orm import Session
        from backend.models import BillingEntry
        from backend.main import engine

        today = date.today()
        old, middle, recent = [today - timedelta(days=n) for n in (102, 45, 2)]
        with Session(engine) as session, session.begin():
            for pid, service, posting, kind, amount in [
                (1, old, old, "charge", 10000), (1, middle, middle, "charge", 6000),
                (1, middle, recent, "insurance", 5000), (1, recent, today, "payment", 1000),
                (2, recent, today, "payment", 2500),
            ]:
                session.add(BillingEntry(patient_id=pid, service_on=service, posted_on=posting,
                            kind=kind, amount_cents=amount, description="Office visit", reference=str(uuid4())))
        base = "/admin/billing/accounts"
        def list_for(**params):
            response = self.client.get(base, params=params, headers=self.admin)
            self.assertEqual(response.status_code, 200)
            return response.json()
        result = list_for(search="Lee, Jordan", show="31-60")["items"][0]
        self.assertEqual(result["buckets"], {"0-30": 0, "31-60": 1000, "61-90": 0, "91+": 9000})
        self.assertEqual(result["balance_cents"], self.get_account()["balance_cents"])
        self.assertEqual(list_for(search="2", show="credit")["items"][0]["balance_cents"], -2500)
        self.assertEqual(list_for(search="%", show="all")["count"], 0)
        self.assertEqual(list_for(as_of=middle.isoformat())["items"][0]["balance_cents"],16000)
        url = "/admin/billing/reconciliation"
        params = dict(start=recent.isoformat(), end=today.isoformat())
        report = self.client.get(url, params=params, headers=self.admin).json()
        self.assertEqual((report["opening_cents"], report["closing_cents"], report["receivable_cents"],
                          report["credit_cents"]), (16000, 7500, 10000, 2500))
        self.assertEqual(sum(item["count"] for item in report["lines"]), 3)
        for path in (base, url):
            for role in (self.patient, self.clinician):
                self.assertEqual(self.client.get(path, params=params, headers=role).status_code, 403)

    def test_account_sorting_and_composable_filters_apply_before_pagination(self):
        from datetime import datetime, timedelta, timezone
        from sqlalchemy.orm import Session
        from backend.main import engine
        from backend.models import BillingEntry, Patient

        today = date.today()
        with Session(engine) as session, session.begin():
            for n in range(12):
                pid = 100 + n
                session.add(Patient(id=pid, first_name="Jo", last_name=f"Test {11 - n:02}",
                                    date_of_birth=date(1980, 1, 1), sex_at_birth="unknown",
                                    archived_at=datetime.now(timezone.utc) if n == 11 else None))
                session.flush()
                if n == 0:
                    continue
                day = today - timedelta(days=n * 10)
                def post(kind, amount):
                    session.add(BillingEntry(patient_id=pid, kind=kind, amount_cents=amount, service_on=day,
                                             posted_on=day, description="Demo visit", reference=str(uuid4())))
                if n == 2:
                    post("payment", 200)
                else:
                    post("charge", 100 * n)
                    if n == 1:
                        post("payment", 100)

        def ids(**params):
            response = self.client.get("/admin/billing/accounts", headers=self.admin,
                                       params={"search": "Test", "show": "all", **params})
            self.assertEqual(response.status_code, 200, response.text)
            return [r["patient_id"] for r in response.json()["items"]]

        self.assertEqual(ids() + ids(page=2), list(range(111, 99, -1)))
        self.assertEqual(ids(direction="desc") + ids(direction="desc", page=2), list(range(100, 112)))
        self.assertEqual(ids(sort="balance")[:3], [102, 101, 103])
        self.assertEqual(ids(sort="balance", direction="desc")[:2], [111, 110])
        self.assertEqual(ids(sort="oldest", direction="desc")[:2], [103, 104])
        self.assertEqual(ids(sort="oldest")[:2], [111, 110])
        self.assertEqual(ids(sort="91+", direction="desc")[:2], [111, 110])
        self.assertEqual(ids(charts="active", age="91+", show="owed"), [110])
        self.assertEqual(ids(charts="archived", age="91+"), [111])
        self.assertEqual(ids(show="unposted"), [100])
        self.assertEqual(ids(show="settled"), [101])
        self.assertEqual(ids(show="credit"), [102])
        self.assertEqual(ids(show="settled", age="0-30"), [])
        self.assertEqual(ids(sort="balance", page=2)[-1], 100)
        self.assertEqual(ids(show="owed", as_of=(today - timedelta(days=110)).isoformat()), [111])

    def test_directory_and_accounts_match_exact_chart_or_name(self):
        from sqlalchemy.orm import Session
        from backend.main import engine
        from backend.models import Patient

        with Session(engine) as session, session.begin():
            for chart_id, year in ((131, 1975), (1310, 1985)):
                session.add(Patient(id=chart_id, first_name="Robin", last_name="Taylor",
                                    date_of_birth=date(year, 2, 3), sex_at_birth="unknown"))

        for path in ("/patients", "/admin/billing/accounts"):
            def lookup(query):
                response = self.client.get(path, headers=self.admin, params={"search": query, "show": "all"})
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()
                rows = data if path == "/patients" else data["items"]
                return {row.get("id", row.get("patient_id")): row["date_of_birth"] for row in rows}

            for term in ("131", "#131", "000131", "#000131"):
                self.assertEqual(lookup(term), {131: "1975-02-03"})
            self.assertEqual(lookup("13"), {})
            self.assertEqual(lookup("9" * 100), {})
            self.assertEqual(lookup("Taylor, Robin"), {131: "1975-02-03", 1310: "1985-02-03"})

    def test_paged_billing_reads_share_legacy_visibility_and_separate_claim_history(self):
        root = "/admin/billing"
        def get(path):
            response = self.client.get(root + path, headers=self.admin)
            self.assertEqual(response.status_code, 200, response.text[:300])
            return response.json()

        legacy = get("/claims")
        page = get("/claims/page")
        self.assertEqual(page["total"], len(legacy))
        self.assertEqual(sum(page["counts"].values()), len(legacy))
        self.assertEqual(page["items"], [{k: v for k, v in item.items() if k != "history"} for item in legacy[:8]])
        for item in legacy[:2]:
            self.assertEqual(get("/claims/" + str(item["id"])), item)
        self.assertEqual(get("/claims/page?search=AbsentChart")["items"], [])
        self.assertEqual(get("/claims/page?stage=denied")["total"], page["counts"].get("denied", 0))
        summary = get("/overview")
        self.assertEqual(summary["denied"], page["counts"].get("denied", 0))
        plans, assistance = get("/installments"), get("/applications")
        self.assertEqual(summary["past_due"], sum(row["past_due_cents"] > 0 for row in plans))
        self.assertEqual(summary["assistance"], len(assistance))
        self.assertEqual(get("/installments/page?all_plans=true")["items"], plans[:8])
        self.assertEqual(get("/applications/page")["items"], assistance[:8])
        for path in ("/overview", "/claims/page", "/claims/1", "/installments/page", "/applications/page"):
            for user in (self.patient, self.clinician):
                self.assertEqual(self.client.get(root + path, headers=user).status_code, 403)

    def test_signed_visit_denial_resubmission_and_payer_remittance(self):
        root = "/admin/billing/claims"
        case = next(c for c in self.client.get(root, headers=self.admin).json() if c["patient_id"] == 1)
        path = f"{root}/{case['id']}"
        def action(revision, stage, **values):
            return dict(revision=revision, stage=stage, reference=str(uuid4()), **values)
        def post(data, status):
            response = self.client.post(path, headers=self.admin, json=data)
            self.assertEqual(response.status_code, status, response.text)
        submit = action(0, "submitted", payer="Fictional PPO", amount_cents=18000)
        for role in (self.patient, self.clinician):
            self.assertEqual(self.client.get(root, headers=role).status_code, 403)
            self.assertEqual(self.client.post(path, headers=role, json=submit).status_code, 403)
        post(submit, 204)
        post(submit, 204)
        post({**submit, "amount_cents": 1}, 409)
        post(action(1, "denied", note="Missing subscriber identifier"), 204)
        post(action(1, "resubmitted", note="Stale revision"), 409)
        post(action(2, "resubmitted", note="Corrected subscriber identifier"), 204)
        self.assertIsNone(self.get_account()["balance_cents"])
        post(action(3, "settled", payer_cents=20000, adjustment_cents=0, note="Demo EOB"), 422)
        remit = action(3, "settled", payer_cents=9500, adjustment_cents=4500, note="Demo EOB 12")
        post(remit, 204)
        post(remit, 204)
        account = self.get_account()
        self.assertEqual((len(account["activity"]), account["balance_cents"]), (3, 4000))
        case = next(c for c in self.client.get(root, headers=self.admin).json() if c["id"] == case["id"])
        self.assertEqual([e["operator"] for e in case["history"]], ["admin"] * 4)
        self.assertEqual(case["history"][1]["note"], "Missing subscriber identifier")
        path = "/patients/1/billing"
        staff = self.client.get(path, headers=self.admin).json()
        charge = staff["charges"][0]
        self.assertEqual(charge["due_cents"], 4000)
        plan = dict(charge_id=charge["id"], principal_cents=4000, months=2,
                    first_due=date.today().isoformat(), reference=str(uuid4()))
        payment = dict(kind="payment", target_charge_id=charge["id"], amount_cents=1500,
                       service_on=charge["service_on"], description="Installment payment", reference=str(uuid4()))
        def save(url, payload, code=204):
            response = self.client.post(path + url, headers=self.admin, json=payload)
            self.assertEqual(response.status_code, code, response.text)
        for _ in range(2):
            save("/plans", plan)
            save("/entries", payment)
        self.assertEqual(self.get_account()["plans"][0]["installments"][0]["remaining_cents"], 500)
        entry = self.get_account()["activity"][0]["id"]
        correction = dict(reason="Entered incorrect amount", reference=str(uuid4()))
        for _ in range(2):
            save(f"/entries/{entry}/reversal", correction)
        save(f"/entries/{entry}/reversal", {**correction, "reference": str(uuid4())}, 409)
        for _ in range(2):
            save("/entries", {**payment, "amount_cents": 2000, "reference": str(uuid4())})
        account = self.get_account()
        self.assertEqual(account["balance_cents"], 0)
        self.assertEqual(account["plans"][0]["remaining_cents"], 0)
        self.assertEqual([part["remaining_cents"] for part in account["plans"][0]["installments"]], [0, 0])
        docs = {doc["kind"]: doc["fields"] for doc in account["documents"]}
        self.assertEqual(docs["Annual payment summary"]["Total patient payments"], "$40.00")
        self.assertEqual(docs["Billing statement"]["Closing balance"], "$0.00")
        staff = self.client.get(path, headers=self.admin).json()
        self.assertTrue(all(row["operator"] == "admin" for row in staff["activity"]))
        self.assertNotIn("operator", account["activity"][0])
        save("/entries", {**payment, "reference": str(uuid4())}, 409)
        report = self.client.get("/admin/billing/reconciliation", headers=self.admin,
            params={"start": date.today(), "end": date.today()}).json()
        self.assertEqual(report["closing_cents"], 0)
        self.assertEqual(next(row["amount_cents"] for row in report["lines"] if row["kind"] == "payment"), -4000)

    def test_assistance_correspondence_requires_ownership_and_preserves_operator(self):
        self.client.post("/portal/billing/assistance", headers=self.patient,
                         json={"household_size": 2, "annual_income": 30000}).raise_for_status()
        record = self.get_account()["applications"][0]
        payload = dict(application_id=record["id"], revision=0, body="Confirm household size.",
                       due_on=str(date.today()), reference=str(uuid4()))
        path = "/patients/1/billing/assistance/follow-up"
        for _ in range(2):
            self.assertEqual(self.client.post(path, headers=self.admin, json=payload).status_code, 204)
        reply = {**payload, "revision": 1, "body": "Two people.", "due_on": None, "reference": str(uuid4())}
        path = "/portal/billing/assistance/reply"
        self.assertEqual(self.client.post(path, headers=self.other, json=reply).status_code, 404)
        for _ in range(2):
            self.assertEqual(self.client.post(path, headers=self.patient, json=reply).status_code, 204)
        self.assertEqual(len(self.get_account()["applications"][0]["messages"]), 2)
        self.assertEqual(self.client.get("/admin/billing/applications", headers=self.admin).json()[0]["follow_up"], "Patient replied")
        self.assertEqual(self.client.post(path, headers=self.patient, json={**reply, "reference": str(uuid4()), "revision": 2}).status_code, 409)

    def test_reversing_a_prior_year_payment_corrects_its_receipt_and_tax_year(self):
        from sqlalchemy.orm import Session
        from backend.main import engine
        from backend.models import BillingEntry
        last_year = date(date.today().year - 1, 12, 3)
        with Session(engine) as session, session.begin():
            payment = BillingEntry(patient_id=1, service_on=last_year, posted_on=last_year, kind="payment",
                         amount_cents=5000, description="Prior year payment", reference=str(uuid4()))
            session.add(payment)
            session.flush()
            payment_id = payment.id
        data = {"reason": "Receipt entered twice", "reference": str(uuid4())}
        url = f"/patients/1/billing/entries/{payment_id}/reversal"
        self.assertEqual(self.client.post(url, headers=self.admin, json=data).status_code, 204)
        account = self.get_account()
        year = next(doc for doc in account["documents"] if doc["kind"] == "Annual payment summary")
        self.assertEqual((year["id"], year["fields"]["Total patient payments"]), (last_year.year, "$0.00"))
        original = next(doc for doc in account["documents"] if doc["kind"] == "Itemized receipt" and doc["id"] == payment_id)
        self.assertIn("Reversed on", original["fields"]["Correction"])
