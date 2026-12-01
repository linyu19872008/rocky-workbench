import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import workbench.repos.git as git_module
from tests.support import remove_tree
from workbench.repos.config_file import RepoSpec
from workbench.repos.git import sync_one


def run(args):
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "Test"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    result = subprocess.run(args, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise AssertionError(f"{args}\n{result.stderr}")
    return result


def commit(repo: Path, message: str):
    (repo / "a.txt").write_text(message + "\n", encoding="utf-8")
    run(["git", "-C", str(repo), "add", "a.txt"])
    run(["git", "-C", str(repo), "commit", "-m", message])


def branch_of(repo: Path) -> str:
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"], text=True).strip()


def spec(root: Path, name: str, branch: str | None, order: int = 0) -> RepoSpec:
    return RepoSpec(name, str(root), branch or "prod_21", True, order)


class GitSafetyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        seed = self.tmp / "seed"
        origin = self.tmp / "origin.git"
        run(["git", "init", "-b", "prod_21", str(seed)])
        commit(seed, "base")
        run(["git", "init", "--bare", "-b", "prod_21", str(origin)])
        run(["git", "-C", str(seed), "remote", "add", "origin", str(origin)])
        run(["git", "-C", str(seed), "push", "-u", "origin", "prod_21"])
        run(["git", "-C", str(seed), "checkout", "-b", "test_21"])
        commit(seed, "test-v1")
        run(["git", "-C", str(seed), "push", "-u", "origin", "test_21"])
        run(["git", "-C", str(seed), "checkout", "prod_21"])

        def clone(name: str) -> Path:
            dest = self.tmp / name
            run(["git", "clone", "-b", "prod_21", str(origin), str(dest)])
            return dest

        self.behind = clone("behind")
        self.dirty = clone("dirty")
        (self.dirty / "a.txt").write_text("local edit\n", encoding="utf-8")
        self.split = clone("split")
        run(["git", "-C", str(self.split), "checkout", "--track", "origin/test_21"])
        commit(self.split, "split-local")
        run(["git", "-C", str(self.split), "checkout", "prod_21"])

        commit(seed, "prod-more")
        run(["git", "-C", str(seed), "push", "origin", "prod_21"])
        run(["git", "-C", str(seed), "checkout", "test_21"])
        commit(seed, "test-v2")
        run(["git", "-C", str(seed), "push", "origin", "test_21"])

    def test_fast_forward_updates_clean_repo(self):
        outcome = sync_one(spec(self.tmp, "behind", None))
        self.assertEqual(outcome.kind, "updated")
        self.assertEqual((self.behind / "a.txt").read_text(encoding="utf-8"), "prod-more\n")
        self.assertEqual(branch_of(self.behind), "prod_21")

    def test_already_current_repo_reports_up_to_date(self):
        first = sync_one(spec(self.tmp, "behind", None))
        self.assertEqual(first.kind, "updated")
        second = sync_one(spec(self.tmp, "behind", None))
        self.assertEqual(second.kind, "uptodate")
        self.assertEqual(second.detail, "Up to date")

    def test_dirty_worktree_is_left_untouched(self):
        outcome = sync_one(spec(self.tmp, "dirty", None))
        self.assertEqual(outcome.kind, "skipped")
        self.assertIn("local change", outcome.detail)
        self.assertEqual((self.dirty / "a.txt").read_text(encoding="utf-8"), "local edit\n")
        self.assertEqual(branch_of(self.dirty), "prod_21")

    def test_diverged_target_branch_is_not_checked_out(self):
        before = branch_of(self.split)
        outcome = sync_one(spec(self.tmp, "split", "test_21"))
        self.assertEqual(outcome.kind, "failed")
        self.assertIn("not switching", outcome.detail)
        self.assertEqual(branch_of(self.split), before)
        self.assertEqual((self.split / "a.txt").read_text(encoding="utf-8"), "base\n")


if __name__ == "__main__":
    unittest.main()


class GitCommandTest(unittest.TestCase):
    @mock.patch.object(git_module, "_run_process")
    def test_windows_git_uses_utf8_and_long_paths(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        with mock.patch.object(git_module.os, "name", "nt"):
            git_module.git("C:\\repo", "status", "--porcelain")

        command = run.call_args.args[0]
        env = run.call_args.args[1]
        self.assertIn("core.quotepath=false", command)
        self.assertIn("core.longpaths=true", command)
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(env["GCM_INTERACTIVE"], "Never")
        self.assertEqual(env["SSH_ASKPASS_REQUIRE"], "never")

    @mock.patch.object(git_module, "_run_process")
    def test_posix_git_does_not_enable_windows_long_paths(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        with mock.patch.object(git_module.os, "name", "posix"):
            git_module.git("/repo", "status", "--porcelain")

        command = run.call_args.args[0]
        env = run.call_args.args[1]
        self.assertNotIn("core.longpaths=true", command)
        self.assertIn("GIT_TERMINAL_PROMPT", env)

    def test_process_timeout_kills_the_tree(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            git_module._run_process(
                [sys.executable, "-c", "import time; time.sleep(5)"],
                os.environ.copy(),
                0.5,
            )

    def test_cancel_token_kills_the_process(self):
        token = git_module.CancelToken()
        threading.Timer(0.2, token.cancel).start()
        started = time.monotonic()
        with self.assertRaises(git_module.OperationCancelled):
            git_module._run_process(
                [sys.executable, "-c", "import time; time.sleep(10)"],
                os.environ.copy(),
                10,
                token,
            )
        self.assertLess(time.monotonic() - started, 5)
