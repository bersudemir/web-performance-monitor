"""PostgreSQL configuration and applied migration checks."""

import os
import unittest
from unittest.mock import patch

from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from app.infrastructure.config import get_database_url
from app.infrastructure.database import engine


class DatabaseTests(unittest.TestCase):
    def test_database_configuration(self):
        settings = {
            "POSTGRES_DB": "test_database",
            "POSTGRES_USER": "test_user",
            "POSTGRES_PASSWORD": "test_password",
        }
        with patch.dict(os.environ, settings, clear=True), patch("app.infrastructure.config.load_dotenv"):
            url = get_database_url()
            self.assertEqual(url.drivername, "postgresql+psycopg")
            self.assertEqual((url.host, url.port), ("127.0.0.1", 5432))
            self.assertEqual((url.database, url.username, url.password),
                             ("test_database", "test_user", "test_password"))

            del os.environ["POSTGRES_DB"]
            with self.assertRaisesRegex(ValueError, "POSTGRES_DB"):
                get_database_url()

    def test_migration_is_applied_in_postgresql(self):
        with engine.connect() as connection:
            self.assertEqual(MigrationContext.configure(connection).get_current_revision(), "0001")
            database = inspect(connection)
            self.assertTrue({"sites", "check_results"}.issubset(database.get_table_names()))
            indexes = database.get_indexes("check_results")
            self.assertIn(["site_id", "checked_at"], [index["column_names"] for index in indexes])
