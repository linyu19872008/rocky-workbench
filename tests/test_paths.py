import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.repos import config_file


class DefaultDbPathTest(unittest.TestCase):
    def test_source_checkout_uses_repo_data(self):
        with mock.patch.dict(os.environ, {config_file.DB_ENV: ""}):
            self.assertEqual(config_file.default_db_path(), ROOT / "data" / "workbench.db")

    def test_env_override_wins(self):
        with mock.patch.dict(os.environ, {config_file.DB_ENV: "/tmp/custom.db"}):
            self.assertEqual(config_file.default_db_path(), Path("/tmp/custom.db"))

    def test_installed_layout_uses_user_data_dir(self):
        with (
            mock.patch.dict(os.environ, {config_file.DB_ENV: ""}),
            mock.patch.object(config_file, "source_checkout", return_value=None),
            mock.patch.object(config_file, "user_data_dir", return_value=Path("/tmp/user-data")),
        ):
            self.assertEqual(config_file.default_db_path(), Path("/tmp/user-data/workbench.db"))
