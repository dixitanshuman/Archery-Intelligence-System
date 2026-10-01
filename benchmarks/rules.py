"""What the benchmark is made of: sources, categories, ranks and anchors.

Everything a future revision is likely to change lives here as data, not as
code buried in a loop. Adding a fourth source, a fifth rank or a different
anchor scale should mean editing this file and nothing else.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from scrapers.worldarchery.categories import (
    COMPOUND,
    ELIGIBLE_CODES,
    JUNIOR,
    RECURVE,
    SENIOR,
    SUB_JUNIOR,
    EventCategory,
)

__all__ = [
    "CompetitionSource",
    "SOURCES",
    "sources_for_level",
    "RANKS",
    "RANK_ANCHORS",
    "CATEGORY_ROW_ORDER",
    "CATEGORY_LABELS",
    "MAX_QUALIFICATION_SCORE",
    "BEST_N",
    "LATEST_N",
    "EXCLUDED_COMPETITION_IDS",
]

# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CompetitionSource:
    """One family of competitions to draw scores from.

    *tag* is matched against World Archery's ``SubLevel``, which is exactly the
    tag the results website prints on each competition card ("SUMMER OLYMPIC
    GAMES", "WORLD CUP STAGE"). Matching on that rather than on the competition
    name is what keeps, say, the World Cup *Final* out of the World Cup *Stage*
    count, and the Youth Olympics out of the Olympics count.

    *count* is how many valid competitions to take, newest first. Validity is
    decided per category, not per competition: a stage can run a standard 720
    round for recurve and a shorter round for compound, and only the recurve
    half should count.
    """

    key: str
    tag: str
    count: int
    levels: frozenset[str]


#: Senior scores come from three sources, junior and sub junior from one.
#:
#: **These counts are not a time window, and are deliberately not one.** The
#: archers' own analysis looks back two years
#: (:data:`analysis.scoring.RECENT_YEARS`); the benchmarks it measures them
#: against do not, and the asymmetry is the operator's decision, confirmed
#: 2026-09-02. A benchmark is the standard a rank is worth, and it is built
#: from the last N runnings of an event so that it means the same thing every
#: year - three Olympics is twelve years by definition. Putting a two-year
#: window on it would leave the Olympic rows empty three years in four and
#: quietly redefine the scale whenever a cycle fell outside it.
SOURCES: Final[tuple[CompetitionSource, ...]] = (
    CompetitionSource("Olympics", "Summer Olympic Games", 3, frozenset({SENIOR})),
    CompetitionSource(
        "World Championships", "World Archery Championships", 5, frozenset({SENIOR})
    ),
    CompetitionSource("World Cup", "World Cup Stage", 12, frozenset({SENIOR})),
    CompetitionSource(
        "Youth Championships",
        "World Archery Youth Championships",
        5,
        frozenset({JUNIOR, SUB_JUNIOR}),
    ),
)


def sources_for_level(event_level: str) -> tuple[CompetitionSource, ...]:
    """The sources that feed one age category."""
    return tuple(s for s in SOURCES if event_level in s.levels)


#: Competitions to skip outright, whatever the data says. Kept as an explicit,
#: empty-by-default escape hatch: the round validation in ``rounds.py`` already
#: rejects non-720 qualifications on the evidence, which is how Antalya 2025
#: (11-point faces) and Madrid 2026 compound (single 36-arrow distance) are
#: excluded. A hand-maintained list is a last resort, not the mechanism.
EXCLUDED_COMPETITION_IDS: Final[frozenset[int]] = frozenset()


# ---------------------------------------------------------------------------
# Ranks and the rating scale
# ---------------------------------------------------------------------------

#: Only these finishing positions are collected.
RANKS: Final[tuple[int, ...]] = (1, 3, 8, 32)

#: Qualification position -> the rating it anchors on the 0-100 scale.
#:
#: **These are qualification ranks, not final placings.** The score recorded is
#: the one the archer who *qualified* in that position shot, so the scale reads
#: "what does it take to rank Nth in the ranking round at a world event". A
#: final placing could not carry the bottom anchor at all: World Archery
#: publishes discrete positions only to about eighth and groups the rest, so
#: 32nd exists in every qualification standing and in almost no final ranking.
#:
#: Revised 2026-08-31 from ``{1: 100, 2: 95, 3: 90, 32: 50}``. Second place sat
#: five points below first and three above third, which spent an anchor on a
#: stretch already well described; eighth is the last position inside the
#: quarter-finals and opens up the long, thinly-anchored middle between third
#: and thirty-second.
RANK_ANCHORS: Final[dict[int, int]] = {1: 100, 3: 90, 8: 75, 32: 50}

#: Peak averages the best N scores; Form averages the latest N by date. The names
#: are this module's own: the athletes' rating takes N by category and its Form
#: from a time window, and the benchmark deliberately does not follow it.
BEST_N: Final[int] = 4
LATEST_N: Final[int] = 4


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

#: A standard outdoor qualification is 72 arrows at a maximum of 10 each.
MAX_QUALIFICATION_SCORE: Final[int] = 720


def _label(category: EventCategory) -> str:
    """The row label used by the benchmark workbook."""
    age = {SENIOR: "21 or above", JUNIOR: "U-21", SUB_JUNIOR: "U-18"}[category.event_level]
    gender = "Men" if category.gender == "Male" else "Women"
    return f"{category.event_name} {gender}({age})"


#: Category codes in the exact row order of the supplied Benchmarks.xlsx. The
#: order is not alphabetical or systematic - it is the order that file uses, and
#: the generated workbook has to match it row for row.
CATEGORY_ROW_ORDER: Final[tuple[str, ...]] = (
    "RU18M",
    "RU18W",
    "RM",
    "RW",
    "RU21M",
    "RU21W",
    "CM",
    "CW",
    "CU21M",
    "CU21W",
    "CU18M",
    "CU18W",
)

#: code -> the workbook's row label.
CATEGORY_LABELS: Final[dict[str, str]] = {
    code: _label(ELIGIBLE_CODES[code]) for code in CATEGORY_ROW_ORDER
}


def _check_rules() -> None:
    """Fail at import time if the rule tables disagree with each other."""
    missing = set(ELIGIBLE_CODES) - set(CATEGORY_ROW_ORDER)
    if missing:
        raise ValueError(f"Categories missing from the benchmark row order: {sorted(missing)}")
    if set(RANKS) != set(RANK_ANCHORS):
        raise ValueError("RANKS and RANK_ANCHORS must cover the same positions")
    levels = {level for source in SOURCES for level in source.levels}
    if levels != {SENIOR, JUNIOR, SUB_JUNIOR}:
        raise ValueError(f"Every age level needs a source; got {levels}")
    unused = {RECURVE, COMPOUND} - {ELIGIBLE_CODES[c].event_name for c in CATEGORY_ROW_ORDER}
    if unused:
        raise ValueError(f"Bow styles with no row: {unused}")


_check_rules()
