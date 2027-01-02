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
    from app.backup import backup_secret_path, backups_dir
    from app.main import app
    from app.master_key import create_master_key
    from app.secrets import account_path, secret_path
except ImportError:
    TestClient = None
    create_account = None
    backup_secret_path = None
    backups_dir = None
    app = None
    create_master_key = None
    account_path = None
    secret_path = None


@unittest.skipIf(TestClient is None, "API test dependencies are not installed")
class BackupNukeEndpointTests(unittest.TestCase):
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

    def test_backup_nuke_deletes_backups_and_keeps_live_secrets(self) -> None:
        target = create_account()
        other = create_account()
        self._store(target, "db-password", "target-secret")
        self._store(other, "db-password", "other-secret")
        self._backup(target)
        self._backup(other)

        response = self.client.post(
            "/backup-nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": target["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "backup_nuked",
                "access_key_id": target["access_key_id"],
                "backups": 1,
            },
        )

        self.assertFalse(
            backup_secret_path(target["access_key_id"], "db-password").exists()
        )
        self.assertFalse((backups_dir() / target["access_key_id"]).exists())
        self.assertTrue(account_path(target["access_key_id"]).is_file())
        self.assertTrue(secret_path(target["access_key_id"], "db-password").is_file())
        self.assertTrue(
            backup_secret_path(other["access_key_id"], "db-password").is_file()
        )
        self.assertTrue(secret_path(other["access_key_id"], "db-password").is_file())

    def test_backup_nuke_works_after_account_nuke(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        self._backup(credentials)

        nuke = self.client.post(
            "/nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
            },
        )
        self.assertEqual(nuke.status_code, 200)
        self.assertTrue(
            backup_secret_path(credentials["access_key_id"], "db-password").is_file()
        )

        response = self.client.post(
            "/backup-nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": credentials["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            backup_secret_path(credentials["access_key_id"], "db-password").exists()
        )

    def test_backup_nuke_rejects_wrong_master_password(self) -> None:
        credentials = create_account()
        self._store(credentials, "db-password", "super-secret-value")
        self._backup(credentials)

        response = self.client.post(
            "/backup-nuke",
            json={
                "master_password": "wrong-master",
                "access_key_id": credentials["access_key_id"],
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "unauthorized"})
        self.assertTrue(
            backup_secret_path(credentials["access_key_id"], "db-password").is_file()
        )

    def test_backup_nuke_missing_backup(self) -> None:
        response = self.client.post(
            "/backup-nuke",
            json={
                "master_password": self.master_password,
                "access_key_id": "missing-account",
            },
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "backup not found"})


if __name__ == "__main__":
    unittest.main()
