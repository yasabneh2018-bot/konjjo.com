import asyncio
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException

from app import api
from app.bot import (
    ADMIN_ID,
    ADMIN_LOGIN_URL,
    admin_login_keyboard,
    admin_menu,
    bot_commands,
    bot_help_text,
    configure_bot_commands,
    start_bot,
)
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


class BotCommandTests(unittest.TestCase):
    def test_admin_menu_button_opens_the_browser_sign_in_page(self):
        keyboard = admin_menu()
        admin_button = next(
            button
            for row in keyboard.keyboard
            for button in row
            if button.text == "Admin"
        )
        login_keyboard = admin_login_keyboard()
        login_button = login_keyboard.inline_keyboard[0][0]

        self.assertIsNone(admin_button.web_app)
        self.assertEqual(login_button.url, ADMIN_LOGIN_URL)
        self.assertTrue(ADMIN_LOGIN_URL.endswith("/ladmin"))

    def test_admin_commands_are_scoped_to_the_configured_admin_chat(self):
        async def configure():
            bot = Mock()
            bot.set_my_commands = AsyncMock()
            await configure_bot_commands(bot)
            return bot

        bot = asyncio.run(configure())
        user_commands, admin_commands = bot_commands()

        self.assertNotIn("admin", [command.command for command in user_commands])
        self.assertIn("admin", [command.command for command in admin_commands])
        self.assertNotIn("/admin", bot_help_text(False))
        self.assertIn("/admin", bot_help_text(True))
        self.assertEqual(bot.set_my_commands.await_count, 2)
        self.assertEqual(
            bot.set_my_commands.await_args_list[0].args,
            (user_commands,),
        )
        self.assertEqual(
            bot.set_my_commands.await_args_list[1].args,
            (admin_commands,),
        )
        self.assertEqual(
            bot.set_my_commands.await_args_list[1].kwargs["scope"].chat_id,
            ADMIN_ID,
        )

    def test_polling_restarts_after_an_unexpected_failure(self):
        bot = Mock()
        bot.session.close = AsyncMock()
        dispatcher = Mock()
        dispatcher.start_polling = AsyncMock(side_effect=RuntimeError("polling failed"))

        async def run():
            with (
                patch.dict(os.environ, {"BOT_TOKEN": "test-token"}),
                patch("app.bot.Bot", return_value=bot),
                patch("app.bot.configure_bot_commands", new_callable=AsyncMock),
                patch("app.bot.build_dispatcher", return_value=dispatcher),
                patch(
                    "app.bot.asyncio.sleep",
                    new_callable=AsyncMock,
                    side_effect=asyncio.CancelledError,
                ),
            ):
                with self.assertRaises(asyncio.CancelledError):
                    await start_bot()

        asyncio.run(run())

        dispatcher.start_polling.assert_awaited_once_with(bot)
        bot.session.close.assert_awaited_once_with()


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

    def test_configures_scoped_bot_commands_in_webhook_mode(self):
        async def run_lifespan():
            async with main.lifespan(main.app):
                pass

        environment = {
            "BOT_TOKEN": "test-token",
            "BOT_MODE": "webhook",
            "DATA_MIGRATION_FREEZE": "",
            "VERCEL": "",
        }
        with (
            patch.dict(os.environ, environment),
            patch("app.main.init_db"),
            patch(
                "app.main.configure_webhook_bot_commands",
                new_callable=AsyncMock,
            ) as configure_commands,
        ):
            asyncio.run(run_lifespan())

        configure_commands.assert_awaited_once_with()


if __name__ == "__main__":
    unittest.main()
