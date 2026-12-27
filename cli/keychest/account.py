from __future__ import annotations

import json
import urllib.error
import urllib.request

from keychest.http import json_headers


class AccountError(Exception):
    """Raised when the account API call fails."""


def call_account(api_url: str, password: str, timeout: float = 5.0) -> tuple[int, dict]:
    url = f"{api_url.rstrip('/')}/account"
    body = json.dumps({"master_password": password}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers=json_headers(content_type=True),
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
        raise AccountError(f"could not reach API at {url}: {exc.reason}") from exc


def _read_json(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise AccountError("API returned invalid JSON") from exc
    if isinstance(payload, dict):
        return payload
    raise AccountError("API returned an unexpected response")
