"""The competition-type filter: 14 values, and which results each one covers.

Single-select. Every result carries the tuple of values it belongs to, so a
statistic for a value is just the statistic over results carrying it.
"""

from __future__ import annotations

from typing import Iterable

FILTERS: tuple[str, ...] = (
    "all", "national", "nrt", "trial", "nationals", "final_nrt", "khelo",
    "national_games", "international", "olympics", "world_ch", "world_cup",
    "continental", "other_intl",
)

#: competitions.competition_type -> filter value.
NATIONAL_TYPES: dict[str, str] = {
    "NRT": "nrt",
    "Selection Trial": "trial",
    "National Championship": "nationals",
    "Final NRT": "final_nrt",
    "Final Women NRT": "final_nrt",
    "Khelo India Games": "khelo",
    "National Games": "national_games",
}

#: wa_competitions.level -> filter value.
INTERNATIONAL_LEVELS: dict[str, str] = {
    "Olympic Games": "olympics",
    "World Championships": "world_ch",
    "World Cup": "world_cup",
    "Continental Championships": "continental",
    "Multisport Continental Event": "continental",
    "International Event Circuits": "other_intl",
    "Other International Event": "other_intl",
    "Multisport World Event": "other_intl",
}


def national_tags(competition_type: str | None) -> tuple[str, ...]:
    specific = NATIONAL_TYPES.get((competition_type or "").strip())
    return ("all", "national") + ((specific,) if specific else ())


def international_tags(level: str | None) -> tuple[str, ...]:
    specific = INTERNATIONAL_LEVELS.get((level or "").strip())
    return ("all", "international") + ((specific,) if specific else ())


def present(tag_sets: Iterable[Iterable[str]]) -> list[str]:
    """The filter values that occur in any of *tag_sets*, in FILTERS order."""
    seen = {tag for tags in tag_sets for tag in tags}
    return [value for value in FILTERS if value in seen]
