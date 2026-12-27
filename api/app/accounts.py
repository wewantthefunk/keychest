from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from pathlib import Path

from app.master_key import master_key_path


ACCESS_KEY_ID_BYTES = 16
ACCESS_KEY_SECRET_BYTES = 32


class AccountError(Exception):
    """Raised when an account cannot be created or stored."""


def accounts_dir() -> Path:
    override = os.environ.get("KEYCHEST_ACCOUNTS_DIR")
    if override:
        return Path(override)
    return master_key_path().parent / "accounts"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def generate_access_key_pair() -> tuple[str, str]:
    access_key_id = _b64(secrets.token_bytes(ACCESS_KEY_ID_BYTES))
    access_key_secret = _b64(secrets.token_bytes(ACCESS_KEY_SECRET_BYTES))
    return access_key_id, access_key_secret


def hash_access_key_secret(access_key_id: str, access_key_secret: str) -> str:
    material = f"{access_key_id}:{access_key_secret}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def store_account(access_key_id: str, access_key_secret: str) -> Path:
    directory = accounts_dir()
    directory.mkdir(parents=True, exist_ok=True)
    owner = directory.parent.stat()
    try:
        os.chown(directory, owner.st_uid, owner.st_gid)
    except PermissionError:
        pass

    path = directory / f"{access_key_id}.json"
    if path.exists():
        raise AccountError(f"account already exists: {access_key_id}")

    payload = {
        "access_key_id": access_key_id,
        "secret_hash": hash_access_key_secret(access_key_id, access_key_secret),
    }
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    path.chmod(0o600)
    try:
        os.chown(path, owner.st_uid, owner.st_gid)
    except PermissionError:
        pass
    return path


def create_account() -> dict[str, str]:
    for _ in range(5):
        access_key_id, access_key_secret = generate_access_key_pair()
        try:
            store_account(access_key_id, access_key_secret)
        except AccountError:
            continue
        return {
            "access_key_id": access_key_id,
            "access_key_secret": access_key_secret,
        }
    raise AccountError("could not allocate a unique access key id")
