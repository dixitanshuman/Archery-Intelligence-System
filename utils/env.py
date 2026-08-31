"""Reading settings out of ``.env``, and never printing a secret.

``config.py`` remains the home of every *pipeline* setting - paths, thresholds,
policy. This module is for the handful of values that are credentials or account
identifiers: they belong in ``.env`` rather than in a file that is committed, and
they are read by more than one package, so the helpers live in ``utils`` where
anything may import them.

:func:`redact` exists so a connection string or a folder id can be logged, or
pasted into a chat, without leaking the secret part of it.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE)


class ConfigError(RuntimeError):
    """A required setting is missing, or is still the template's placeholder."""


def optional(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def require(name: str, *, placeholders: tuple[str, ...] = ()) -> str:
    """Fetch a setting, failing loudly if it is missing or still a placeholder."""
    value = optional(name)
    if not value:
        raise ConfigError(
            f"{name} is not set.\n"
            f"  Add it to {ENV_FILE}\n"
            f"  Copy .env.example to .env if you have not already."
        )
    if value in placeholders:
        raise ConfigError(
            f"{name} still holds the placeholder from .env.example.\n"
            f"  Replace it with the real value in {ENV_FILE}"
        )
    return value


def redact(url: str) -> str:
    """A connection URL with the password removed, safe to log or share."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<unparseable URL>"
    if not parts.hostname:
        return "<no host in URL>"
    userinfo = f"{parts.username}:***@" if parts.username else ""
    port = f":{parts.port}" if parts.port else ""
    netloc = f"{userinfo}{parts.hostname}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


def resolve_path(name: str, default: str) -> Path:
    """A path setting, taken relative to the project root unless absolute."""
    raw = optional(name, default)
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path
