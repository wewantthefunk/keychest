import os
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

try:
    from fastapi.testclient import TestClient

    from app.main import app, readme_path
except ImportError:
    TestClient = None
    app = None
    readme_path = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class ReadmeEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.readme = ROOT / "docs" / "API.md"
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
        self.assertIn("### `GET /readme.html`", response.text)

    def test_default_path_is_the_api_guide(self) -> None:
        with mock.patch.dict(os.environ):
            del os.environ["KEYCHEST_README_FILE"]
            self.assertEqual(readme_path(), self.readme)

    def test_readme_html_renders_markdown(self) -> None:
        response = self.client.get("/readme.html")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("<!DOCTYPE html>", response.text)
        self.assertIn("<h1>Keychest API client guide</h1>", response.text)
        self.assertIn("<code>GET /readme.html</code>", response.text)
        self.assertIn("<table>", response.text)
        self.assertNotEqual(response.text, self.readme.read_text(encoding="utf-8"))
