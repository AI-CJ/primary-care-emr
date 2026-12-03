from datetime import date
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.browser_demo import BROWSER_PASSWORD, create_browser_engine, seed_browser_database
from backend.main import app


class EncounterAttributionTests(TestCase):
    def test_reopened_note_and_addendum_show_their_authenticated_authors(self):
        engine = create_browser_engine()
        self.addCleanup(engine.dispose)
        seed_browser_database(engine)
        self.enterContext(patch("backend.main.engine", engine))
        client = self.enterContext(TestClient(app))

        def sign_in(username):
            response = client.post("/auth/login", json={"username": username, "password": BROWSER_PASSWORD})
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        clinician, admin = sign_in("clinician"), sign_in("admin")
        visits = "/patients/1/encounters"
        legacy = client.get(visits, headers=clinician).json()
        self.assertTrue(any(row["finalized_at"] and row["signer_name"] is None for row in legacy))
        draft = client.post(visits, headers=clinician, json=dict(visit_date=date.today().isoformat(),
            reason_for_visit="Test visit", assessment="Assessment", plan="Plan")).json()
        self.assertIsNone(draft["signer_name"])
        path = f"/encounters/{draft['id']}"
        signed = client.post(path + "/finalize", headers=clinician)
        self.assertEqual(signed.json()["signer_name"], "clinician")
        self.assertEqual(client.post(path + "/finalize", headers=admin).status_code, 409)
        self.assertEqual(client.post(path + "/addenda", headers=admin, json={"content":"Clarification"}).status_code, 201)
        saved = next(row for row in client.get(visits, headers=clinician).json() if row["id"] == draft["id"])
        self.assertEqual((saved["signer_name"], saved["finalized_at"]), ("clinician", signed.json()["finalized_at"]))
        addendum, = client.get(path + "/addenda", headers=clinician).json()
        self.assertEqual(addendum["author_name"], "admin")
        self.assertTrue(addendum["created_at"])
