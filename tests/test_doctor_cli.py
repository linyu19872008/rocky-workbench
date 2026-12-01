import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.repos.store import ensure_ready


class DoctorCliTest(unittest.TestCase):
    def test_json_report_and_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = tmp_path / "workbench.db"
            manifest = tmp_path / "rocky-workbench.toml"
            manifest.write_text(
                '''version = 1
[doctor]
required_tools = []
min_free_gb = 0
warn_free_gb = 0
network = false
''',
                encoding="utf-8",
            )
            ensure_ready(db)
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "workbench",
                    "--db",
                    str(db),
                    "doctor",
                    "--manifest",
                    str(manifest),
                    "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["schema_version"], 1)
            self.assertIn("summary", payload)
            self.assertEqual(payload["summary"]["fail"], 0)
            self.assertTrue(any(check["id"] == "catalog.empty" for check in payload["checks"]))
