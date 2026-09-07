"""The value types the analysis works in.

A competition is identified by name, date **and age level**. The level belongs
in the identity because one national tournament routinely runs a Senior and a
Junior event on the same days, an athlete can enter both, and the two produce
different scores. Keying on name and date alone would silently collapse them
into one and lose a genuine result - which is why the sample output carries two
columns for the same tournament, tagged ``(S)`` and ``(J)``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

__all__ = [
    "CompetitionKey",
    "Competition",
    "AthleteScore",
    "parse_competition_date",
    "normalise_name",
    "LEVEL_TAGS",
]

#: Age level -> the short tag used in competition column headers, matching the
#: ``(S)`` / ``(J)`` convention of the supplied sample.
LEVEL_TAGS: dict[str, str] = {"Senior": "S", "Junior": "J", "Sub Junior": "SJ"}

_WHITESPACE = re.compile(r"\s+")


def normalise_name(value: Any) -> str:
    """Collapse whitespace and case for matching, keeping the original elsewhere."""
    return _WHITESPACE.sub(" ", str(value or "").strip()).casefold()


def parse_competition_date(value: Any) -> date | None:
    """Read a competition date.

    The datasets store ``DD-MM-YYYY`` strings, but a workbook round-trip can
    turn a date-looking cell into a real datetime, so both are accepted.
    Ambiguity is not: an unparseable value returns ``None`` and the caller
    reports it rather than guessing a format.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = str(value).strip()
    for pattern in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


@dataclass(frozen=True, slots=True)
class CompetitionKey:
    """What makes two competition entries the same competition."""

    name: str  # normalised, for matching only
    day: date
    level: str

    def __lt__(self, other: "CompetitionKey") -> bool:
        # Newest first is the output order, so sorting descending on this gives
        # the column order directly.
        return (self.day, self.name, self.level) < (other.day, other.name, other.level)


@dataclass(frozen=True, slots=True)
class Competition:
    """One competition at one age level, as a column in the output."""

    key: CompetitionKey
    display_name: str  # the name as published, not the normalised form
    source: str  # "National" or "International"

    @property
    def day(self) -> date:
        return self.key.day

    @property
    def level(self) -> str:
        return self.key.level

    @property
    def header(self) -> str:
        """Column header: name, age level and date, as the sample formats it.

        The level tag is always present, not only when a competition ran more
        than one level. Step 9 asks for headers that cannot be ambiguous, and a
        tag that appears only sometimes is exactly the kind of detail that makes
        two columns look like duplicates.
        """
        tag = LEVEL_TAGS.get(self.level, self.level)
        return f"{self.display_name}({tag})_{self.day:%d %b %Y}"


@dataclass(frozen=True, slots=True)
class AthleteScore:
    """One athlete's qualification score at one competition.

    *rounds* is how many qualification rounds were averaged to get *score*.
    Multi-round selection trials publish two or three rounds per athlete and the
    agreed rule is to average them, so keeping the count makes that auditable.

    *printed_rank* is the placing the result sheet itself printed, carried
    through so a report can show the archer's real qualification rank instead of
    re-deriving one from the totals. It is ``None`` where the page printed none,
    and also where *rounds* is more than one: the score is then a mean of two or
    three standings and no single printed rank belongs to it.
    """

    aai_id: str
    name: str
    gender: str
    distance: str
    event: str
    level: str
    competition: CompetitionKey
    score: float
    rounds: int
    printed_rank: int | None = None
