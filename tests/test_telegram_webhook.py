import asyncio
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException

from app import api
from app.database import normalize_database_url
from app import main


class TelegramWebhookTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {"TELEGRAM_WEBHOOK_SECRET": "webhook-secret"},
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()

    def test_rejects_missing_or_incorrect_secret(self):
        request = Mock()
        request.headers = {"X-Telegram-Bot-Api-Secret-Token": "incorrect"}
        request.json = AsyncMock()

        with self.assertRaises(HTTPException) as error:
            asyncio.run(api.telegram_webhook(request))

        self.assertEqual(error.exception.status_code, 403)
        request.json.assert_not_awaited()

    def test_dispatches_valid_telegram_update(self):
        update = {"update_id": 123, "message": {"text": "/start"}}
        request = Mock()
        request.headers = {"X-Telegram-Bot-Api-Secret-Token": "webhook-secret"}
        request.json = AsyncMock(return_value=update)

        with patch("app.api.dispatch_webhook_update", new_callable=AsyncMock) as dispatch:
            response = asyncio.run(api.telegram_webhook(request))

        self.assertEqual(response, {"ok": True})
        dispatch.assert_awaited_once_with(update)

    def test_rejects_payload_without_integer_update_id(self):
        request = Mock()
        request.headers = {"X-Telegram-Bot-Api-Secret-Token": "webhook-secret"}
        request.json = AsyncMock(return_value={"update_id": True})

        with self.assertRaises(HTTPException) as error:
            asyncio.run(api.telegram_webhook(request))

        self.assertEqual(error.exception.status_code, 400)


class DatabaseUrlTests(unittest.TestCase):
    def test_normalizes_common_postgres_urls_for_psycopg(self):
        self.assertEqual(
            normalize_database_url("postgres://user:pass@host/db"),
            "postgresql+psycopg://user:pass@host/db",
        )
        self.assertEqual(
            normalize_database_url("postgresql://user:pass@host/db"),
            "postgresql+psycopg://user:pass@host/db",
        )

    def test_keeps_sqlite_for_local_development(self):
        self.assertEqual(
            normalize_database_url("sqlite:///./meet_match.db"),
            "sqlite:///./meet_match.db",
        )

    def test_rejects_unsupported_database_url(self):
        with self.assertRaises(ValueError):
            normalize_database_url("mysql://user:pass@host/db")


class MigrationFreezeTests(unittest.TestCase):
    def test_rejects_api_writes_during_migration_freeze(self):
        request = Mock()
        request.url.path = "/api/profile"
        request.method = "POST"
        next_handler = AsyncMock()

        with patch.dict(os.environ, {"DATA_MIGRATION_FREEZE": "1"}):
            response = asyncio.run(main.block_writes_during_migration(request, next_handler))

        self.assertEqual(response.status_code, 503)
        next_handler.assert_not_awaited()

    def test_pauses_polling_during_migration_freeze(self):
        async def run_lifespan():
            async with main.lifespan(main.app):
                pass

        environment = {
            "BOT_TOKEN": "test-token",
            "BOT_MODE": "polling",
            "DATA_MIGRATION_FREEZE": "1",
            "VERCEL": "",
        }
        with (
            patch.dict(os.environ, environment),
            patch("app.main.init_db"),
            patch("app.main.start_bot", new_callable=AsyncMock) as start_bot,
        ):
            asyncio.run(run_lifespan())

        start_bot.assert_not_called()


if __name__ == "__main__":
    unittest.main()
