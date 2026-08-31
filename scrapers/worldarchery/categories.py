"""World Archery category codes, mapped to the domestic output schema.

The codes are a closed, typed vocabulary, so this is an exact allowlist rather
than string matching. That matters: the same feed carries Barebow (``BM``),
Longbow (``LM``), Traditional (``TM``), Masters (``R50M``) and para classes
(``RMO``, ``CWO``, ``MW1``, ``WW1``) alongside the twelve wanted categories, and
a "contains Recurve" test would sweep several of them in.

Distances follow the domestic rules exactly, so both datasets can be merged:
Compound 50m, Recurve Sub Junior 60m, Recurve otherwise 70m.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["EventCategory", "categorise", "ELIGIBLE_CODES"]

MALE, FEMALE = "Male", "Female"
RECURVE, COMPOUND = "Recurve", "Compound"
SENIOR, JUNIOR, SUB_JUNIOR = "Senior", "Junior", "Sub Junior"


@dataclass(frozen=True, slots=True)
class EventCategory:
    """What one category code means, in the domestic schema's terms."""

    code: str
    event_name: str
    event_level: str
    gender: str

    @property
    def event_distance(self) -> str:
        """Shooting distance implied by bow style and age category."""
        if self.event_name == COMPOUND:
            return "50m"
        return "60m" if self.event_level == SUB_JUNIOR else "70m"


def _build() -> dict[str, EventCategory]:
    """The twelve individual categories in scope."""
    table: dict[str, EventCategory] = {}
    for prefix, event in (("R", RECURVE), ("C", COMPOUND)):
        for infix, level in (("", SENIOR), ("U21", JUNIOR), ("U18", SUB_JUNIOR)):
            for suffix, gender in (("M", MALE), ("W", FEMALE)):
                code = f"{prefix}{infix}{suffix}"
                table[code] = EventCategory(code, event, level, gender)
    return table


#: code -> meaning. Anything absent is out of scope by definition.
ELIGIBLE_CODES: dict[str, EventCategory] = _build()


def categorise(code: str) -> EventCategory | None:
    """Return what *code* means, or ``None`` when it is out of scope.

    Out of scope covers para classes, Barebow, Longbow, Traditional, Masters and
    every other discipline - deliberately by omission, so a category the rules
    do not name can never be guessed at.
    """
    return ELIGIBLE_CODES.get(code.strip().upper())
