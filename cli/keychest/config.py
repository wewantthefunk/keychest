from __future__ import annotations

import configparser
import os
from pathlib import Path


DEFAULT_CONFIG_PATH = Path("/etc/keychest/.env")
DEFAULT_PROFILE = "default"


class ConfigError(Exception):
    """Raised when the CLI config file cannot be used."""


def config_path() -> Path:
    override = os.environ.get("KEYCHEST_CONFIG")
    if override:
        return Path(override)
    return DEFAULT_CONFIG_PATH


def active_profile_name(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    return os.environ.get("KEYCHEST_PROFILE") or DEFAULT_PROFILE


def load_profile(profile: str | None = None) -> dict[str, str]:
    path = config_path()
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")

    parser = configparser.ConfigParser()
    read_ok = parser.read(path)
    if not read_ok:
        raise ConfigError(f"could not read config file: {path}")

    name = active_profile_name(profile)
    if name not in parser:
        raise ConfigError(f"profile not found: {name}")

    section = parser[name]
    api_url = section.get("api_url", "").strip().rstrip("/")
    if not api_url:
        raise ConfigError(f"profile '{name}' is missing api_url")

    return {"name": name, "api_url": api_url}
