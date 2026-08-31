"""Turning one competition's qualification standings into benchmark records.

Only four finishing positions matter - see :data:`benchmarks.rules.RANKS` - so
this module reads a category's standings once and keeps just those rows. Every
record carries enough competition and category metadata to be traced back to the
page it came from without consulting anything else.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from benchmarks.rounds import RoundCheck, classify_round
from benchmarks.rules import MAX_QUALIFICATION_SCORE, RANKS
from scrapers.worldarchery.api import Competition, WorldArcheryApi
from scrapers.worldarchery.categories import EventCategory
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["ScoreRecord", "CategoryExtraction", "extract_category"]


@dataclass(frozen=True, slots=True)
class ScoreRecord:
    """One qualification score at one of the benchmark ranks."""

    competition_id: int
    competition_name: str
    competition_date: str  # ISO, sortable
    competition_year: int
    competition_type: str  # the source key: Olympics, World Cup, ...
    competition_tag: str  # World Archery's own SubLevel
    venue: str
    category_code: str
    event_level: str
    event_name: str
    gender: str
    rank: int
    qualification_score: int
    athlete_name: str
    athlete_noc: str
    athlete_id: str
    field_size: int
    max_score: int = MAX_QUALIFICATION_SCORE

    def as_row(self) -> dict[str, Any]:
        """Flat mapping for the raw dataset workbook."""
        return {
            "Competition ID": self.competition_id,
            "Competition Name": self.competition_name,
            "Competition Date": self.competition_date,
            "Competition Year": self.competition_year,
            "Competition Type": self.competition_type,
            "Competition Tag": self.competition_tag,
            "Venue": self.venue,
            "Category Code": self.category_code,
            "Event Level": self.event_level,
            "Event Name": self.event_name,
            "Gender": self.gender,
            "Rank": self.rank,
            "Qualification Score": self.qualification_score,
            "Max Score": self.max_score,
            "Athlete": self.athlete_name,
            "NOC": self.athlete_noc,
            "Athlete ID": self.athlete_id,
            "Field Size": self.field_size,
        }


@dataclass(slots=True)
class CategoryExtraction:
    """What reading one competition/category produced."""

    competition: Competition
    category_code: str
    check: RoundCheck
    records: list[ScoreRecord] = field(default_factory=list)
    #: Ranks the rules asked for that this competition could not supply, almost
    #: always rank 32 in a field smaller than 32.
    missing_ranks: tuple[int, ...] = ()

    @property
    def usable(self) -> bool:
        """Whether this competition counts towards a source's quota.

        A valid 720 round that produced at least one wanted rank counts, even if
        the field was too small to reach rank 32. Dropping the whole competition
        because of a short field would silently shrink the rank 1 sample too.
        """
        return bool(self.check) and bool(self.records)


def _athlete_name(athlete: dict) -> str:
    """Readable name from the feed's given/family name fields."""
    given = str(athlete.get("GName") or "").strip()
    family = str(athlete.get("FName") or "").strip()
    parts = [p for p in (given, family) if p and p != "."]
    if len(parts) == 2 and parts[0].casefold() == parts[1].casefold():
        parts = parts[:1]
    return " ".join(" ".join(parts).split())


def _standings(api: WorldArcheryApi, competition_id: int, code: str) -> tuple[dict, list[dict]]:
    """The raw standings block and its result rows, ordered by rank."""
    block = api.qualification_block(competition_id, code)
    results = [r for r in (block.get("Results") or []) if r.get("Rnk") is not None]
    results.sort(key=lambda r: int(r["Rnk"]))
    return block, results


def extract_category(
    api: WorldArcheryApi,
    competition: Competition,
    category: EventCategory,
    source_key: str,
) -> CategoryExtraction:
    """Read the benchmark ranks for one competition and one category.

    Returns an extraction even when the round is rejected, so the caller can
    report *why* a competition was skipped rather than it vanishing silently.
    """
    block, standings = _standings(api, competition.id, category.code)
    check = classify_round(api, competition.id, category.code, block, standings)

    if not check:
        logger.info(
            "Rejected %s / %s: %s",
            competition.name,
            category.code,
            check.reason,
            extra={"event": "benchmark.round_rejected"},
        )
        return CategoryExtraction(competition, category.code, check)

    by_rank: dict[int, dict] = {}
    for entry in standings:
        rank = int(entry["Rnk"])
        if rank not in RANKS:
            continue
        score = int(entry.get("Score") or 0)
        if not score:
            # A zero at a listed rank is a withdrawal, not a result.
            continue
        if rank in by_rank:
            # Ties are broken by tens and Xs, so a repeated rank is a feed
            # oddity. Keep the first and say so rather than double-counting.
            logger.warning(
                "Duplicate rank %d in %s / %s; keeping the first",
                rank,
                competition.name,
                category.code,
            )
            continue
        by_rank[rank] = entry

    records = [
        ScoreRecord(
            competition_id=competition.id,
            competition_name=competition.name,
            competition_date=competition.start,
            competition_year=competition.year,
            competition_type=source_key,
            competition_tag=competition.sub_level,
            venue=competition.venue,
            category_code=category.code,
            event_level=category.event_level,
            event_name=category.event_name,
            gender=category.gender,
            rank=rank,
            qualification_score=int(entry.get("Score") or 0),
            athlete_name=_athlete_name(entry.get("Athlete") or {}),
            athlete_noc=str((entry.get("Athlete") or {}).get("NOC") or "").strip().upper(),
            athlete_id=str((entry.get("Athlete") or {}).get("Id") or "").strip(),
            field_size=len(standings),
        )
        for rank, entry in sorted(by_rank.items())
    ]

    return CategoryExtraction(
        competition=competition,
        category_code=category.code,
        check=check,
        records=records,
        missing_ranks=tuple(r for r in RANKS if r not in by_rank),
    )
