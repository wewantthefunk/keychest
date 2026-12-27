from __future__ import annotations

import base64
import hmac
import json
import os
import re
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.accounts import accounts_dir, hash_access_key_secret
from app.master_key import KDF_ITERATIONS, KDF_NAME, _derive_fernet


SECRET_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
ACCESS_KEY_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class SecretError(Exception):
    """Raised when a secret cannot be stored."""


class SecretAuthError(Exception):
    """Raised when access key credentials are invalid."""


def validate_secret_name(name: str) -> str:
    if not SECRET_NAME_PATTERN.fullmatch(name):
        raise SecretError(
            "secret name must be 1-128 characters of letters, numbers, '.', '_' or '-'"
        )
    return name


def validate_access_key_id(access_key_id: str) -> str:
    if not ACCESS_KEY_ID_PATTERN.fullmatch(access_key_id):
        raise SecretAuthError("unauthorized")
    return access_key_id


def account_path(access_key_id: str) -> Path:
    return accounts_dir() / f"{access_key_id}.json"


def secret_dir(access_key_id: str) -> Path:
    return accounts_dir() / access_key_id


def secret_path(access_key_id: str, name: str) -> Path:
    return secret_dir(access_key_id) / f"{name}.secret"


def authenticate_account(access_key_id: str, access_key_secret: str) -> None:
    validate_access_key_id(access_key_id)
    path = account_path(access_key_id)
    if not path.is_file():
        raise SecretAuthError("unauthorized")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        stored_hash = str(payload["secret_hash"])
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise SecretError(f"account file is invalid: {path}") from exc

    expected = hash_access_key_secret(access_key_id, access_key_secret)
    if not hmac.compare_digest(stored_hash, expected):
        raise SecretAuthError("unauthorized")


def _salt_from_access_key_id(access_key_id: str) -> bytes:
    padding = "=" * (-len(access_key_id) % 4)
    try:
        salt = base64.urlsafe_b64decode(access_key_id + padding)
    except (ValueError, TypeError) as exc:
        raise SecretAuthError("unauthorized") from exc
    if not salt:
        raise SecretAuthError("unauthorized")
    return salt


def encrypt_secret(access_key_id: str, access_key_secret: str, value: str) -> str:
    salt = _salt_from_access_key_id(access_key_id)
    fernet: Fernet = _derive_fernet(access_key_secret, salt, KDF_ITERATIONS)
    return fernet.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(access_key_id: str, access_key_secret: str, token: str) -> str:
    salt = _salt_from_access_key_id(access_key_id)
    fernet: Fernet = _derive_fernet(access_key_secret, salt, KDF_ITERATIONS)
    try:
        return fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretAuthError("unauthorized") from exc


def store_secret(
    access_key_id: str,
    access_key_secret: str,
    name: str,
    value: str,
) -> tuple[Path, bool]:
    authenticate_account(access_key_id, access_key_secret)
    validate_secret_name(name)

    directory = secret_dir(access_key_id)
    directory.mkdir(parents=True, exist_ok=True)
    owner = accounts_dir().stat()
    try:
        os.chown(directory, owner.st_uid, owner.st_gid)
    except PermissionError:
        pass

    path = secret_path(access_key_id, name)
    created = not path.exists()
    payload = {
        "name": name,
        "kdf": KDF_NAME,
        "iterations": KDF_ITERATIONS,
        "token": encrypt_secret(access_key_id, access_key_secret, value),
    }
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    path.chmod(0o600)
    try:
        os.chown(path, owner.st_uid, owner.st_gid)
    except PermissionError:
        pass
    return path, created


def retrieve_secret(access_key_id: str, access_key_secret: str, name: str) -> str:
    authenticate_account(access_key_id, access_key_secret)
    validate_secret_name(name)

    path = secret_path(access_key_id, name)
    if not path.is_file():
        raise SecretError("secret not found")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        token = str(payload["token"])
        iterations = int(payload.get("iterations", KDF_ITERATIONS))
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise SecretError(f"secret file is invalid: {path}") from exc

    if iterations != KDF_ITERATIONS:
        raise SecretError(f"secret file is invalid: {path}")

    return decrypt_secret(access_key_id, access_key_secret, token)
