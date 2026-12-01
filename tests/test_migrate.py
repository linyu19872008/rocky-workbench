import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

from tests.support import remove_tree
from workbench.repos.config_file import ConfigError
from workbench.repos.migrate import apply_migrations, migrations_dir
from workbench.repos.store import ensure_ready, list_repos


class MigrateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        self.db = self.tmp / "workbench.db"

    def test_fresh_db_applies_baseline(self):
        ensure_ready(self.db)
        conn = sqlite3.connect(self.db)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
        conn.close()
        self.assertIn("directories", tables)
        self.assertIn("repos", tables)
        self.assertIn("schema_migrations", tables)
        self.assertEqual(versions, [1])
        self.assertTrue((migrations_dir() / "001_baseline.sql").is_file())

    def test_existing_catalog_is_stamped_without_losing_rows(self):
        conn = sqlite3.connect(self.db)
        conn.executescript(
            """
            CREATE TABLE directories (
                id INTEGER PRIMARY KEY,
                path TEXT NOT NULL UNIQUE
            );
            CREATE TABLE repos (
                id INTEGER PRIMARY KEY,
                directory_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                branch TEXT NOT NULL,
                enabled INTEGER NOT NULL,
                position INTEGER NOT NULL
            );
            INSERT INTO directories (path) VALUES ('/tmp/code');
            INSERT INTO repos (directory_id, name, branch, enabled, position)
            VALUES (1, 'alpha', 'prod_21', 1, 0);
            """
        )
        conn.close()

        ensure_ready(self.db)
        conn = sqlite3.connect(self.db)
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
        count = conn.execute("SELECT COUNT(*) FROM repos").fetchone()[0]
        conn.close()
        self.assertEqual(versions, [1])
        self.assertEqual(count, 1)
        self.assertEqual([spec.name for spec in list_repos(self.db)], ["alpha"])

    def test_ensure_ready_is_idempotent(self):
        ensure_ready(self.db)
        ensure_ready(self.db)
        conn = sqlite3.connect(self.db)
        count = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
        conn.close()
        self.assertEqual(count, 1)

    def test_failed_migration_does_not_advance_version(self):
        bad_dir = self.tmp / "migrations"
        bad_dir.mkdir(parents=True)
        (bad_dir / "001_ok.sql").write_text("CREATE TABLE ok (id INTEGER PRIMARY KEY);", encoding="utf-8")
        (bad_dir / "002_bad.sql").write_text("CREATE TABLE broken (;", encoding="utf-8")

        conn = sqlite3.connect(self.db)
        with self.assertRaises(ConfigError) as caught:
            apply_migrations(conn, root=self.tmp)
        self.assertIn("002_bad.sql", str(caught.exception))
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        conn.close()
        self.assertEqual(versions, [1])
        self.assertIn("ok", tables)
        self.assertNotIn("broken", tables)


if __name__ == "__main__":
    unittest.main()
