import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Response
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import api
from app.database import Base
from app.models import User
from app.security import create_telegram_session


ADMIN_ID = 7902432584


class AdminLoginTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {"ADMIN_ID": str(ADMIN_ID), "BOT_TOKEN": "test-bot-token", "COOKIE_SECURE": "1"},
        )
        self.environment.start()
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.environment.stop()

    @patch("app.api.verify_telegram_login", return_value={"id": ADMIN_ID})
    def test_authorized_telegram_login_creates_admin_session_without_dating_profile(self, _):
        response = Response()

        result = api.admin_telegram_login(
            api.TelegramLoginIn(
                id=ADMIN_ID,
                first_name="Admin",
                auth_date=1,
                hash="verified-by-mock",
            ),
            response,
            self.db,
        )

        admin = self.db.query(User).filter_by(tg_id=ADMIN_ID).one()
        self.assertTrue(result["is_admin"])
        self.assertEqual(admin.name, "Admin")
        self.assertEqual(admin.gender, "")
        self.assertIn("tg_session=", response.headers["set-cookie"])
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertIn("secure", response.headers["set-cookie"].lower())
        self.assertIs(api.current_user("", create_telegram_session(ADMIN_ID), self.db), admin)

    @patch("app.api.verify_telegram_login", return_value={"id": ADMIN_ID + 1})
    def test_other_telegram_accounts_cannot_create_admin_sessions(self, _):
        with self.assertRaises(HTTPException) as error:
            api.admin_telegram_login(
                api.TelegramLoginIn(
                    id=ADMIN_ID + 1,
                    first_name="Other",
                    auth_date=1,
                    hash="verified-by-mock",
                ),
                Response(),
                self.db,
            )

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(self.db.query(User).count(), 0)

    @patch("app.api.verify_telegram_init_data", return_value={"id": ADMIN_ID})
    def test_mini_app_login_requires_signed_admin_identity(self, _):
        response = Response()

        result = api.admin_miniapp_login(response, "verified-by-mock", self.db)

        self.assertTrue(result["is_admin"])
        self.assertEqual(self.db.query(User).filter_by(tg_id=ADMIN_ID).count(), 1)

    @patch("app.api.verify_telegram_init_data", return_value={"id": ADMIN_ID})
    def test_admin_auth_status_allows_dashboard_without_a_dating_profile(self, _):
        status = api.auth_status("verified-by-mock", "", self.db)

        self.assertTrue(status["authenticated"])
        self.assertTrue(status["has_profile"])
        self.assertTrue(status["is_admin"])


if __name__ == "__main__":
    unittest.main()
