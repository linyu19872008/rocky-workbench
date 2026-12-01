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

import workbench.repos.service as service_module
from tests.support import remove_tree
from workbench.repos.config_file import ConfigError, RepoSpec
from workbench.repos.git import CancelToken, Outcome
from workbench.repos.service import (
    FolderCancelled,
    OperationLock,
    available_repos,
    branch_choices,
    choose_folder,
    folder_script,
    pick_directory,
    run_all,
)
from workbench.repos.store import add_directory, add_repo, list_directories, remove_repo


def spec(name: str) -> RepoSpec:
    return RepoSpec(name, "/tmp", "prod_21", True, 0)


class RunAllTest(unittest.TestCase):
    def test_disconnect_does_not_wait_for_the_rest(self):
        release = threading.Event()

        def worker(item: RepoSpec) -> Outcome:
            if item.name == "slow":
                release.wait(2)
            return Outcome(item, "info", "prod_21", "prod_21", "in sync")

        def on_result(outcome: Outcome) -> None:
            if outcome.spec.name == "fast":
                raise ConnectionResetError("gone")

        started = time.monotonic()
        with self.assertRaises(ConnectionResetError):
            run_all([spec("fast"), spec("slow")], 2, worker, on_result)
        self.assertLess(time.monotonic() - started, 1.5)
        release.set()


class AvailableReposTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        self.root = self.tmp / "code"
        self.root.mkdir()
        self._git(self.root / "alpha")
        self._git(self.root / "beta", extra_branch="test_21")
        self._git(self.root / "chat-ops")
        (self.root / "notes").mkdir()

    def _git(self, path: Path, extra_branch: str | None = None) -> None:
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
        if extra_branch:
            subprocess.run(["git", "-C", str(path), "branch", extra_branch], check=True, env=env, capture_output=True)

    def test_available_repos_hide_names_already_in_the_catalog(self):
        db = self.tmp / "workbench.db"
        directory = add_directory(db, str(self.root))
        add_repo(db, directory.id, "alpha", "prod_21", True)
        add_repo(db, directory.id, "beta", "test_21", False)
        payload = available_repos(db, directory.id)
        self.assertEqual([item["name"] for item in payload["repos"]], ["chat-ops"])

    def test_removed_repo_shows_up_as_available_again(self):
        db = self.tmp / "workbench.db"
        directory = add_directory(db, str(self.root))
        paused = add_repo(db, directory.id, "alpha", "prod_21", False)
        remove_repo(db, paused.id)
        payload = available_repos(db, directory.id)
        self.assertIn("alpha", [item["name"] for item in payload["repos"]])
        self.assertTrue((self.root / "alpha" / ".git").exists())

    def test_branch_choices_are_local_names(self):
        db = self.tmp / "workbench.db"
        directory = add_directory(db, str(self.root))
        add_repo(db, directory.id, "beta", "test_21", False)
        payload = branch_choices(db, directory.id, "beta")
        self.assertEqual(payload["branches"], ["main", "test_21"])
        self.assertEqual(payload["current"], "main")


class FolderPickTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)

    @unittest.skipUnless(sys.platform == "darwin", "AppleScript folder picker")
    def test_script_starts_in_an_existing_directory(self):
        script = folder_script(str(self.tmp))
        self.assertIn("Select the directory that contains your code", script)
        self.assertIn(str(self.tmp), script)

    @unittest.skipUnless(sys.platform == "darwin", "AppleScript folder picker")
    def test_script_skips_a_missing_default(self):
        self.assertNotIn("default location", folder_script(str(self.tmp / "missing")))

    def test_cancel_is_not_an_error(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 1, "", "execution error: User canceled. (-128)")

        with (
            mock.patch.object(service_module.sys, "platform", "darwin"),
            mock.patch.object(service_module.os, "name", "posix"),
        ):
            with self.assertRaises(FolderCancelled):
                choose_folder(runner=runner)

    def test_chosen_path_drops_the_trailing_slash(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, "/tmp/code/\n", "")

        with (
            mock.patch.object(service_module.sys, "platform", "darwin"),
            mock.patch.object(service_module.os, "name", "posix"),
        ):
            self.assertEqual(choose_folder(runner=runner), "/tmp/code")

    def test_windows_picker_uses_powershell(self):
        seen = {}

        def runner(args, **kwargs):
            seen["args"] = args
            seen["env"] = kwargs.get("env")
            return subprocess.CompletedProcess(args, 0, "C:\\Users\\me\\code\r\n", "")

        executable = "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
        with (
            mock.patch.object(service_module.sys, "platform", "win32"),
            mock.patch.object(service_module.os, "name", "nt"),
            mock.patch.object(service_module.shutil, "which", return_value=executable),
        ):
            self.assertEqual(choose_folder(runner=runner), "C:\\Users\\me\\code")

        self.assertEqual(seen["args"][0], executable)
        self.assertIn("-STA", seen["args"])
        self.assertIn("FolderBrowserDialog", seen["args"][-1])
        self.assertIsInstance(seen["env"], dict)

    def test_windows_picker_cancel_is_not_an_error(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 2, "", "")

        with (
            mock.patch.object(service_module.sys, "platform", "win32"),
            mock.patch.object(service_module.os, "name", "nt"),
            mock.patch.object(service_module.shutil, "which", return_value="powershell.exe"),
        ):
            with self.assertRaises(FolderCancelled):
                choose_folder(runner=runner)

    def test_picker_unavailable_is_a_config_error(self):
        with (
            mock.patch.object(service_module.sys, "platform", "linux"),
            mock.patch.object(service_module.os, "name", "posix"),
        ):
            with self.assertRaises(ConfigError) as caught:
                choose_folder()
        self.assertEqual(caught.exception.code, "picker_unavailable")

    def test_windows_picker_without_powershell_is_unavailable(self):
        with (
            mock.patch.object(service_module.sys, "platform", "win32"),
            mock.patch.object(service_module.os, "name", "nt"),
            mock.patch.object(service_module.shutil, "which", return_value=None),
        ):
            with self.assertRaises(ConfigError) as caught:
                choose_folder()
        self.assertEqual(caught.exception.code, "picker_unavailable")

    def test_cancel_does_not_register_a_directory(self):
        db = self.tmp / "workbench.db"

        def chooser(default):
            raise FolderCancelled()

        self.assertIsNone(pick_directory(db, chooser))
        self.assertEqual(list_directories(db), [])

    def test_chosen_folder_is_registered_once(self):
        db = self.tmp / "workbench.db"
        seen = []

        def chooser(default):
            seen.append(default)
            return str(self.tmp)

        first = pick_directory(db, chooser)
        second = pick_directory(db, chooser)
        self.assertEqual(seen[0], None)
        self.assertEqual(first.id, second.id)
        self.assertEqual(len(list_directories(db)), 1)

    def test_only_one_dialog_at_a_time(self):
        db = self.tmp / "workbench.db"
        started = threading.Event()
        release = threading.Event()

        def chooser(default):
            started.set()
            release.wait(2)
            return str(self.tmp)

        thread = threading.Thread(target=lambda: pick_directory(db, chooser))
        thread.start()
        self.assertTrue(started.wait(2))
        with self.assertRaises(ConfigError) as caught:
            pick_directory(db, lambda default: str(self.tmp))
        self.assertIn("Folder picker already open", str(caught.exception))
        release.set()
        thread.join(2)


if __name__ == "__main__":
    unittest.main()


class OperationLockTest(unittest.TestCase):
    def test_current_operation_can_be_cancelled(self):
        lock = OperationLock()
        token = CancelToken()
        self.assertTrue(lock.acquire())
        try:
            lock.set_current(token)
            self.assertTrue(lock.cancel_current())
            self.assertTrue(token.cancelled())
            lock.clear_current(token)
            self.assertFalse(lock.cancel_current())
        finally:
            lock.release()
