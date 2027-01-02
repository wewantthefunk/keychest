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

    from app.accounts import create_account
    from app.backup import backup_secret_path, decrypt_with_master_password
    from app.main import app
    from app.master_key import create_master_key
except ImportError:
    TestClient = None
    create_account = None
    backup_secret_path = None
    decrypt_with_master_password = None
    app = None
    create_master_key = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class BackupEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.master_key = Path(self.tempdir.name) / "master.key"
        self.accounts = Path(self.tempdir.name) / "accounts"
        self.backups = Path(self.tempdir.name) / "backups" / "master"
        self.master_password = "AAAbbb111!!!xx"
        self.env = mock.patch.dict(
            os.environ,
            {
                "KEYCHEST_MASTER_KEY_FILE": str(self.master_key),
                "KEYCHEST_ACCOUNTS_DIR": str(self.accounts),
                "KEYCHEST_BACKUPS_DIR": str(self.backups),
            },
        )
        self.env.start()
        self.client = TestClient(app)
        create_master_key(self.master_key, self.master_password)

    def tearDown(self) -> None:
        self.env.stop()
        self.tempdir.cleanup()

    def _store(self, credentials: dict[str, str], name: str, secret: str) -> None:
        response = self.client.post(
            "/secret",
            json={
                "access_key_id": credentials["access_key_id"],
                "access_key_secret": credentials["access_key_secret"],
                "name": name,
                "secret": secret,
            },
        )
        self.assertEqual(response.status_code, 201)

    def test_backup_reencrypts_secrets_under_master_and_access_key_id(self) -> None:
        first = create_account()
        second = create_account()
        self._store(first, "shared-name", "first-value")
        self._store(second, "shared-name", "second-value")

        response = self.client.post(
            "/backup",
            json={
                "master_password": self.master_password,
                "access_key_id": first["access_key_id"],
                "access_key_secret": first["access_key_secret"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        response = self.client.post(
            "/backup",
            json={
                "master_password": self.master_password,
                "access_key_id": second["access_key_id"],
                "access_key_secret": second["access_key_secret"],
            },
        )
        self.assertEqual(response.status_code, 200)

        first_path = backup_secret_path(first["access_key_id"], "shared-name")
        second_path = backup_secret_path(second["access_key_id"], "shared-name")
        self.assertTrue(first_path.is_file())
        self.assertTrue(second_path.is_file())
        self.assertNotEqual(first_path, second_path)

        first_payload = json.loads(first_path.read_text(encoding="utf-8"))
        second_payload = json.loads(second_path.read_text(encoding="utf-8"))
        self.assertEqual(first_payload["account"], "master")
        self.assertEqual(first_payload["access_key_id"], first["access_key_id"])
        self.assertNotIn("first-value", first_path.read_text(encoding="utf-8"))
        self.assertEqual(
            decrypt_with_master_password(self.master_password, first_payload["token"]),
            "first-value",
        )
        self.assertEqual(
            decrypt_with_master_password(self.master_password, second_payload["token"]),
            "second-value",
        )

    def test_backup_rejects_wrong_master_password(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        response = self.client.post(
            "/backup",
            json={
                "master_password": "wrong-master",
                "access_key_id": credentials["access_key_id"],
                "access_key_secret": credentials["access_key_secret"],
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(self.backups.exists())

    def test_backup_rejects_wrong_access_secret(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        response = self.client.post(
            "/backup",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
                "access_key_secret": "wrong-secret",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(
            backup_secret_path(credentials["access_key_id"], "db-password").exists()
        )

    def test_retrieve_backup_secret_with_master_password(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        backup = self.client.post(
            "/backup",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
                "access_key_secret": credentials["access_key_secret"],
            },
        )
        self.assertEqual(backup.status_code, 200)

        response = self.client.post(
            "/backup/get",
            json={
                "master_password": self.master_password,
                "name": "db-password",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["secret"], "super-secret-value")
        self.assertEqual(response.json()["name"], "db-password")
        self.assertEqual(response.json()["access_key_id"], credentials["access_key_id"])

    def test_retrieve_backup_secret_requires_access_key_id_when_names_collide(
        self,
    ) -> None:
        first = create_account()
        second = create_account()
        self._store(first, "shared-name", "first-value")
        self._store(second, "shared-name", "second-value")
        for credentials in (first, second):
            backup = self.client.post(
                "/backup",
                json={
                    "master_password": self.master_password,
                    "access_key_id": credentials["access_key_id"],
                    "access_key_secret": credentials["access_key_secret"],
                },
            )
            self.assertEqual(backup.status_code, 200)

        ambiguous = self.client.post(
            "/backup/get",
            json={
                "master_password": self.master_password,
                "name": "shared-name",
            },
        )
        self.assertEqual(ambiguous.status_code, 400)

        response = self.client.post(
            "/backup/get",
            json={
                "master_password": self.master_password,
                "name": "shared-name",
                "access_key_id": second["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["secret"], "second-value")

    def test_retrieve_backup_secret_rejects_wrong_master_password(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        backup = self.client.post(
            "/backup",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
                "access_key_secret": credentials["access_key_secret"],
            },
        )
        self.assertEqual(backup.status_code, 200)

        response = self.client.post(
            "/backup/get",
            json={
                "master_password": "wrong-master",
                "name": "db-password",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})


if __name__ == "__main__":
    unittest.main()
