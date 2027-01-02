import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

try:
    from fastapi.testclient import TestClient

    from app.main import app
    from app.master_key import AUTHORIZED_VALUE, create_master_key, verify_master_key
except ImportError:
    TestClient = None
    app = None
    AUTHORIZED_VALUE = b"authorized"
    create_master_key = None
    verify_master_key = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class MasterKeyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "master.key"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_created_file_does_not_store_password_or_plaintext(self) -> None:
        create_master_key(self.path, "correct horse")
        contents = self.path.read_text(encoding="utf-8")
        self.assertNotIn("correct horse", contents)
        self.assertNotIn(AUTHORIZED_VALUE.decode("ascii"), contents)
        self.assertTrue(verify_master_key(self.path, "correct horse"))
        self.assertFalse(verify_master_key(self.path, "wrong horse"))


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class SetupEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "master.key"
        self.env = mock.patch.dict(
            os.environ,
            {"KEYCHEST_MASTER_KEY_FILE": str(self.path)},
        )
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.env.stop()
        self.tempdir.cleanup()

    def test_setup_creates_master_key_when_missing(self) -> None:
        response = self.client.post(
            "/setup", json={"master_password": "AAAbbb111!!!xx"}
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"status": "created"})
        self.assertTrue(self.path.is_file())
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertIn("token", payload)
        self.assertNotIn("AAAbbb111!!!xx", self.path.read_text(encoding="utf-8"))

    def test_setup_rejects_weak_password_on_create(self) -> None:
        response = self.client.post("/setup", json={"master_password": "short"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.path.exists())
        self.assertIn("at least 14 characters", response.json()["detail"])

    def test_setup_accepts_correct_password_without_rewriting_file(self) -> None:
        create_master_key(self.path, "first-secret")
        original = self.path.read_text(encoding="utf-8")

        response = self.client.post("/setup", json={"master_password": "first-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "authorized"})
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)

    def test_setup_rejects_wrong_password(self) -> None:
        create_master_key(self.path, "first-secret")
        original = self.path.read_text(encoding="utf-8")

        response = self.client.post("/setup", json={"master_password": "wrong-secret"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
