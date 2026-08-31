"""Database settings, read from ``.env`` at import time.

Nothing here ever prints a password. :func:`redact` exists so a connection can
be logged, or pasted into a chat, without leaking one.

``config.py`` remains the home of every pipeline setting. The connection URL is
kept apart from it deliberately: it is a credential, it belongs in ``.env``
rather than in a file that is committed, and ``config.py`` is imported by code
that has no business holding one.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE)

#: Copied straight out of .env.example - never a real credential.
_PLACEHOLDERS = (
    "postgresql://user:password@localhost:5432/archery_analysis",
    "postgresql://postgres:CHANGEME@localhost:5432/archery_analysis",
)


class ConfigError(RuntimeError):
    """A required setting is missing, or is still the placeholder."""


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


def normalise_pg_url(url: str) -> str:
    """Make a pasted connection string usable by psycopg.

    SQLAlchemy-style ``postgresql+psycopg://`` and the ``psql`` copy button's
    ``postgres://`` are both common and psycopg accepts neither reliably, so
    both are folded to plain ``postgresql://``.
    """
    url = url.strip().strip('"').strip("'")
    url = re.sub(r"^postgresql\+\w+://", "postgresql://", url)
    url = re.sub(r"^postgres://", "postgresql://", url)
    return url


def require(name: str) -> str:
    """Fetch a setting, failing loudly if missing or still a placeholder."""
    value = (os.getenv(name) or "").strip()
    if not value:
        raise ConfigError(
            f"{name} is not set.\n"
            f"  Add it to {ENV_FILE}\n"
            f"  Copy .env.example to .env if you have not already."
        )
    if value in _PLACEHOLDERS:
        raise ConfigError(
            f"{name} still holds the placeholder from .env.example.\n"
            f"  Replace it with the real value in {ENV_FILE}"
        )
    return value


@dataclass(frozen=True)
class DatabaseSettings:
    """Everything this package reads from the environment."""

    database_url: str
    #: The maintenance database used only to create the target database.
    admin_url: str

    @classmethod
    def load(cls) -> "DatabaseSettings":
        url = normalise_pg_url(require("DATABASE_URL"))
        return cls(database_url=url, admin_url=cls._admin_url(url))

    @staticmethod
    def _admin_url(url: str) -> str:
        """The same server, pointed at ``postgres``.

        A database cannot be created from inside itself, so creation connects
        here first. Derived from the real URL rather than configured separately,
        because two URLs that must agree about host and password is two things
        to get wrong.
        """
        parts = urlsplit(url)
        return urlunsplit((parts.scheme, parts.netloc, "/postgres", "", ""))

    @property
    def database_name(self) -> str:
        return urlsplit(self.database_url).path.lstrip("/") or "archery_analysis"
