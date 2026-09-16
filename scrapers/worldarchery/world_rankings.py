"""World Archery's individual world ranking lists, read and checked.

Pure: no network and no database. :meth:`WorldArcheryApi.world_rankings`
fetches a list and :mod:`database.world_rankings` stores it; this decides
whether what came back is fit to store, and turns it into rows.

**A list is refused whole, never trimmed.** A list is stored as a unit, so
storing the entries that passed would publish a ranking with holes in it as
the latest issue.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final, Sequence

# The results harvest's own name builder, so an archer's name reads the same
# in a ranking row as in their results.
from scrapers.worldarchery.build import _name

__all__ = [
    "CATEGORIES", "SHORT_LIST_FRACTION", "RankingEntry", "RankingRefused",
    "check_length", "parse_list",
]

#: The senior individual lists: recurve and compound, men and women. Para,
#: youth and team lists are out of scope by decision (2026-09-16).
CATEGORIES: Final[tuple[str, ...]] = ("RM", "RW", "CM", "CW")

#: A list with fewer entries than this share of the newest stored issue is
#: taken for a truncated response rather than a real change.
SHORT_LIST_FRACTION: Final[float] = 0.5

#: The decimal places a points value may carry. World Archery awards points in
#: eighths (19.875), and the column is numeric(8,3) to hold them exactly. A
#: value with more places would be rounded on the way in, never match the
#: published list again, and be taken for a correction on every run - so the
#: list is refused instead (migration 0024).
POINTS_DECIMALS: Final[int] = 3


class RankingRefused(ValueError):
    """A list that must not be stored. The message says why."""


@dataclass(frozen=True, slots=True)
class RankingEntry:
    """One archer on one list in one issue, as it is stored."""

    category: str
    issued_on: date
    wa_athlete_id: str
    name: str
    noc: str | None
    rank: int
    previous_rank: int | None
    points: Decimal
    rank_since: date | None


def _positive_int(value: object) -> int | None:
    """*value* as a whole number above zero, or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value)
        return number if number > 0 else None
    return None


def _date(value: object) -> date | None:
    """An ISO date from the feed, or None where there is none."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def parse_list(category: str, items: Sequence[dict]) -> list[RankingEntry]:
    """Rows for one list, or :class:`RankingRefused` naming what is wrong.

    Refused when the list is empty; when its entries carry no issue date or
    more than one; or when any entry is in another list, has no rank above
    zero, has no athlete id, repeats an athlete, or has no points. A missing
    or non-positive previous rank, and a missing since-date, are stored as
    null - there is no rank 0 to keep.
    """
    if not items:
        raise RankingRefused("the list is empty")

    issued = {str(item.get("RnkDtIssued") or "") for item in items}
    if len(issued) != 1:
        raise RankingRefused(
            f"entries carry {len(issued)} issue dates: {sorted(issued)[:3]}")
    issued_on = _date(issued.pop())
    if issued_on is None:
        raise RankingRefused("the list carries no issue date")

    entries: list[RankingEntry] = []
    seen: set[str] = set()
    for item in items:
        if item.get("Cat") != category:
            raise RankingRefused(
                f"an entry is in {item.get('Cat')!r}, not {category!r}")
        rank = _positive_int(item.get("Rnk"))
        if rank is None:
            raise RankingRefused(
                f"an entry has no valid rank: {item.get('Rnk')!r}")
        athlete = item.get("Athlete") or {}
        athlete_id = str(athlete.get("Id") or "").strip()
        if not athlete_id:
            raise RankingRefused(f"the entry ranked {rank} has no athlete id")
        if athlete_id in seen:
            raise RankingRefused(f"athlete {athlete_id} appears twice")
        seen.add(athlete_id)
        try:
            points = Decimal(str(item["Points"]))
        except (KeyError, InvalidOperation):
            raise RankingRefused(
                f"athlete {athlete_id} has no valid points") from None
        if not points.is_finite():
            raise RankingRefused(f"athlete {athlete_id} has no valid points")
        if -points.normalize().as_tuple().exponent > POINTS_DECIMALS:
            raise RankingRefused(
                f"athlete {athlete_id} has points {points} with more than "
                f"{POINTS_DECIMALS} decimal places, which would be stored rounded")
        entries.append(RankingEntry(
            category=category,
            issued_on=issued_on,
            wa_athlete_id=athlete_id,
            name=_name(athlete),
            noc=str(athlete.get("NOC") or "").strip() or None,
            rank=rank,
            previous_rank=_positive_int(item.get("RnkOld")),
            points=points,
            rank_since=_date(item.get("RnkDtSince")),
        ))
    return entries


def check_length(count: int, stored_count: int | None) -> None:
    """Refuse a list much shorter than the newest issue stored for it."""
    if stored_count and count < stored_count * SHORT_LIST_FRACTION:
        raise RankingRefused(
            f"{count} entries where the newest stored issue has "
            f"{stored_count}; taken for a truncated response")
