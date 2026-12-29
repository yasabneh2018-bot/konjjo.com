import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import _filter_discovery_gender
from app.database import Base
from app.models import User


class DiscoveryGenderFilterTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def filtered_ids(self, viewer, candidates):
        self.session.add(viewer)
        self.session.add_all(candidates)
        self.session.flush()
        query = self.session.query(User).filter(User.tg_id != viewer.tg_id)
        return {
            user.tg_id
            for user in _filter_discovery_gender(query, viewer).all()
        }

    @staticmethod
    def user(tg_id, gender, interested_in):
        return User(
            tg_id=tg_id,
            name=f"User {tg_id}",
            age=25,
            gender=gender,
            interested_in=interested_in,
        )

    def test_man_only_sees_women_who_accept_men(self):
        viewer = self.user(1, "Man", "Everyone")
        candidates = [
            self.user(10, "Woman", "Men"),
            self.user(11, "Woman", "Everyone"),
            self.user(12, "Woman", "Women"),
            self.user(13, "Man", "Everyone"),
            self.user(14, "Non-binary", "Everyone"),
        ]

        self.assertEqual(self.filtered_ids(viewer, candidates), {10, 11})

    def test_woman_only_sees_men_who_accept_women(self):
        viewer = self.user(2, "Woman", "Everyone")
        candidates = [
            self.user(20, "Man", "Women"),
            self.user(21, "Man", "Everyone"),
            self.user(22, "Man", "Men"),
            self.user(23, "Woman", "Everyone"),
        ]

        self.assertEqual(self.filtered_ids(viewer, candidates), {20, 21})

    def test_non_binary_viewer_keeps_gender_and_reciprocal_preferences(self):
        viewer = self.user(3, "Non-binary", "Men")
        candidates = [
            self.user(30, "Man", "Everyone"),
            self.user(31, "Man", "Men"),
            self.user(32, "Woman", "Everyone"),
            self.user(33, "Non-binary", "Everyone"),
        ]

        self.assertEqual(self.filtered_ids(viewer, candidates), {30})


if __name__ == "__main__":
    unittest.main()
