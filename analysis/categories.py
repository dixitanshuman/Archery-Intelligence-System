"""Age categories, the distance split, and picking a benchmark row.

Three related decisions live here.

**Which workbook an athlete's scores belong in** is decided by the distance they
were shot over, which the datasets already record. That keeps every score in one
workbook comparable: an archer who shoots both a 60m sub junior event and a 70m
junior event appears in both workbooks, each time with only the scores shot at
that distance. Averaging the two together would produce a number that describes
no real round.

**The athlete's category** is their age category by World Archery's calendar-year
rule: fixed for the whole year and changing on 1 January, not on a birthday. An
archer who entered both the Senior and Junior sections of the same tournament is
still shown by their own category.

**Which benchmark row to compare against** is *not* simply that age category,
because a benchmark is only meaningful against scores shot over the same
distance. The Phase 1 recurve ``U-18`` benchmark is built from Youth
Championship U18 results, which are shot at 60m. Comparing a 70m score against
it would be comparing different rounds. So the benchmark category is the age
category constrained to what the workbook's distance supports:

===========  ==========================================================
 Workbook     Benchmark category
===========  ==========================================================
 60m          always ``U-18`` - the only recurve category shot at 60m
 70m          ``U-21`` under 21, otherwise ``21 or above``; a U-18 archer
              shooting 70m is measured against the U-21 70m benchmark
 50m          the age category unchanged - all compound is shot at 50m
===========  ==========================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Final

__all__ = [
    "DistanceGroup",
    "DISTANCE_GROUPS",
    "age_category",
    "band_year",
    "BANDS_ROLLED_FROM",
    "BANDS_ROLLED_TO",
    "benchmark_category",
    "benchmark_label",
    "display_gender",
    "U18",
    "U21",
    "SENIOR_CATEGORY",
]

U18: Final = "U-18"
U21: Final = "U-21"
SENIOR_CATEGORY: Final = "21 or above"

#: An early roll of the age bands: from :data:`BANDS_ROLLED_FROM` until the
#: season itself begins, bands are read from :data:`BANDS_ROLLED_TO`.
#:
#: Bands normally follow the run date's own calendar year, so they turn over by
#: themselves at midnight on 1 January. This roll brought the 2027 bands forward
#: to 10 December 2026, three weeks early, because the 2026 calendar held no
#: further competition: an archer who becomes a senior on 1 January had no 2026
#: round left to shoot, so going on measuring them against a U-21 anchor
#: described a season that was already over rather than the one they are about to
#: shoot. 1,569 archers moved up, 440 of them with results on file.
#:
#: Only the *band* moves. Age, the Form window and every other date-driven figure
#: stay on the real run date, so nothing is reported from the future.
#:
#: The window is closed at both ends on purpose. It lapses by itself once the
#: season arrives - from 1 January 2027 the run date says the same thing - and it
#: leaves a historical replay alone: ``--as-of 2025-06-01`` still gets the 2025
#: bands, because that date is outside the window. Rolling the next season means
#: moving both dates forward a year; deleting them is always safe.
BANDS_ROLLED_FROM: Final = date(2026, 12, 10)
BANDS_ROLLED_TO: Final = date(2027, 1, 1)

if BANDS_ROLLED_TO.year != BANDS_ROLLED_FROM.year + 1:
    raise ValueError(
        f"an early roll reaches exactly one season ahead, but BANDS_ROLLED_FROM "
        f"{BANDS_ROLLED_FROM} and BANDS_ROLLED_TO {BANDS_ROLLED_TO} are "
        f"{BANDS_ROLLED_TO.year - BANDS_ROLLED_FROM.year} years apart"
    )

#: Age category implied by each competition level, used only when an athlete has
#: no date of birth on file. These are **ceilings, not equalities**: an archer
#: may enter any event at or above their own level, so a Sub Junior entry proves
#: the archer is U-18 while a Senior entry proves nothing at all. Reading a
#: Senior entry as "21 or above" is how a sixteen-year-old ends up measured
#: against senior world anchors.
LEVEL_TO_CATEGORY: Final[dict[str, str]] = {
    "Sub Junior": U18,
    "Junior": U21,
}


@dataclass(frozen=True, slots=True)
class DistanceGroup:
    """One output workbook: a distance, the bow style shot at it, and its name."""

    distance: str
    event: str
    filename: str
    #: Categories the benchmark table can support at this distance.
    supported_categories: tuple[str, ...]

    @property
    def title(self) -> str:
        return f"{self.distance} Performance Analysis"


#: The three workbooks. Recurve senior and junior shoot 70m, recurve sub junior
#: 60m, and every compound category 50m - which is exactly the split the brief
#: asks for, expressed as the distances the data already records.
DISTANCE_GROUPS: Final[tuple[DistanceGroup, ...]] = (
    DistanceGroup("70m", "Recurve", "70m Performance Analysis.xlsx", (U21, SENIOR_CATEGORY)),
    DistanceGroup("60m", "Recurve", "60m Performance Analysis.xlsx", (U18,)),
    DistanceGroup("50m", "Compound", "50m Performance Analysis.xlsx", (U18, U21, SENIOR_CATEGORY)),
)


def band_year(today: date) -> int:
    """The calendar year whose age bands apply to a run made on *today*.

    The run date's own year, except inside the early-roll window described at
    :data:`BANDS_ROLLED_FROM`, where it is the season being rolled to. Outside
    that window - and that includes every date before it, so every historical
    replay - the run date alone decides.
    """
    if BANDS_ROLLED_FROM <= today < BANDS_ROLLED_TO:
        return BANDS_ROLLED_TO.year
    return today.year


def age_category(
    dob: date | None, today: date, fallback_level: str | None = None
) -> str | None:
    """The athlete's own age category, by World Archery's calendar-year rule.

    An archer may shoot U-18 "up to and in the year of their 17th birthday" and
    U-21 "up to and in the year of their 20th" (Book 2, article 4.2), so the
    category is fixed for a whole calendar year and changes on 1 January rather
    than on a birthday. An archer born in November 2005 is therefore a senior
    from 1 January 2026, four months before turning 21.

    The year the bands are read from is :func:`band_year`, not ``today.year``,
    so a season's bands can be brought forward once its competition is over.

    The *age* reported elsewhere is unaffected: it stays the true completed age,
    so a card reading "age 20, Senior" is correct rather than inconsistent.

    Where no date of birth is on file the level the athlete entered stands in,
    but only as a ceiling - see :data:`LEVEL_TO_CATEGORY`.
    """
    if dob is None:
        return LEVEL_TO_CATEGORY.get(fallback_level or "")
    reached = band_year(today) - dob.year
    if reached <= 17:
        return U18
    if reached <= 20:
        return U21
    return SENIOR_CATEGORY


def benchmark_category(category: str | None, group: DistanceGroup) -> str | None:
    """The age category constrained to what *group*'s distance supports.

    Returns ``None`` when the athlete has no category at all, which the caller
    reports rather than guessing at.
    """
    if category is None:
        return None
    if category in group.supported_categories:
        return category

    # Younger than the workbook's youngest supported category: the athlete is
    # shooting an older category's distance, so they are measured against the
    # youngest benchmark that distance has.
    order = (U18, U21, SENIOR_CATEGORY)
    if order.index(category) < order.index(group.supported_categories[0]):
        return group.supported_categories[0]
    return group.supported_categories[-1]


def display_gender(gender: str) -> str:
    """``Male``/``Female`` as the benchmark table and sample write them."""
    text = (gender or "").strip().casefold()
    if text.startswith("m"):
        return "Men"
    if text.startswith("f") or text.startswith("w"):
        return "Women"
    return ""


def benchmark_label(event: str, gender: str, category: str) -> str:
    """The benchmark table's row label, e.g. ``Recurve Men(U-21)``."""
    return f"{event} {display_gender(gender)}({category})"


def compute_age(dob: date | None, today: date) -> int | None:
    """Completed years between *dob* and *today*."""
    if dob is None:
        return None
    years = today.year - dob.year
    if (today.month, today.day) < (dob.month, dob.day):
        years -= 1
    return years if years >= 0 else None
