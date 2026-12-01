import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.repos.config_file import RepoSpec
from workbench.repos.git import Outcome
from workbench.server import WorkbenchHandler


class SyncEventTest(unittest.TestCase):
    def test_start_repo_row_and_done_are_emitted(self):
        events = []
        handler = object.__new__(WorkbenchHandler)
        spec = RepoSpec("alpha", "/tmp", "main", True, 0)
        result = Outcome(spec, "info", "main", "main", "in sync")

        def runner(on_start, on_result, cancel):
            on_start(spec)
            on_result(result)
            return [result]

        handler._run_streamed(events.append, "sync", ["alpha"], runner)

        self.assertEqual([event["type"] for event in events], ["start", "repo_start", "row", "done"])
        self.assertEqual(events[0]["total"], 1)
        self.assertEqual(events[1]["name"], "alpha")
        self.assertEqual(events[2]["row"]["name"], "alpha")
        self.assertIn("summary", events[3])

    def test_heartbeat_is_emitted_while_work_is_running(self):
        events = []
        handler = object.__new__(WorkbenchHandler)
        spec = RepoSpec("alpha", "/tmp", "main", True, 0)

        def runner(on_start, on_result, cancel):
            on_start(spec)
            time.sleep(2.2)
            return []

        handler._run_streamed(events.append, "sync", ["alpha"], runner)
        self.assertIn("heartbeat", [event["type"] for event in events])
