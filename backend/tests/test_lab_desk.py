from datetime import date
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.browser_demo import BROWSER_PASSWORD, create_browser_engine, seed_browser_database
from backend.main import app
from backend.models import LabOrder, LabVisit, UserAccount


class LabDeskTests(TestCase):
    def setUp(self):
        self.engine = create_browser_engine()
        seed_browser_database(self.engine)
        self.addCleanup(self.engine.dispose)
        self.enterContext(patch("backend.main.engine", self.engine))
        self.client = self.enterContext(TestClient(app))
        self.desk = self.login("admin")
        self.staff = self.login("clinician")
        with Session(self.engine) as db:
            self.order = db.scalar(select(LabOrder.id).where(LabOrder.status == "ordered"))

    def login(self, user):
        token = self.client.post("/auth/login", json={"username": user, "password": BROWSER_PASSWORD}).json()["access_token"]
        return {"Authorization": "Bearer " + token}

    def test_draw_and_check_out_independently_of_result_release(self):
        visit = self.client.post("/lab-desk/patients/1/check-in", headers=self.desk).json()["visit_id"]
        self.assertEqual(self.client.post("/lab-desk/patients/1/check-in", headers=self.desk).json()["visit_id"], visit)
        preview_path = "/admin/worklists/counts"
        for headers in (self.staff, self.login("jordan.lee")):
            self.assertEqual(self.client.get(preview_path, headers=headers).status_code, 403)

        def checkout_count():
            return self.client.get("/worklists/counts", headers=self.desk).json()["checkout"]

        self.assertEqual(checkout_count(), 0)
        path = f"/lab-desk/visits/{visit}/orders/{self.order}/collect"
        for _ in range(2):
            self.assertEqual(self.client.post(path, headers=self.desk).status_code, 204)
        self.assertEqual(checkout_count(), 1)
        preview = self.client.get(preview_path, headers=self.desk).json()
        ready = self.client.get("/lab-desk/queue", headers=self.desk).json()[0]
        ready_patient = ready["name"]
        self.assertEqual(preview["checkout_patients"], [{"name": ready_patient, "date_of_birth": ready["birth_date"]}])
        self.assertEqual((preview["checkout"], preview["checkout_names"]), (1, [ready_patient]))
        self.assertEqual(self.client.post(f"/lab-desk/visits/{visit}/check-out", headers=self.desk).status_code, 204)
        self.assertEqual(checkout_count(), 0)
        self.assertEqual(self.client.get("/lab-desk/queue", headers=self.desk).json(), [])
        self.assertEqual(self.client.get(preview_path, headers=self.desk).json()["checkout_names"], [])
        with Session(self.engine) as db:
            self.assertTrue(db.get(LabVisit, visit).checked_out_at)
            self.assertEqual(db.get(LabOrder, self.order).status, "ordered")
        requests = self.client.get("/portal/lab-orders", headers=self.login("jordan.lee")).json()
        drawn = next(order for order in requests if order["id"] == self.order)
        self.assertEqual(drawn["specimen_collected_on"], date.today().isoformat())
        self.assertIsNone(drawn["result"])
        result = self.client.post(f"/lab-orders/{self.order}/result", headers=self.staff,
            json={"collected_on": date.today().isoformat(), "result_text": "Panel returned."})
        self.assertEqual(result.status_code, 201)
        self.assertIsNone(result.json()["released_at"])

    def test_no_draw_checkout_leaves_order_open(self):
        visit = self.client.post("/lab-desk/patients/1/check-in", headers=self.desk).json()["visit_id"]
        self.client.post(f"/lab-desk/visits/{visit}/check-out", headers=self.desk)
        self.assertIsNone(self.client.get("/lab-desk/queue", headers=self.desk).json()[0]["visit_id"])
        self.assertEqual(self.client.post(f"/lab-desk/visits/{visit}/orders/{self.order}/collect", headers=self.desk).status_code, 409)
        self.assertEqual(self.client.get("/patients/1", headers=self.desk).status_code, 200)
        self.assertEqual(self.client.get("/lab-desk/queue", headers=self.login("jordan.lee")).status_code, 403)

    def test_existing_phlebotomy_credentials_get_the_same_administrative_profile(self):
        with Session(self.engine) as session:
            account = session.scalar(select(UserAccount).where(UserAccount.username == "admin"))
            account.staff_role = "phlebotomist"
            account.username = "prior.draw.staff"
            actor_id = account.id
            session.commit()
        headers = self.login("prior.draw.staff")
        identity = self.client.get("/auth/me", headers=headers).json()
        self.assertEqual((identity["id"], identity["staff_role"]), (actor_id, "admin"))
        for path in ("/patients/1/documents", "/admin/audit-events", "/lab-desk/queue"):
            self.assertEqual(self.client.get(path, headers=headers).status_code, 200, path)
        visit = self.client.post("/lab-desk/patients/1/check-in", headers=headers).json()["visit_id"]
        with Session(self.engine) as session:
            self.assertEqual(session.get(LabVisit, visit).checked_in_by, actor_id)
