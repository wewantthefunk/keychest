from __future__ import annotations

import base64
import json
import os
import shutil
from pathlib import Path

from cryptography.fernet import InvalidToken

from app.master_key import (
    KDF_ITERATIONS,
    KDF_NAME,
    _derive_fernet,
    master_key_path,
)
from app.secrets import (
    ACCESS_KEY_ID_PATTERN,
    SecretError,
    authenticate_account,
    decrypt_secret,
    secret_dir,
    validate_access_key_id,
    validate_secret_name,
)


class BackupError(Exception):
    """Raised when secrets cannot be backed up."""


class BackupAuthError(Exception):
    """Raised when a backup cannot be decrypted."""


def backups_dir() -> Path:
    override = os.environ.get("KEYCHEST_BACKUPS_DIR")
    if override:
        return Path(override)
    return master_key_path().parent / "backups" / "master"


def backup_secret_path(access_key_id: str, name: str) -> Path:
    return backups_dir() / access_key_id / f"{name}.secret"


def _master_salt() -> bytes:
    path = master_key_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return base64.b64decode(payload["salt"])
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise BackupError(f"master key file is invalid: {path}") from exc


def encrypt_with_master_password(master_password: str, value: str) -> str:
    fernet = _derive_fernet(master_password, _master_salt(), KDF_ITERATIONS)
    return fernet.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_with_master_password(master_password: str, token: str) -> str:
    fernet = _derive_fernet(master_password, _master_salt(), KDF_ITERATIONS)
    try:
        return fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise BackupAuthError("unauthorized") from exc


def _write_backup_file(path: Path, payload: dict[str, str | int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    owner = master_key_path().parent.stat()
    try:
        os.chown(path.parent.parent, owner.st_uid, owner.st_gid)
        os.chown(path.parent, owner.st_uid, owner.st_gid)
    except PermissionError:
        pass

    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    path.chmod(0o600)
    try:
        os.chown(path, owner.st_uid, owner.st_gid)
    except PermissionError:
        pass


def backup_account_secrets(
    master_password: str,
    access_key_id: str,
    access_key_secret: str,
) -> list[str]:
    authenticate_account(access_key_id, access_key_secret)
    validate_access_key_id(access_key_id)

    directory = secret_dir(access_key_id)
    names: list[str] = []
    if directory.is_dir():
        for path in sorted(directory.glob("*.secret")):
            name = path.name[: -len(".secret")]
            validate_secret_name(name)
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
                token = str(stored["token"])
            except (
                OSError,
                KeyError,
                TypeError,
                ValueError,
                json.JSONDecodeError,
            ) as exc:
                raise SecretError(f"secret file is invalid: {path}") from exc

            plaintext = decrypt_secret(access_key_id, access_key_secret, token)
            backup_payload = {
                "account": "master",
                "access_key_id": access_key_id,
                "name": name,
                "kdf": KDF_NAME,
                "iterations": KDF_ITERATIONS,
                "token": encrypt_with_master_password(master_password, plaintext),
            }
            _write_backup_file(backup_secret_path(access_key_id, name), backup_payload)
            names.append(name)

    return names


def find_backup_paths(name: str, access_key_id: str | None = None) -> list[Path]:
    validate_secret_name(name)
    root = backups_dir()
    if access_key_id:
        validate_access_key_id(access_key_id)
        path = backup_secret_path(access_key_id, name)
        return [path] if path.is_file() else []

    if not root.is_dir():
        return []

    matches: list[Path] = []
    for directory in sorted(root.iterdir()):
        if not directory.is_dir():
            continue
        path = directory / f"{name}.secret"
        if path.is_file():
            matches.append(path)
    return matches


def retrieve_backup_secret(
    master_password: str,
    name: str,
    access_key_id: str | None = None,
) -> dict[str, str]:
    matches = find_backup_paths(name, access_key_id)
    if not matches:
        raise BackupError("backup secret not found")
    if len(matches) > 1:
        raise BackupError(
            "multiple backup secrets share this name; provide access_key_id"
        )

    path = matches[0]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        token = str(payload["token"])
        stored_name = str(payload.get("name", name))
        stored_access_key_id = str(payload.get("access_key_id", path.parent.name))
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise BackupError(f"backup file is invalid: {path}") from exc

    return {
        "name": stored_name,
        "access_key_id": stored_access_key_id,
        "secret": decrypt_with_master_password(master_password, token),
    }


def nuke_backup_secrets(access_key_id: str) -> dict[str, str | int]:
    if not ACCESS_KEY_ID_PATTERN.fullmatch(access_key_id):
        raise BackupError("invalid access key id")

    directory = backups_dir() / access_key_id
    try:
        directory.resolve().relative_to(backups_dir().resolve())
    except ValueError as exc:
        raise BackupError("invalid access key id") from exc

    if not directory.is_dir():
        raise BackupError("backup not found")

    backup_count = len(list(directory.glob("*.secret")))
    shutil.rmtree(directory)
    return {
        "status": "backup_nuked",
        "access_key_id": access_key_id,
        "backups": backup_count,
    }
