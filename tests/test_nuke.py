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

    from app.secrets import account_path, secret_dir, secret_path
    from app.accounts import create_account
    from app.backup import backup_secret_path
    from app.main import app
    from app.master_key import create_master_key
except ImportError:
    TestClient = None
    account_path = None
    create_account = None
    secret_dir = None
    backup_secret_path = None
    app = None
    create_master_key = None
    secret_path = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class NukeEndpointTests(unittest.TestCase):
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

    def _backup(self, credentials: dict[str, str]) -> None:
        response = self.client.post(
            "/backup",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
                "access_key_secret": credentials["access_key_secret"],
            },
        )
        self.assertEqual(response.status_code, 200)

    def test_nuke_deletes_account_and_secrets_but_keeps_backups(self) -> None:
        target = create_account()
        other = create_account()
        self._store(target, "db-password", "target-secret")
        self._store(other, "db-password", "other-secret")
        self._backup(target)
        self._backup(other)

        response = self.client.post(
            "/nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": target["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "nuked",
                "access_key_id": target["access_key_id"],
                "secrets": 1,
            },
        )

        self.assertFalse(account_path(target["access_key_id"]).exists())
        self.assertFalse(secret_dir(target["access_key_id"]).exists())
        self.assertFalse(secret_path(target["access_key_id"], "db-password").exists())
        self.assertTrue(
            backup_secret_path(target["access_key_id"], "db-password").is_file()
        )

        recovered = self.client.post(
            "/backup/get",
            json={
                "master_password": self.master_password,
                "name": "db-password",
                "access_key_id": target["access_key_id"],
            },
        )
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(recovered.json()["secret"], "target-secret")

        self.assertTrue(account_path(other["access_key_id"]).is_file())
        self.assertTrue(secret_path(other["access_key_id"], "db-password").is_file())
        self.assertTrue(
            backup_secret_path(other["access_key_id"], "db-password").is_file()
        )

    def test_nuke_rejects_wrong_master_password(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        self._backup(credentials)

        response = self.client.post(
            "/nuke",
            json={
                "master_password": "wrong-master",
                "access_key_id": credentials["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})
        self.assertTrue(account_path(credentials["access_key_id"]).is_file())
        self.assertTrue(
            secret_path(credentials["access_key_id"], "db-password").is_file()
        )
        self.assertTrue(
            backup_secret_path(credentials["access_key_id"], "db-password").is_file()
        )

    def test_nuke_does_not_require_access_key_secret(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")

        response = self.client.post(
            "/nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(account_path(credentials["access_key_id"]).exists())

    def test_nuke_missing_account(self) -> None:
        response = self.client.post(
            "/nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": "missing-account",
            },
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "account not found"})

    def test_nuke_requires_setup(self) -> None:
        self.master_key.unlink()
        response = self.client.post(
            "/nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": "any-account",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "master key is not set up"})


if __name__ == "__main__":
    unittest.main()
