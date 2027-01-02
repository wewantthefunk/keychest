import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))

from keychest.config import ConfigError, load_profile

CONFIG_TEXT = """
[default]
api_url = http://host.docker.internal:8080

[staging]
api_url = http://staging.example:8080/
"""


class LoadProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.tempdir.name) / ".env"
        self.config_path.write_text(CONFIG_TEXT, encoding="utf-8")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_loads_default_profile(self) -> None:
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            os.environ.pop("KEYCHEST_PROFILE", None)
            profile = load_profile()
        self.assertEqual(profile["name"], "default")
        self.assertEqual(profile["api_url"], "http://host.docker.internal:8080")

    def test_loads_named_profile_and_strips_slash(self) -> None:
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            profile = load_profile("staging")
        self.assertEqual(profile["name"], "staging")
        self.assertEqual(profile["api_url"], "http://staging.example:8080")

    def test_missing_profile(self) -> None:
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with self.assertRaises(ConfigError):
                load_profile("missing")


if __name__ == "__main__":
    unittest.main()
