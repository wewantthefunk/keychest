import os
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

try:
    from fastapi.testclient import TestClient

    from app.main import app
except ImportError:
    TestClient = None
    app = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class ReadmeEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.readme = ROOT / "README.md"
        self.env = mock.patch.dict(
            os.environ,
            {"KEYCHEST_README_FILE": str(self.readme)},
        )
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.env.stop()

    def test_readme_returns_markdown_file(self) -> None:
        response = self.client.get("/readme")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/plain", response.headers["content-type"])
        self.assertEqual(response.text, self.readme.read_text(encoding="utf-8"))
        self.assertIn("# Keychest API client guide", response.text)
        self.assertIn("### `GET /readme`", response.text)
