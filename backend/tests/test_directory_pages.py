import unittest
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.models import Base, Patient
from backend.patient_search import directory_page


class DirectoryPagesTests(unittest.TestCase):
    def test_duplicate_names_cross_pages_in_id_order_and_search_clamps_the_page(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add_all(Patient(first_name="Avery", last_name="Example", date_of_birth=date(1990, 1, 1),
                                    sex_at_birth="unknown") for _ in range(6))
            session.commit()
            first = directory_page(session, "Example, Avery", 0, 3)
            second = directory_page(session, "Example, Avery", 1, 3)
            self.assertEqual(first.total, 6)
            self.assertEqual([p.id for p in first.items + second.items], list(range(1, 7)))
            self.assertEqual(directory_page(session, "Example", 8, 3).page, 1)
            exact = directory_page(session, "#0005", 1, 3)
            self.assertEqual((exact.total, exact.page, exact.items[0].id), (1, 0, 5))
            self.assertEqual(set(exact.items[0].model_dump()), {
                "id", "first_name", "last_name", "preferred_name", "date_of_birth", "archived_at",
            })
            empty = directory_page(session, "Missing", 3, 3)
            self.assertEqual((empty.total, empty.page, empty.items), (0, 0, []))
