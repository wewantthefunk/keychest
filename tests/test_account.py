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

    from app.accounts import accounts_dir, hash_access_key_secret
    from app.main import app
    from app.master_key import create_master_key
except ImportError:
    TestClient = None
    accounts_dir = None
    hash_access_key_secret = None
    app = None
    create_master_key = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class AccountEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.master_key = Path(self.tempdir.name) / "master.key"
        self.accounts = Path(self.tempdir.name) / "accounts"
        self.env = mock.patch.dict(
            os.environ,
            {
                "KEYCHEST_MASTER_KEY_FILE": str(self.master_key),
                "KEYCHEST_ACCOUNTS_DIR": str(self.accounts),
            },
        )
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.env.stop()
        self.tempdir.cleanup()

    def test_account_requires_setup(self) -> None:
        response = self.client.post(
            "/account", json={"master_password": "AAAbbb111!!!xx"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.accounts.exists())

    def test_account_rejects_wrong_master_password(self) -> None:
        create_master_key(self.master_key, "AAAbbb111!!!xx")
        response = self.client.post(
            "/account", json={"master_password": "wrong-secret"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(self.accounts.exists())

    def test_account_returns_credentials_and_stores_hash_only(self) -> None:
        create_master_key(self.master_key, "AAAbbb111!!!xx")
        response = self.client.post(
            "/account", json={"master_password": "AAAbbb111!!!xx"}
        )
        self.assertEqual(response.status_code, 201)

        payload = response.json()
        access_key_id = payload["access_key_id"]
        access_key_secret = payload["access_key_secret"]
        self.assertTrue(access_key_id)
        self.assertTrue(access_key_secret)
        self.assertNotEqual(access_key_id, access_key_secret)

        stored = accounts_dir() / f"{access_key_id}.json"
        self.assertTrue(stored.is_file())
        stored_text = stored.read_text(encoding="utf-8")
        stored_payload = json.loads(stored_text)
        self.assertEqual(stored_payload["access_key_id"], access_key_id)
        self.assertEqual(
            stored_payload["secret_hash"],
            hash_access_key_secret(access_key_id, access_key_secret),
        )
        self.assertNotIn(access_key_secret, stored_text)
        self.assertNotIn("AAAbbb111!!!xx", stored_text)


if __name__ == "__main__":
    unittest.main()
