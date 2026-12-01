import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.support import remove_tree
from workbench.doctor.manifest import load_manifest


def toml_path(path: Path) -> str:
    return json.dumps(str(path))


class DoctorManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.tmp)
        self.manifest = self.tmp / "rocky-workbench.toml"

    def write(self, text: str) -> Path:
        self.manifest.write_text(text, encoding="utf-8")
        return self.manifest

    def test_missing_manifest_is_reported_without_creating_it(self):
        loaded = load_manifest(self.tmp / "missing.toml")
        self.assertFalse(loaded.exists)
        self.assertFalse((self.tmp / "missing.toml").exists())

    def test_single_file_supports_multiple_directories(self):
        first = self.tmp / "one"
        second = self.tmp / "two"
        first.mkdir()
        second.mkdir()
        self.write(
            f'''version = 1
[doctor]
required_tools = ["python>=3.11", "git"]
min_free_gb = 1
warn_free_gb = 2
network = true

[[directory]]
path = {toml_path(first)}
required_env = ["DATABASE_URL"]
optional_env = ["SENTRY_DSN"]

[[directory.ports]]
name = "api"
port = 8000
required = true
health = "/healthz"

[[directory.certificates]]
path = "cert.pem"
warn_days = 7

[[directory]]
path = {toml_path(second)}
required_env = []
'''
        )
        loaded = load_manifest(self.manifest)
        self.assertTrue(loaded.exists)
        self.assertEqual(loaded.required_tools[0].name, "python")
        self.assertEqual(loaded.required_tools[0].minimum, (3, 11))
        self.assertTrue(loaded.network)
        self.assertEqual(len(loaded.directories), 2)
        self.assertEqual(loaded.directories[0].ports[0].port, 8000)
        self.assertEqual(loaded.directories[0].certificates[0].warn_days, 7)
        self.assertFalse(any(issue.severity == "fail" for issue in loaded.issues))

    def test_version_must_be_one(self):
        self.write("version = 2\n[doctor]\nrequired_tools = []\n")
        loaded = load_manifest(self.manifest)
        self.assertTrue(any("version must be 1" in issue.message for issue in loaded.issues))

    def test_duplicate_directory_is_rejected(self):
        directory = self.tmp / "one"
        directory.mkdir()
        self.write(
            f'''version = 1
[doctor]
required_tools = []

[[directory]]
path = {toml_path(directory)}

[[directory]]
path = {toml_path(directory)}
'''
        )
        loaded = load_manifest(self.manifest)
        self.assertTrue(any("duplicate directory" in issue.message for issue in loaded.issues))

    def test_certificate_cannot_escape_directory(self):
        directory = self.tmp / "one"
        directory.mkdir()
        self.write(
            f'''version = 1
[doctor]
required_tools = []

[[directory]]
path = {toml_path(directory)}

[[directory.certificates]]
path = "../outside.pem"
'''
        )
        loaded = load_manifest(self.manifest)
        self.assertTrue(any("escapes the directory" in issue.message for issue in loaded.issues))

    def test_unknown_top_level_key_is_a_warning(self):
        self.write("version = 1\nsurprise = true\n[doctor]\nrequired_tools = []\n")
        loaded = load_manifest(self.manifest)
        self.assertTrue(any("unknown top-level key" in issue.message for issue in loaded.issues))
        self.assertFalse(any(issue.severity == "fail" for issue in loaded.issues))
