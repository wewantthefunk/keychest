from __future__ import annotations

import shutil
from pathlib import Path

from app.accounts import accounts_dir
from app.secrets import ACCESS_KEY_ID_PATTERN, account_path, secret_dir


class NukeError(Exception):
    """Raised when an account cannot be nuked."""


def validate_nuke_access_key_id(access_key_id: str) -> str:
    if not ACCESS_KEY_ID_PATTERN.fullmatch(access_key_id):
        raise NukeError("invalid access key id")
    return access_key_id


def _assert_under(path: Path, root: Path) -> None:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise NukeError("invalid access key id") from exc


def nuke_account(access_key_id: str) -> dict[str, str | int]:
    validate_nuke_access_key_id(access_key_id)

    account_file = account_path(access_key_id)
    secrets = secret_dir(access_key_id)

    _assert_under(account_file, accounts_dir())
    _assert_under(secrets, accounts_dir())

    secret_count = len(list(secrets.glob("*.secret"))) if secrets.is_dir() else 0
    existed = account_file.is_file() or secrets.is_dir()
    if not existed:
        raise NukeError("account not found")

    if secrets.is_dir():
        shutil.rmtree(secrets)
    if account_file.is_file():
        account_file.unlink()

    return {
        "status": "nuked",
        "access_key_id": access_key_id,
        "secrets": secret_count,
    }
