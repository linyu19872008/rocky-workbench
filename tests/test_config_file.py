import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.support import remove_tree
from workbench.repos.config_file import ConfigError, adopt_legacy_db, default_db_path
from workbench.repos.store import add_directory, add_repo, ensure_ready, list_directories, list_repos, remove_repo


def git_init(path: Path) -> None:
    path.mkdir()
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        }
    )
    subprocess.run(["git", "init", "-b", "main", str(path)], check=True, env=env, capture_output=True)
    subprocess.run(
        ["git", "-C", str(path), "commit", "--allow-empty", "-m", "init"],
        check=True,
        env=env,
        capture_output=True,
    )


class CatalogStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        self.db = self.tmp / "workbench.db"
        self.user_db = default_db_path()
        self.user_db_before = self.user_db.read_bytes() if self.user_db.exists() else None

    def tearDown(self):
        after = self.user_db.read_bytes() if self.user_db.exists() else None
        self.assertEqual(after, self.user_db_before)

    def test_ready_migrates_legacy_catalog_and_keeps_rows(self):
        conn = sqlite3.connect(self.db)
        conn.execute("CREATE TABLE directories (id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE)")
        conn.execute(
            """
            CREATE TABLE repos (
                id INTEGER PRIMARY KEY,
                directory_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                branch TEXT NOT NULL,
                enabled INTEGER NOT NULL,
                position INTEGER NOT NULL
            )
            """
        )
        conn.execute("INSERT INTO directories (path) VALUES (?)", ("/tmp/code",))
        conn.execute(
            "INSERT INTO repos (directory_id, name, branch, enabled, position) VALUES (1, 'alpha', 'prod_21', 1, 0)"
        )
        conn.commit()
        conn.close()

        ensure_ready(self.db)
        conn = sqlite3.connect(self.db)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
        conn.close()
        self.assertIn("schema_migrations", tables)
        self.assertEqual(versions, [1])
        self.assertEqual([spec.name for spec in list_repos(self.db)], ["alpha"])

    @unittest.skipUnless(os.name == "nt", "Windows paths are case-insensitive")
    def test_directory_is_case_insensitive_on_windows(self):
        root = self.tmp / "code"
        root.mkdir()
        first = add_directory(self.db, str(root))
        second = add_directory(self.db, str(root).upper())
        self.assertEqual(first.id, second.id)
        self.assertEqual(len(list_directories(self.db)), 1)

    @unittest.skipUnless(os.name == "nt", "Windows paths are case-insensitive")
    def test_repo_name_is_case_insensitive_on_windows(self):
        root = self.tmp / "code"
        root.mkdir()
        git_init(root / "alpha")
        directory = add_directory(self.db, str(root))
        add_repo(self.db, directory.id, "alpha", "prod_21", True)
        with self.assertRaises(ConfigError) as caught:
            add_repo(self.db, directory.id, "ALPHA", "prod_21", True)
        self.assertIn("already in the catalog", str(caught.exception))

    def test_duplicate_project_is_rejected(self):
        root = self.tmp / "code"
        root.mkdir()
        git_init(root / "alpha")
        directory = add_directory(self.db, str(root))
        add_repo(self.db, directory.id, "alpha", "prod_21", True)
        with self.assertRaises(ConfigError) as caught:
            add_repo(self.db, directory.id, "alpha", "test_21", True)
        self.assertIn("already in the catalog", str(caught.exception))

    def test_remove_paused_repo_keeps_directory_and_files(self):
        root = self.tmp / "code"
        root.mkdir()
        git_init(root / "alpha")
        marker = root / "alpha" / "keep.txt"
        marker.write_text("stay\n", encoding="utf-8")
        git_init(root / "beta")
        directory = add_directory(self.db, str(root))
        paused = add_repo(self.db, directory.id, "alpha", "prod_21", False)
        add_repo(self.db, directory.id, "beta", "main", True)
        remove_repo(self.db, paused.id)
        self.assertEqual([item.name for item in list_repos(self.db)], ["beta"])
        self.assertEqual([item.path for item in list_directories(self.db)], [str(root.resolve())])
        self.assertTrue((root / "alpha" / ".git").exists())
        self.assertEqual(marker.read_text(encoding="utf-8"), "stay\n")

    def test_enabled_repo_cannot_be_removed(self):
        root = self.tmp / "code"
        root.mkdir()
        git_init(root / "alpha")
        directory = add_directory(self.db, str(root))
        active = add_repo(self.db, directory.id, "alpha", "prod_21", True)
        with self.assertRaises(ConfigError) as caught:
            remove_repo(self.db, active.id)
        self.assertIn("Disable", str(caught.exception))
        self.assertEqual([item.name for item in list_repos(self.db)], ["alpha"])

    def test_unknown_repo_cannot_be_removed(self):
        ensure_ready(self.db)
        with self.assertRaises(ConfigError) as caught:
            remove_repo(self.db, 99)
        self.assertIn("not found in catalog", str(caught.exception))

    def test_status_follows_saved_order(self):
        root = self.tmp / "code"
        root.mkdir()
        git_init(root / "alpha")
        git_init(root / "beta")
        directory = add_directory(self.db, str(root))
        add_repo(self.db, directory.id, "alpha", "prod_21", True)
        add_repo(self.db, directory.id, "beta", "test_21", True)
        result = subprocess.run(
            [sys.executable, "-m", "workbench", "--db", str(self.db), "status", "--no-fetch"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("group", result.stdout.lower())
        positions = [result.stdout.index(name) for name in ("alpha", "beta")]
        self.assertEqual(positions, sorted(positions))

    def test_unknown_name_exits_with_config_error(self):
        result = subprocess.run(
            [sys.executable, "-m", "workbench", "--db", str(self.tmp / "empty.db"), "status", "--no-fetch", "services"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Not in catalog", result.stderr)


class LegacyCatalogMoveTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.root)

    def test_legacy_file_moves_into_data_with_sidecars(self):
        legacy = self.root / "workbench.db"
        legacy.write_bytes(b"catalog")
        (self.root / "workbench.db-wal").write_bytes(b"wal")
        (self.root / "workbench.db-shm").write_bytes(b"shm")
        adopt_legacy_db(self.root / "data" / "workbench.db", root=self.root)
        self.assertEqual((self.root / "data" / "workbench.db").read_bytes(), b"catalog")
        self.assertEqual((self.root / "data" / "workbench.db-wal").read_bytes(), b"wal")
        self.assertEqual((self.root / "data" / "workbench.db-shm").read_bytes(), b"shm")
        self.assertFalse(legacy.exists())

    def test_existing_data_file_is_kept(self):
        (self.root / "data").mkdir()
        (self.root / "data" / "workbench.db").write_bytes(b"current")
        (self.root / "workbench.db").write_bytes(b"old")
        adopt_legacy_db(self.root / "data" / "workbench.db", root=self.root)
        self.assertEqual((self.root / "data" / "workbench.db").read_bytes(), b"current")
        self.assertEqual((self.root / "workbench.db").read_bytes(), b"old")

    def test_explicit_db_path_is_not_moved(self):
        legacy = self.root / "workbench.db"
        legacy.write_bytes(b"stay")
        adopt_legacy_db(self.root / "other.db", root=self.root)
        self.assertEqual(legacy.read_bytes(), b"stay")
        self.assertFalse((self.root / "data").exists())


if __name__ == "__main__":
    unittest.main()
