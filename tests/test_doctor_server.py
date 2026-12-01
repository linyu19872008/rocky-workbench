import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from http.server import ThreadingHTTPServer

from workbench.repos.store import ensure_ready
from workbench.server import WorkbenchHandler


class DoctorServerTest(unittest.TestCase):
    def test_stream_reports_start_results_and_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = tmp_path / "workbench.db"
            manifest = tmp_path / "rocky-workbench.toml"
            manifest.write_text(
                "version = 1\n[doctor]\nrequired_tools = []\nmin_free_gb = 0\nwarn_free_gb = 0\n",
                encoding="utf-8",
            )
            ensure_ready(db)
            previous = WorkbenchHandler.db_path
            WorkbenchHandler.db_path = db
            self.addCleanup(setattr, WorkbenchHandler, "db_path", previous)
            with mock.patch("workbench.doctor.manifest.default_manifest_path", return_value=manifest):
                httpd = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
                self.addCleanup(httpd.server_close)
                self.addCleanup(httpd.shutdown)
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                host, port = httpd.server_address
                url = f"http://{host}:{port}/api/doctor/stream?network=0"
                with urllib.request.urlopen(url, timeout=30) as response:
                    events = []
                    for raw in response:
                        line = raw.decode("utf-8").strip()
                        if not line.startswith("data:"):
                            continue
                        events.append(json.loads(line[5:].strip()))
                        if events[-1]["type"] in {"done", "error"}:
                            break
        self.assertGreaterEqual(len(events), 3)
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["summary"]["fail"], 0)
        self.assertTrue(any(event["type"] == "result" for event in events))
