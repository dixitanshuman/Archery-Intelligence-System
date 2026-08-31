"""Benchmark scores read from the international archive, not the API.

The original collector asked World Archery for one competition at a time. That
was right when the archive did not exist; it is wrong now that International
Superstar has harvested every outdoor target competition since Rio 2016 into
Postgres. Reading from the archive is faster, needs no network, and covers
almost twice as many competitions: 198 scores at each anchor rank against the
cached collection's 114.

It also made the 2026 anchor revision possible at all. The cached dataset was
filtered to the ranks in force when it was collected - 1, 2, 3 and 32 - so the
new eighth-place anchor simply is not in it, and no amount of recomputation
would have produced one.

**The round validity rule is unchanged in substance.** Only a standard 720 - two
360-arrow distances - counts, and the archive records that directly as
``distances_recorded``. That is the same evidence the scorecard reader used,
already extracted: Madrid 2026's compound event, shot over a single 36-arrow
distance, has ``distances_recorded = 1`` and drops out here exactly as it did
there. Nothing is excluded by name.
"""

from __future__ import annotations

from benchmarks.extraction import ScoreRecord
from benchmarks.rules import (EXCLUDED_COMPETITION_IDS, MAX_QUALIFICATION_SCORE,
                              RANKS, SOURCES)
from database.connection import fetch_all
from scrapers.worldarchery.categories import ELIGIBLE_CODES
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["collect_from_archive", "ArchiveShortfall"]

#: World Archery's own SubLevel -> the source key the benchmark reports under.
_TAG_TO_TYPE = {source.tag: source.key for source in SOURCES}
_TAG_TO_SOURCE = {source.tag: source for source in SOURCES}


class ArchiveShortfall(dict):
    """``(category, rank) -> how many scores were found``, for reporting."""


def collect_from_archive() -> tuple[list[ScoreRecord], ArchiveShortfall]:
    """Every qualification score sitting at a benchmark rank, from Postgres."""
    rows = fetch_all("""
        select c.wa_competition_id   as competition_id,
               c.name                as competition_name,
               c.start_date          as competition_date,
               c.sub_level           as competition_tag,
               coalesce(c.venue, c.place, '') as venue,
               e.category_code,
               q.rank,
               q.total               as qualification_score,
               a.name                as athlete_name,
               coalesce(a.noc, '') as athlete_noc,
               a.wa_athlete_id::text as athlete_id,
               (select count(*) from wa_qualification q2
                 where q2.wa_event_id = q.wa_event_id
                   and q2.total is not null and q2.total > 0) as field_size
        from wa_qualification q
        join wa_events e       on e.wa_event_id = q.wa_event_id
        join wa_competitions c on c.wa_competition_id = e.wa_competition_id
        join wa_athletes a     on a.wa_athlete_id = q.wa_athlete_id
        where q.rank = any(%(ranks)s)
          and q.total is not null
          and q.total > 0
          and q.total <= %(cap)s
          -- Two distances is what makes it a 720. A single 36-arrow distance
          -- is a different round and its scores are not comparable.
          and q.distances_recorded = 2
          and c.sub_level = any(%(tags)s)
        order by c.start_date, e.category_code, q.rank
    """, {"ranks": list(RANKS),
          "cap": MAX_QUALIFICATION_SCORE,
          "tags": list(_TAG_TO_TYPE)})

    records: list[ScoreRecord] = []
    seen: set[tuple[int, str, int]] = set()
    shortfall = ArchiveShortfall()

    for row in rows:
        code = row["category_code"]
        category = ELIGIBLE_CODES.get(code)
        if category is None:
            continue                       # para, barebow, masters: out of scope
        if row["competition_id"] in EXCLUDED_COMPETITION_IDS:
            continue

        key = (row["competition_id"], code, row["rank"])
        if key in seen:
            # A repeated rank is a feed oddity - ties are broken on tens and
            # Xs, so two archers cannot share one. Keep the first, as the API
            # collector did, rather than double-count the position.
            logger.warning("Duplicate rank %d in competition %s / %s",
                           row["rank"], row["competition_id"], code)
            continue
        seen.add(key)

        day = row["competition_date"]
        records.append(ScoreRecord(
            competition_id=row["competition_id"],
            competition_name=row["competition_name"],
            competition_date=day.isoformat(),
            competition_year=day.year,
            competition_type=_TAG_TO_TYPE[row["competition_tag"]],
            competition_tag=row["competition_tag"],
            venue=row["venue"],
            category_code=code,
            event_level=category.event_level,
            event_name=category.event_name,
            gender=category.gender,
            rank=row["rank"],
            qualification_score=int(row["qualification_score"]),
            athlete_name=row["athlete_name"],
            athlete_noc=row["athlete_noc"],
            athlete_id=row["athlete_id"],
            field_size=int(row["field_size"]),
        ))

    records = _newest_per_source(records)

    for record in records:
        pair = (record.category_code, record.rank)
        shortfall[pair] = shortfall.get(pair, 0) + 1

    logger.info("Collected %d benchmark scores from the archive across %d "
                "category/rank pairs", len(records), len(shortfall))
    return records, shortfall


def _newest_per_source(records: list[ScoreRecord]) -> list[ScoreRecord]:
    """Keep only the newest ``count`` valid competitions of each source.

    The window is per source *and* per category, which is the rule as written:
    validity is decided per category, so a World Cup stage that ran a standard
    720 for recurve and a short round for compound counts toward the recurve
    window and not the compound one. Applying the limit per source alone would
    let a stage that is invalid for compound consume one of compound's twelve.
    """
    by_key: dict[tuple[str, str], set] = {}
    for record in records:
        by_key.setdefault((record.competition_tag, record.category_code),
                          set()).add((record.competition_date,
                                      record.competition_id))

    keep: dict[tuple[str, str], set] = {}
    for key, competitions in by_key.items():
        tag = key[0]
        limit = _TAG_TO_SOURCE[tag].count
        newest = sorted(competitions, reverse=True)[:limit]
        keep[key] = {competition_id for _, competition_id in newest}

    return [r for r in records
            if r.competition_id in keep[(r.competition_tag, r.category_code)]]
