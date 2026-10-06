"""Local development without anyone typing a password.

Creates (or resets) the local ``webapp_site`` role with a random password,
grants it the site's privileges, and writes ``webapp/.env`` for ``netlify dev``.
Re-running keeps the existing secrets and password. ``webapp/.env`` is ignored
by git through the root ``.gitignore`` rule ``.env``.
"""

from __future__ import annotations

from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import quote, unquote, urlsplit

from webapp_publisher.migrate import SITE_ROLE, ensure_role, grant, local_url

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEV_ENV = PROJECT_ROOT / "webapp" / ".env"


def _read(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()
             if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def write_devenv(target: Path = DEV_ENV) -> Path:
    existing = _read(target)
    old = urlsplit(existing.get("DATABASE_URL", ""))
    password = unquote(old.password) if old.username == SITE_ROLE and old.password else token_urlsafe(24)
    owner = local_url()
    base = urlsplit(owner)
    if not base.hostname:
        raise SystemExit("DATABASE_URL in .env must be a postgresql:// URL for devenv to read it.")
    ensure_role(owner, password)
    grant(owner)
    url = (f"postgresql://{SITE_ROLE}:{quote(password, safe='')}@{base.hostname}:{base.port or 5432}"
           f"{base.path}")
    values = {
        "DATABASE_URL": url,
        "SESSION_SECRET": existing.get("SESSION_SECRET") or token_urlsafe(32),
        "CODE_SECRET": existing.get("CODE_SECRET") or token_urlsafe(32),
        "MAIL_MODE": "console",
    }
    # This function rewrites webapp/.env whole, so anything it does not carry over
    # is destroyed. SITE_PASSWORD_HASH was lost that way once, silently.
    for key in ("AUTH_MODE",              # sign-in switched off for local testing stays off
                "SITE_PASSWORD_HASH"):    # the shared password's hash is not devenv's to drop
        if existing.get(key):
            values[key] = existing[key]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Written by `python -m webapp_publisher devenv`. Local development only.\n"
                      + "".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    return target
