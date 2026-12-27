from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from keychest.http import json_headers


class VersionError(Exception):
    """Raised when a version cannot be read."""


def cli_version_file() -> Path:
    override = os.environ.get("KEYCHEST_CLI_VERSION_FILE")
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / "VERSION"


def read_cli_version() -> str:
    path = cli_version_file()
    if not path.is_file():
        raise VersionError(f"CLI version file not found: {path}")
    version = path.read_text(encoding="utf-8").strip()
    if not version:
        raise VersionError(f"CLI version file is empty: {path}")
    return version


def fetch_api_version(api_url: str, timeout: float = 5.0) -> str:
    url = f"{api_url.rstrip('/')}/version"
    request = urllib.request.Request(url, headers=json_headers())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise VersionError(f"could not reach API at {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise VersionError(f"API at {url} returned invalid JSON") from exc

    version = payload.get("version") if isinstance(payload, dict) else None
    if not version:
        raise VersionError(f"API at {url} did not return a version")
    return str(version)
