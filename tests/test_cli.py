import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import __version__


class CliVersionTest(unittest.TestCase):
    def test_version_flag_reports_package_version(self):
        result = subprocess.run(
            [sys.executable, "-m", "workbench", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"rocky-workbench {__version__}")
