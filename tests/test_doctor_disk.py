import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.support import remove_tree
from workbench.doctor.checks.disk import check_disk


class DoctorDiskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)

    def test_same_filesystem_is_reported_once(self):
        first = self.tmp / "one"
        second = self.tmp / "two"
        first.mkdir()
        second.mkdir()
        results = check_disk((first, second), 0, 0)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].severity, "pass")
        self.assertIn("free of", results[0].detail)
        self.assertNotIn("paths", results[0].detail)

    def test_low_space_is_a_failure(self):
        results = check_disk((self.tmp,), 10**9, 10**9)
        self.assertEqual(results[0].severity, "fail")
        self.assertIn("minimum is", results[0].detail)

    def test_missing_paths_are_skipped(self):
        results = check_disk((self.tmp / "missing",), 0, 0)
        self.assertEqual(results[0].severity, "skip")
