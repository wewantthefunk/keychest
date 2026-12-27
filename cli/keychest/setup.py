from __future__ import annotations

import json
import urllib.error
import urllib.request


class SetupError(Exception):
    """Raised when the setup API call fails."""


def call_setup(api_url: str, password: str, timeout: float = 5.0) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/setup"
    body = json.dumps({"master_password": password}).encode("utf-8")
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
        raise SetupError(f"could not reach API at {url}: {exc.reason}") from exc


def _read_json(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise SetupError("API returned invalid JSON") from exc
    if isinstance(payload, dict):
        return payload
    raise SetupError("API returned an unexpected response")
