"""Category keys: bow x gender x distance, the only unit scores are compared in."""

from __future__ import annotations

_BOWS = {"recurve": "R", "compound": "C"}

#: The benchmark category whose world lines a key falls back to when the
#: archer has no rating (the rating's own benchmark label wins otherwise).
DEFAULT_BENCHMARK: dict[str, str] = {
    "RM70": "RM", "RW70": "RW", "RM60": "RU18M", "RW60": "RU18W", "CM50": "CM", "CW50": "CW",
}


def _gender_code(gender: str | None) -> str | None:
    text = (gender or "").strip().casefold()
    if text.startswith("m"):
        return "M"
    if text.startswith("f") or text.startswith("w"):
        return "W"
    return None


def category_key(bow_style: str | None, gender: str | None, distance_m) -> str | None:
    """``("Recurve", "Male", 70)`` -> ``"RM70"``; None when any part is unknown."""
    bow = _BOWS.get((bow_style or "").strip().casefold())
    sex = _gender_code(gender)
    try:
        distance = int(distance_m)
    except (TypeError, ValueError):
        return None
    if bow is None or sex is None or distance <= 0:
        return None
    return f"{bow}{sex}{distance}"


def bow_of(key: str | None) -> str | None:
    """``"RM70"`` -> ``"recurve"``, ``"CW50"`` -> ``"compound"``; None for anything else."""
    return {"R": "recurve", "C": "compound"}.get(key[:1]) if key else None


def category_label(key: str) -> str:
    bow = "Recurve" if key[0] == "R" else "Compound"
    sex = "Men" if key[1] == "M" else "Women"
    return f"{bow} {sex} · {key[2:]} m"
