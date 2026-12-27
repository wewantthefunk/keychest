from __future__ import annotations

import json
import urllib.error
import urllib.request


class SecretError(Exception):
    """Raised when the secret API call fails."""


def call_secret(
    api_url: str,
    access_key_id: str,
    access_key_secret: str,
    name: str,
    secret: str,
    timeout: float = 5.0,
) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/secret"
    body = json.dumps(
        {
            "access_key_id": access_key_id,
            "access_key_secret": access_key_secret,
            "name": name,
            "secret": secret,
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
        raise SecretError(f"could not reach API at {url}: {exc.reason}") from exc


def call_secret_get(
    api_url: str,
    access_key_id: str,
    access_key_secret: str,
    name: str,
    timeout: float = 5.0,
) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/secret/get"
    body = json.dumps(
        {
            "access_key_id": access_key_id,
            "access_key_secret": access_key_secret,
            "name": name,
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
        raise SecretError(f"could not reach API at {url}: {exc.reason}") from exc


def _read_json(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise SecretError("API returned invalid JSON") from exc
    if isinstance(payload, dict):
        return payload
    raise SecretError("API returned an unexpected response")
