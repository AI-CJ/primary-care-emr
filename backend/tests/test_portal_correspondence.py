import base64
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.models import Encounter, LabOrder, LabResult, Medication, UserAccount

from fastapi.testclient import TestClient
from backend.browser_demo import BROWSER_PASSWORD, create_browser_engine, seed_browser_database
from backend.main import app
from backend.record_intake import MAX_FILE


class CommunicationTests(TestCase):
    def setUp(self):
        db = self.engine = create_browser_engine()
        self.addCleanup(db.dispose)
        seed_browser_database(db)
        self.enterContext(patch("backend.main.engine", db))
        self.client = self.enterContext(TestClient(app))
        self.roles = {}
        for name in ("admin", "clinician", "jordan.lee", "maria.thompson"):
            token = self.client.post("/auth/login", json={"username": name, "password": BROWSER_PASSWORD}).json()["access_token"]
            self.roles[name] = {"Authorization": "Bearer " + token}

    def assert_queue_counts(self, user):
        headers = self.roles[user]
        path = "/admin/worklists/counts" if user == "admin" else "/worklists/counts"
        counts = self.client.get(path, headers=headers).json()
        threads = self.client.get("/staff/messages", headers=headers).json()
        self.assertEqual(counts["messages"], sum(t["awaiting_staff"] for t in threads))
        records = self.client.get("/staff/record-intake", headers=headers).json()
        self.assertEqual(counts["records"], len(records))

    def post(self, path, name, payload, expected):
        res = self.client.post(path, headers=self.roles[name], json=payload)
        self.assertEqual(expected, res.status_code, res.text[:300])
        return res.json() if res.content else None

    def test_report_question_preserves_identity_through_retries_and_staff_replies(self):
        with Session(self.engine) as session, session.begin():
            patient_id = session.scalar(select(UserAccount.patient_id).where(UserAccount.username == "jordan.lee"))
            now = datetime.now(timezone.utc)
            visit = Encounter(patient_id=patient_id, visit_date=date.today(),
                              reason_for_visit="Synthetic lab review", finalized_at=now)
            session.add(visit)
            session.flush()
            ids = []
            for day in (1, 2, 3):
                order = LabOrder(encounter_id=visit.id, test_name="Same-name panel", priority="routine", status="resulted")
                session.add(order)
                session.flush()
                session.add(LabResult(lab_order_id=order.id, collected_on=date(2026, 11, day),
                                      result_text=f"Synthetic report {day}",
                                      released_at=now if day < 3 else None))
                ids.append(order.id)
        payload = dict(subject="Question about this panel", recipient="provider", body="My edited question.",
                       reference=str(uuid4()), report={"kind": "lab_report", "order_id": ids[1]})
        thread = self.post("/portal/messages", "jordan.lee", payload, 201)["id"]
        self.assertEqual(self.post("/portal/messages", "jordan.lee", payload, 201)["id"], thread)
        self.post("/portal/messages", "jordan.lee", {**payload, "report": {"kind": "lab_report", "order_id": ids[0]}}, 409)
        self.post("/portal/messages", "maria.thompson", payload, 404)
        self.post("/portal/messages", "jordan.lee", {**payload, "reference": str(uuid4()), "recipient": "office"}, 422)
        self.post("/portal/messages", "jordan.lee", {**payload, "reference": str(uuid4()),
                  "report": {"kind": "lab_report", "order_id": ids[2]}}, 404)
        self.post("/staff/messages/reply", "clinician", dict(thread_id=thread, body="A reply.", reference=str(uuid4())), 200)
        for role, base in (("clinician", "staff"), ("jordan.lee", "portal")):
            messages = self.client.get(f"/{base}/messages/thread?thread_id={thread}", headers=self.roles[role]).json()
            self.assertEqual([m["body"] for m in messages], ["My edited question.", "A reply."])
            report = messages[0]["report"]
            self.assertEqual(report["order_id"], ids[1])
            self.assertEqual(report["result_text"], "Synthetic report 2")
            self.assertEqual(report["collected_on"], "2026-11-02")

    def test_renewal_retries_share_one_pending_request_and_keep_the_review(self):
        with Session(self.engine) as session, session.begin():
            patient_id = session.scalar(select(UserAccount.patient_id).where(UserAccount.username == "jordan.lee"))
            current = Medication(patient_id=patient_id, name="Synthetic A", strength="10 mg", status="active")
            historical = Medication(patient_id=patient_id, name="Synthetic B", status="discontinued")
            session.add_all([current, historical])
            session.flush()
            active_id, past_id = current.id, historical.id
        path = "/portal/medication-renewals"
        submit = dict(medication_id=active_id, reference=str(uuid4()))
        duplicate = {**submit, "reference": str(uuid4())}
        thread = self.post(path, "jordan.lee", submit, 201)["id"]
        self.assertEqual(self.post(path, "jordan.lee", duplicate, 201)["id"], thread)
        self.post(path, "maria.thompson", submit, 404)
        self.post(path, "clinician", submit, 403)
        self.post(path, "jordan.lee", {**submit, "medication_id": past_id}, 409)
        self.post(path, "jordan.lee", {"reference": str(uuid4()), "medication_id": past_id}, 409)
        patient = self.roles["jordan.lee"]
        preview = f"/patients/{patient_id}/portal-preview/medication-renewals"
        rows = self.client.get(path, headers=patient).json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "awaiting_review")
        self.assertEqual(self.client.get(preview, headers=self.roles["clinician"]).json(), rows)
        self.assertEqual(self.client.get(preview, headers=patient).status_code, 403)
        reply = dict(thread_id=thread, body="The clinical team has reviewed this request.", reference=str(uuid4()))
        self.post("/staff/messages/reply", "admin", reply, 404)
        self.post("/staff/messages/reply", "clinician", reply, 200)
        self.post("/staff/messages/reply", "clinician", reply, 200)
        reviewed = self.client.get(path, headers=patient).json()
        self.assertEqual(reviewed[0]["status"], "reviewed")
        self.assertEqual(reviewed[0]["response"], reply["body"])
        for retry in (submit, duplicate):
            self.assertEqual(self.post(path, "jordan.lee", retry, 201)["id"], thread)
        self.assertEqual(self.client.get(path, headers=patient).json(), reviewed)
        newer = self.post(path, "jordan.lee", {**submit, "reference": str(uuid4())}, 201)["id"]
        self.assertNotEqual(newer, thread)

    def test_team_routing_replies_retries_and_isolation(self):
        for recipient, correct, other in (("office", "admin", "clinician"), ("billing", "admin", "clinician"),
                                         ("provider", "clinician", "admin")):
            payload = dict(recipient=recipient, subject=f"Question for {recipient}", body="Fictional question.", reference=str(uuid4()))
            thread = self.post("/portal/messages", "jordan.lee", payload, 201)["id"]
            self.assertEqual(self.post("/portal/messages", "jordan.lee", payload, 201)["id"], thread)
            self.post("/portal/messages", "jordan.lee", {**payload, "subject":"Changed"}, 409)
            path = f"/staff/messages/thread?thread_id={thread}"
            self.assertEqual(self.client.get(path, headers=self.roles[other]).status_code, 404)
            self.assertEqual(self.client.get(path, headers=self.roles["jordan.lee"]).status_code, 403)
            for user in (correct, other):
                self.assert_queue_counts(user)
                inbox = self.client.get("/staff/messages", headers=self.roles[user]).json()
                self.assertEqual(any(t["id"] == thread for t in inbox), user == correct)
            reply = dict(thread_id=thread, body="Fictional reply.", reference=str(uuid4()))
            self.post("/staff/messages/reply", other, reply, 404)
            self.post("/portal/messages/reply", "maria.thompson", reply, 404)
            for _ in range(2):
                self.post("/staff/messages/reply", correct, reply, 200)
                self.assert_queue_counts(correct)
            path = f"/portal/messages/thread?thread_id={thread}"
            self.assertEqual(self.client.get(path, headers=self.roles["maria.thompson"]).status_code, 404)
            messages = self.client.get(path, headers=self.roles["jordan.lee"]).json()
            self.assertTrue(all("author" not in m for m in messages))
            staff_messages = self.client.get(f"/staff/messages/thread?thread_id={thread}", headers=self.roles[correct]).json()
            self.assertEqual(staff_messages[-1]["author"], correct)
            self.assertEqual([m["body"] for m in messages], [payload["body"], reply["body"]])
            inbox = self.client.get("/portal/messages", headers=self.roles["jordan.lee"]).json()
            self.assertFalse(next(t for t in inbox if t["id"] == thread)["awaiting_staff"])

    def test_upload_matches_download_and_decisions_stay_patient_scoped(self):
        pdf = (Path(__file__).parents[1] / "data/demo-therapy-summary.pdf").read_bytes()
        data = dict(title="Fictional therapy letter", filename="therapy.pdf", organization="Demo therapy", reference=str(uuid4()),
                    content=base64.b64encode(pdf).decode("ascii"))
        record = self.post("/portal/records", "jordan.lee", data, 201)["id"]
        self.assertEqual(self.post("/portal/records", "jordan.lee", data, 201)["id"], record)
        self.post("/portal/records", "jordan.lee", {**data, "title": "Different title"}, 409)
        path = f"/portal/records/file?record_id={record}"
        self.assertEqual(self.client.get(path, headers=self.roles["maria.thompson"]).status_code, 404)
        self.assertEqual(self.client.get(f"/patients/2/records/{record}/file", headers=self.roles["admin"]).status_code, 404)
        self.assertEqual(base64.b64decode(self.client.get(path, headers=self.roles["jordan.lee"]).json()["content"]), pdf)
        self.assertNotIn(data["content"], self.client.get("/portal/documents", headers=self.roles["jordan.lee"]).text)
        queue = self.client.get("/staff/record-intake", headers=self.roles["clinician"]).json()
        self.assertEqual(next(row for row in queue if row["id"] == record)["file_type"], "PDF")
        path = f"/patients/1/records/{record}/review"
        self.post(path, "maria.thompson", {"status":"filed"}, 403)
        self.post(path, "admin", {"status":"returned"}, 422)
        review = {"status":"returned", "note":"Please include the second page."}
        for _ in range(2):
            self.post(path, "admin", review, 204)
        self.post(path, "clinician", {"status":"filed"}, 409)
        docs = self.client.get("/portal/documents", headers=self.roles["jordan.lee"]).json()
        item = next(d for d in docs if d["kind"] == "Patient submissions" and d["id"] == record)
        self.assertEqual((item["status"], item["fields"]["Message from staff"]), ("Returned for clarification",review["note"]))
        self.assert_queue_counts("clinician")
        self.assert_queue_counts("admin")
        queue = self.client.get("/staff/record-intake", headers=self.roles["clinician"]).json()
        self.assertFalse(any(r["id"] == record for r in queue))

    def test_rejects_invalid_files_and_large_requests(self):
        base = dict(title="Example", filename="page.pdf", reference=str(uuid4()), content="not base64")
        for invalid in ({}, {"filename":"../page.pdf"}, {"filename":"file.html"}, {"content":"YWJjZA=="}):
            self.post("/portal/records", "jordan.lee", {**base, **invalid}, 422)
        self.post("/portal/records", "jordan.lee", {**base, "content":base64.b64encode(b"%PDF-" + bytes(MAX_FILE)).decode()}, 413)
        self.assertEqual(self.client.get("/staff/record-intake",headers=self.roles["jordan.lee"]).status_code, 403)
