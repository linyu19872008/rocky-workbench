import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from http.server import ThreadingHTTPServer

import workbench.server as server_module
from tests.support import remove_tree
from workbench.repos.store import add_directory, add_repo
from workbench.server import WorkbenchHandler


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        self.db = self.tmp / "workbench.db"
        root = self.tmp / "code"
        root.mkdir()
        repo = root / "demo"
        repo.mkdir()
        env = os.environ.copy()
        env.update(
            {
                "GIT_AUTHOR_NAME": "test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }
        )
        subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, env=env, capture_output=True)
        subprocess.run(
            ["git", "-C", str(repo), "commit", "--allow-empty", "-m", "init"],
            check=True,
            env=env,
            capture_output=True,
        )
        directory = add_directory(self.db, str(root))
        add_repo(self.db, directory.id, "demo", "main", True)
        self.previous_db = WorkbenchHandler.db_path
        WorkbenchHandler.db_path = self.db
        self.addCleanup(self._restore_handler)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        host, port = self.httpd.server_address
        self.base = f"http://{host}:{port}"

    def test_menu_and_branch_edit(self):
        with urllib.request.urlopen(self.base + "/api/menus") as response:
            payload = json.load(response)
        self.assertEqual(payload["menus"][0]["id"], "repos")
        self.assertEqual(payload["menus"][0]["label"], "Repo sync")
        self.assertEqual(Path(payload["configPath"]).resolve(), self.db.resolve())

        with urllib.request.urlopen(self.base + "/") as response:
            html = response.read().decode("utf-8")
        self.assertIn("Rocky Workbench", html)

        with urllib.request.urlopen(self.base + "/api/repos") as response:
            catalog = json.load(response)
        demo = catalog["repos"][0]
        self.assertEqual(demo["name"], "demo")
        request = urllib.request.Request(
            self.base + f"/api/repos/{demo['id']}",
            data=json.dumps({"branch": "prod_21"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="PATCH",
        )
        with urllib.request.urlopen(request) as response:
            body = json.load(response)
        self.assertEqual(response.status, 200)
        self.assertEqual(body["row"]["name"], "demo")
        self.assertIn("prod_21", body["row"]["target"])
        conn = sqlite3.connect(self.db)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        conn.close()
        self.assertNotIn("meta", tables)

    def test_delete_removes_paused_record_only(self):
        with urllib.request.urlopen(self.base + "/api/repos") as response:
            catalog = json.load(response)
        demo = catalog["repos"][0]
        repo_dir = self.tmp / "code" / "demo"
        disable = urllib.request.Request(
            self.base + f"/api/repos/{demo['id']}",
            data=json.dumps({"enabled": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="PATCH",
        )
        with urllib.request.urlopen(disable) as response:
            self.assertEqual(response.status, 200)
        delete = urllib.request.Request(self.base + f"/api/repos/{demo['id']}", method="DELETE")
        with urllib.request.urlopen(delete) as response:
            body = json.load(response)
        self.assertEqual(response.status, 200)
        self.assertEqual(body["repos"], [])
        self.assertEqual(body["paused"], [])
        self.assertEqual(len(body["directories"]), 1)
        self.assertTrue((repo_dir / ".git").exists())
        again = urllib.request.Request(self.base + f"/api/repos/{demo['id']}", method="DELETE")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(again)
        self.assertEqual(caught.exception.code, 400)

    def test_delete_refuses_enabled_repo(self):
        with urllib.request.urlopen(self.base + "/api/repos") as response:
            catalog = json.load(response)
        demo = catalog["repos"][0]
        delete = urllib.request.Request(self.base + f"/api/repos/{demo['id']}", method="DELETE")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(delete)
        self.assertEqual(caught.exception.code, 400)
        detail = json.load(caught.exception)
        self.assertIn("Disable", detail["message"])
        with urllib.request.urlopen(self.base + "/api/repos") as response:
            after = json.load(response)
        self.assertEqual([item["name"] for item in after["repos"]], ["demo"])

    def test_cancelled_pick_writes_nothing(self):
        original = server_module.pick_directory
        server_module.pick_directory = lambda db_path: None
        self.addCleanup(setattr, server_module, "pick_directory", original)
        before = sqlite3.connect(self.db).execute("SELECT COUNT(*) FROM directories").fetchone()[0]
        request = urllib.request.Request(
            self.base + "/api/directories/pick",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request) as response:
            body = json.load(response)
        after = sqlite3.connect(self.db).execute("SELECT COUNT(*) FROM directories").fetchone()[0]
        self.assertTrue(body["cancelled"])
        self.assertEqual(after, before)

    def _restore_handler(self):
        WorkbenchHandler.db_path = self.previous_db


if __name__ == "__main__":
    unittest.main()
