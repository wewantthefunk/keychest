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
    from cryptography.fernet import Fernet

    from fastapi.testclient import TestClient

    from app.accounts import create_account
    from app.main import app
    from app.master_key import KDF_ITERATIONS, _derive_fernet, create_master_key
    from app.secrets import _salt_from_access_key_id, secret_path
except ImportError:
    Fernet = None
    TestClient = None
    create_account = None
    app = None
    KDF_ITERATIONS = None
    _derive_fernet = None
    create_master_key = None
    _salt_from_access_key_id = None
    secret_path = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class SecretEndpointTests(unittest.TestCase):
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
        create_master_key(self.master_key, "AAAbbb111!!!xx")
        credentials = create_account()
        self.access_key_id = credentials["access_key_id"]
        self.access_key_secret = credentials["access_key_secret"]

    def tearDown(self) -> None:
        self.env.stop()
        self.tempdir.cleanup()

    def test_store_secret_encrypts_and_indexes_by_name(self) -> None:
        response = self.client.post(
            "/secret",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": self.access_key_secret,
                "name": "db-password",
                "secret": "super-secret-value",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"status": "created", "name": "db-password"})

        path = secret_path(self.access_key_id, "db-password")
        self.assertTrue(path.is_file())
        stored_text = path.read_text(encoding="utf-8")
        self.assertNotIn("super-secret-value", stored_text)
        self.assertNotIn(self.access_key_secret, stored_text)

        payload = json.loads(stored_text)
        salt = _salt_from_access_key_id(self.access_key_id)
        fernet: Fernet = _derive_fernet(self.access_key_secret, salt, KDF_ITERATIONS)
        self.assertEqual(
            fernet.decrypt(payload["token"].encode("ascii")).decode("utf-8"),
            "super-secret-value",
        )

    def test_store_secret_rejects_bad_credentials(self) -> None:
        response = self.client.post(
            "/secret",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": "wrong-secret",
                "name": "db-password",
                "secret": "super-secret-value",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(secret_path(self.access_key_id, "db-password").exists())

    def test_retrieve_secret_returns_value(self) -> None:
        store = self.client.post(
            "/secret",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": self.access_key_secret,
                "name": "db-password",
                "secret": "super-secret-value",
            },
        )
        self.assertEqual(store.status_code, 201)

        response = self.client.post(
            "/secret/get",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": self.access_key_secret,
                "name": "db-password",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"secret": "super-secret-value"})

    def test_retrieve_secret_rejects_bad_credentials(self) -> None:
        store = self.client.post(
            "/secret",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": self.access_key_secret,
                "name": "db-password",
                "secret": "super-secret-value",
            },
        )
        self.assertEqual(store.status_code, 201)

        response = self.client.post(
            "/secret/get",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": "wrong-secret",
                "name": "db-password",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})

    def test_store_secret_rejects_unsafe_name(self) -> None:
        response = self.client.post(
            "/secret",
            json={
                "access_key_id": self.access_key_id,
                "access_key_secret": self.access_key_secret,
                "name": "../escape",
                "secret": "super-secret-value",
            },
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
