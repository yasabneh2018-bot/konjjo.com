import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import BigInteger, Integer

from app.database import TELEGRAM_ID_COLUMNS, widen_telegram_id_columns
from app.models import Base


class TelegramIdStorageTests(unittest.TestCase):
    def test_all_telegram_identity_columns_use_64_bit_types(self):
        for table_name, columns in TELEGRAM_ID_COLUMNS.items():
            table = Base.metadata.tables[table_name]
            for column_name in columns:
                with self.subTest(table=table_name, column=column_name):
                    self.assertIsInstance(table.c[column_name].type, BigInteger)

    def test_postgres_migration_widens_existing_integer_columns_in_place(self):
        inspected_columns = {
            table_name: [
                {
                    "name": column_name,
                    "type": BigInteger() if (table_name, column_name) == ("users", "tg_id") else Integer(),
                }
                for column_name in columns
            ]
            for table_name, columns in TELEGRAM_ID_COLUMNS.items()
        }
        inspector = Mock()
        inspector.get_columns.side_effect = lambda table: inspected_columns[table]
        connection = SimpleNamespace(
            dialect=SimpleNamespace(name="postgresql"),
            exec_driver_sql=Mock(),
        )

        with patch("app.database.inspect", return_value=inspector):
            widen_telegram_id_columns(connection)

        statements = [
            call.args[0]
            for call in connection.exec_driver_sql.call_args_list
        ]
        self.assertEqual(len(statements), sum(map(len, TELEGRAM_ID_COLUMNS.values())) - 1)
        self.assertNotIn(
            'ALTER TABLE "users" ALTER COLUMN "tg_id" TYPE BIGINT USING "tg_id"::BIGINT',
            statements,
        )
        self.assertIn(
            'ALTER TABLE "likes" ALTER COLUMN "from_tg" TYPE BIGINT USING "from_tg"::BIGINT',
            statements,
        )

    def test_sqlite_does_not_run_postgres_type_migration(self):
        connection = SimpleNamespace(
            dialect=SimpleNamespace(name="sqlite"),
            exec_driver_sql=Mock(),
        )

        widen_telegram_id_columns(connection)

        connection.exec_driver_sql.assert_not_called()


if __name__ == "__main__":
    unittest.main()
