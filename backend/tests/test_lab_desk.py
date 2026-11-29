from datetime import date
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.browser_demo import BROWSER_PASSWORD, create_browser_engine, seed_browser_database
from backend.main import app
from backend.models import LabOrder, LabVisit


class LabDeskTests(TestCase):
    def setUp(self):
        self.engine = create_browser_engine()
        seed_browser_database(self.engine)
        self.addCleanup(self.engine.dispose)
        self.enterContext(patch("backend.main.engine", self.engine))
        self.client = self.enterContext(TestClient(app))
        self.desk = self.login("phlebotomist")
        self.staff = self.login("clinician")
        with Session(self.engine) as db:
            self.order = db.scalar(select(LabOrder.id).where(LabOrder.status == "ordered"))

    def login(self, user):
        token = self.client.post("/auth/login", json={"username": user, "password": BROWSER_PASSWORD}).json()["access_token"]
        return {"Authorization": "Bearer " + token}

    def test_draw_and_check_out_independently_of_result_release(self):
        visit = self.client.post("/lab-desk/patients/1/check-in", headers=self.desk).json()["visit_id"]
        self.assertEqual(self.client.post("/lab-desk/patients/1/check-in", headers=self.desk).json()["visit_id"], visit)
        path = f"/lab-desk/visits/{visit}/orders/{self.order}/collect"
        for _ in range(2):
            self.assertEqual(self.client.post(path, headers=self.desk).status_code, 204)
        self.assertEqual(self.client.post(f"/lab-desk/visits/{visit}/check-out", headers=self.desk).status_code, 204)
        self.assertEqual(self.client.get("/lab-desk/queue", headers=self.desk).json(), [])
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

    def test_no_draw_checkout_leaves_order_open_and_role_is_limited(self):
        visit = self.client.post("/lab-desk/patients/1/check-in", headers=self.desk).json()["visit_id"]
        self.client.post(f"/lab-desk/visits/{visit}/check-out", headers=self.desk)
        self.assertIsNone(self.client.get("/lab-desk/queue", headers=self.desk).json()[0]["visit_id"])
        self.assertEqual(self.client.post(f"/lab-desk/visits/{visit}/orders/{self.order}/collect", headers=self.desk).status_code, 409)
        self.assertEqual(self.client.get("/patients/1", headers=self.desk).status_code, 403)
        self.assertEqual(self.client.get("/lab-desk/queue", headers=self.login("jordan.lee")).status_code, 403)
