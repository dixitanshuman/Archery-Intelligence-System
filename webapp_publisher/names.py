"""How a name is shown on the site. The archive's own spelling never changes."""

from __future__ import annotations


def _word(word: str) -> str:
    return "-".join(part[:1].upper() + part[1:].lower() for part in word.split("-"))


def tidy_name(raw: str | None) -> str:
    """Title case with single spaces: 'BOMMADEVARA  DHIRAJ' -> 'Bommadevara Dhiraj'."""
    return " ".join(_word(word) for word in (raw or "").split())
