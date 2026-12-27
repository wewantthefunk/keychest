from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


AUTHORIZED_VALUE = b"authorized"
DEFAULT_MASTER_KEY_FILE = Path("/data/master.key")
KDF_NAME = "pbkdf2_sha256"
KDF_ITERATIONS = 600_000
SALT_BYTES = 16


class MasterKeyError(Exception):
    """Raised when master.key cannot be created or read."""


def master_key_path() -> Path:
    override = os.environ.get("KEYCHEST_MASTER_KEY_FILE")
    if override:
        return Path(override)
    return DEFAULT_MASTER_KEY_FILE


def _derive_fernet(password: str, salt: bytes, iterations: int) -> Fernet:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    key = base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))
    return Fernet(key)


def create_master_key(path: Path, password: str) -> None:
    if path.exists():
        raise MasterKeyError(f"master key file already exists: {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    salt = os.urandom(SALT_BYTES)
    token = _derive_fernet(password, salt, KDF_ITERATIONS).encrypt(AUTHORIZED_VALUE)
    payload = {
        "kdf": KDF_NAME,
        "iterations": KDF_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "token": token.decode("ascii"),
    }
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    path.chmod(0o600)
    parent_stat = path.parent.stat()
    try:
        os.chown(path, parent_stat.st_uid, parent_stat.st_gid)
    except PermissionError:
        pass


def verify_master_key(path: Path, password: str) -> bool:
    if not path.is_file():
        raise MasterKeyError(f"master key file not found: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        salt = base64.b64decode(payload["salt"])
        iterations = int(payload["iterations"])
        token = str(payload["token"]).encode("ascii")
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise MasterKeyError(f"master key file is invalid: {path}") from exc

    try:
        plaintext = _derive_fernet(password, salt, iterations).decrypt(token)
    except InvalidToken:
        return False

    return plaintext == AUTHORIZED_VALUE
