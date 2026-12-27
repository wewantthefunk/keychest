from __future__ import annotations

import json
import urllib.error
import urllib.request


class BackupError(Exception):
    """Raised when the backup API call fails."""


def call_backup(
    api_url: str,
    master_password: str,
    access_key_id: str,
    access_key_secret: str,
    timeout: float = 30.0,
) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/backup"
    body = json.dumps(
        {
            "master_password": master_password,
            "access_key_id": access_key_id,
            "access_key_secret": access_key_secret,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = _read_json(response.read())
            return response.status, payload
    except urllib.error.HTTPError as exc:
        try:
            payload = _read_json(exc.read())
            return exc.code, payload
        finally:
            exc.close()
    except urllib.error.URLError as exc:
        raise BackupError(f"could not reach API at {url}: {exc.reason}") from exc


def call_backup_get(
    api_url: str,
    master_password: str,
    name: str,
    access_key_id: str | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/backup/get"
    body: dict[str, str] = {
        "master_password": master_password,
        "name": name,
    }
    if access_key_id:
        body["access_key_id"] = access_key_id

    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = _read_json(response.read())
            return response.status, payload
    except urllib.error.HTTPError as exc:
        try:
            payload = _read_json(exc.read())
            return exc.code, payload
        finally:
            exc.close()
    except urllib.error.URLError as exc:
        raise BackupError(f"could not reach API at {url}: {exc.reason}") from exc


def call_backup_nuke(
    api_url: str,
    master_password: str,
    access_key_id: str,
    timeout: float = 30.0,
) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/backup-nuke"
    body = json.dumps(
        {
            "master_password": master_password,
            "access_key_id": access_key_id,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = _read_json(response.read())
            return response.status, payload
    except urllib.error.HTTPError as exc:
        try:
            payload = _read_json(exc.read())
            return exc.code, payload
        finally:
            exc.close()
    except urllib.error.URLError as exc:
        raise BackupError(f"could not reach API at {url}: {exc.reason}") from exc


def _read_json(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise BackupError("API returned invalid JSON") from exc
    if isinstance(payload, dict):
        return payload
    raise BackupError("API returned an unexpected response")
