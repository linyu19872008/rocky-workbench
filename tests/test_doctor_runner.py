import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.support import remove_tree
from workbench.doctor.runner import run_doctor
from workbench.repos.store import add_directory, add_repo, ensure_ready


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


class DoctorRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        self.db = self.tmp / "workbench.db"
        self.manifest = self.tmp / "rocky-workbench.toml"
        self.manifest.write_text(
            '''version = 1
[doctor]
required_tools = []
min_free_gb = 0
warn_free_gb = 0
network = false
''',
            encoding="utf-8",
        )

    def test_empty_catalog_still_returns_global_checks(self):
        ensure_ready(self.db)
        report = run_doctor(self.db, manifest_path=self.manifest)
        self.assertEqual(report.summary()["fail"], 0)
        self.assertTrue(any(check.id == "catalog.empty" for check in report.checks))
        self.assertTrue(any(check.category == "disk" for check in report.checks))

    def test_repository_status_is_reported_and_dirty_is_a_warning(self):
        ensure_ready(self.db)
        root = self.tmp / "code"
        root.mkdir()
        repo = root / "demo"
        git_init(repo)
        directory = add_directory(self.db, str(root))
        add_repo(self.db, directory.id, "demo", "main", True)
        report = run_doctor(self.db, manifest_path=self.manifest)
        repo_checks = [check for check in report.checks if check.id.startswith("repo.")]
        self.assertEqual(len(repo_checks), 1)
        self.assertEqual(repo_checks[0].severity, "pass")

        (repo / "dirty.txt").write_text("x\n", encoding="utf-8")
        report = run_doctor(self.db, manifest_path=self.manifest)
        repo_checks = [check for check in report.checks if check.id.startswith("repo.")]
        self.assertEqual(repo_checks[0].severity, "warn")
        self.assertIn("Commit or stash", repo_checks[0].fix)
