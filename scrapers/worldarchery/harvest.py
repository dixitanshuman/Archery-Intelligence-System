"""Fetch World Archery results into the response cache.

This is the slow half of the international scrape and it does one thing: get
every raw response onto disk. Nothing here interprets a result, and no output
file is written - :mod:`scrapers.worldarchery.build` turns the cache into
workbooks afterwards, offline and in seconds. Keeping the two apart means the
output shape can change without re-fetching a hundred thousand responses.

Work is divided into stages, and each is recorded per competition as it
finishes:

``meta``
    The categories the competition ran.
``results``
    Qualification standings, elimination matches and final placings - three
    calls per category. This is the structural data, and it is cheap: a few
    thousand requests for the whole archive.
``scorecards``
    Every athlete's qualification scorecard, one request each. This is the
    expensive stage by two orders of magnitude, and it is separate for that
    reason - the structural harvest finishes in under an hour, and scorecards
    can run overnight without holding it up.

**Elimination arrows are not a stage.** They arrive inside the match payload
already, so the whole bracket - every arrow of every set of every round - costs
nothing beyond ``results``. The stage below fetches only the qualification
round, which is why it is called ``scorecards`` and not ``arrows``: the old
name made a status line of "79/281" read as though most of the arrow data were
missing, when in fact all of it was in hand except the qualification half.

    python -m scrapers.worldarchery.harvest --stage results
    python -m scrapers.worldarchery.harvest --stage scorecards
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from scrapers.worldarchery.api import Competition, WorldArcheryApi
from scrapers.worldarchery.cache import ResponseCache, has_rows
from scrapers.worldarchery.categories import categorise
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["Harvester", "HarvestSummary", "DEFAULT_CACHE", "RIO_2016"]

#: The 2016 Rio opening ceremony - the archive boundary the project works from.
RIO_2016 = date(2016, 8, 5)

DEFAULT_CACHE = Path("Logs/state/worldarchery.sqlite")

QUALIFICATION = "QUAIND"
MATCHES = "MATCHIND"
RANKING = "RANKIND"
ARROWS = "QUAINDARROWS"
CATEGORIES = "CATEGORIES"
#: The competition list itself, stored under competition 0 - it belongs to no
#: single competition and there is only ever one of it.
CATALOGUE = "CATALOGUE"

STAGE_META = "meta"
STAGE_RESULTS = "results"
#: Named for what it fetches, which is the qualification scorecard - one
#: request per athlete. It is emphatically *not* "the arrows": every arrow of
#: every set of every elimination match arrives inside the match payload during
#: the results stage and costs nothing extra. Calling this stage "arrows" made
#: a status line reading "79/281" look as though three quarters of the arrow
#: data were missing, when the elimination arrows were complete throughout.
STAGE_SCORECARDS = "scorecards"

#: What the stage used to be called. Progress recorded under the old name is
#: migrated on open rather than abandoned - renaming a stage must not re-fetch
#: tens of thousands of scorecards that were already collected under it.
LEGACY_SCORECARD_STAGE = "arrows"


@dataclass(slots=True)
class HarvestSummary:
    competitions_seen: int = 0
    competitions_done: int = 0
    competitions_skipped: int = 0
    calls: int = 0
    cached: int = 0
    categories: int = 0
    athletes: int = 0
    #: Competitions that could not be finished yet and were left unmarked, so a
    #: later run picks them up rather than treating them as done.
    incomplete: int = 0
    failures: list[tuple[str, str]] = field(default_factory=list)
    duration_seconds: float = 0.0


class Harvester:
    """Walks competitions and fills the cache."""

    def __init__(self, cache: ResponseCache, *, api: WorldArcheryApi | None = None):
        self._cache = cache
        self._api = api or WorldArcheryApi()
        self._cache.rename_stage(LEGACY_SCORECARD_STAGE, STAGE_SCORECARDS)

    # -- competition list --------------------------------------------------

    def catalogue(self, *, since: date, refresh: bool = False) -> list[Competition]:
        """Every eligible competition on or after *since*, oldest first.

        Oldest first is deliberate. A harvest is usually resumed rather than
        started, and working forwards means the run always extends a
        contiguous, complete stretch of history rather than leaving holes in
        the middle of it.

        The list is cached. Assembling it server-side takes about two minutes
        against a second or so for any other call, and a resumed harvest would
        otherwise pay that before doing any work at all. *refresh* re-fetches
        it, which is what picks up competitions that have finished since - see
        :meth:`new_competitions`.
        """
        raw = None if refresh else self._cache.get(CATALOGUE, 0)
        if raw is None:
            raw = [_as_dict(c) for c in self._api.catalogue()]
            self._cache.put(CATALOGUE, 0, raw)
        competitions = [
            _as_competition(c) for c in raw
            if str(c.get("start") or "") >= since.isoformat()
        ]
        competitions.sort(key=lambda c: (c.start, c.id))
        return competitions

    def new_competitions(self, *, since: date) -> list[Competition]:
        """Competitions the cache has never seen, newest first.

        This is what an incremental update asks: re-read the catalogue, and
        report what appeared since last time. A competition counts as seen once
        its ``results`` stage finished, so one abandoned half-way through is
        reported again rather than lost.
        """
        done = self._cache.done_competitions(STAGE_RESULTS)
        fresh = [c for c in self.catalogue(since=since, refresh=True)
                 if c.id not in done]
        fresh.sort(key=lambda c: (c.start, c.id), reverse=True)
        return fresh

    # -- stages ------------------------------------------------------------

    def _eligible(self, competition: Competition) -> list[str]:
        """The individual category codes in scope for this competition."""
        return [code for code in competition.categories if categorise(code)]

    def harvest_results(
        self, competition: Competition, summary: HarvestSummary, *,
        refetch_empty: bool = False,
    ) -> bool:
        """Qualification, matches and final placings for every category.

        *refetch_empty* asks again for a block that was fetched while it held
        nothing. It is off by default, which is right for a first harvest: an
        empty block is usually a competition that ran no bracket, and dozens
        did, so re-fetching them all costs thousands of requests to learn
        nothing.

        It is what an incremental update needs, though. World Archery publishes
        a competition in instalments, and a competition harvested on finals
        morning has an empty bracket cached and `has` reporting true for it -
        so without this the brackets published an hour later are never
        collected, by this or any later run. The caller decides when re-asking
        is worth it; see :mod:`international_superstar.state`.
        """
        for code in self._eligible(competition):
            summary.categories += 1
            for content, call in (
                (QUALIFICATION, self._api.qualification_block),
                (MATCHES, self._api.matches),
                (RANKING, self._api.ranking),
            ):
                if self._cache.has(content, competition.id, code):
                    if not refetch_empty or has_rows(
                            self._cache.get(content, competition.id, code)):
                        summary.cached += 1
                        continue
                payload = call(competition.id, code)
                self._cache.put(content, competition.id, payload, cat_code=code)
                summary.calls += 1
        return True

    def harvest_scorecards(
        self, competition: Competition, summary: HarvestSummary
    ) -> None:
        """Every athlete's qualification scorecard.

        Reads the athlete list out of the cached qualification standings rather
        than re-fetching it, so this stage adds exactly one request per athlete
        and nothing else.

        Returns whether the competition was actually finished. A category whose
        qualification has not been harvested yet has no athlete list to work
        from, and there is nothing to do but come back later - so this reports
        incomplete rather than quietly succeeding. Without that the caller marks
        the competition done, and its scorecards are never fetched by any
        subsequent run: the stage would silently skip exactly the competitions
        that were still being harvested when it started.
        """
        complete = True
        for code in self._eligible(competition):
            # `has` rather than the truthiness of `get`. A category can be
            # fetched and hold no standings at all - 42 of them in this archive
            # publish brackets and no qualification - and an empty block is a
            # finished answer, not a missing one. Testing truthiness defers
            # those competitions on every run and never completes them.
            if not self._cache.has(QUALIFICATION, competition.id, code):
                complete = False
                continue
            block = self._cache.get(QUALIFICATION, competition.id, code)
            results = _results_of(block)
            for entry in results:
                athlete_id = str((entry.get("Athlete") or {}).get("Id") or "").strip()
                if not athlete_id:
                    continue
                if self._cache.has(ARROWS, competition.id, code, athlete_id):
                    summary.cached += 1
                    continue
                payload = self._api.arrows(competition.id, code, athlete_id)
                self._cache.put(ARROWS, competition.id, payload,
                                cat_code=code, athlete_id=athlete_id)
                summary.calls += 1
                summary.athletes += 1
        return complete

    # -- driver ------------------------------------------------------------

    def run(
        self,
        *,
        stage: str,
        since: date = RIO_2016,
        limit: int | None = None,
    ) -> HarvestSummary:
        summary = HarvestSummary()
        started = time.monotonic()

        print(f"\nCatalogue since {since} ...")
        competitions = self.catalogue(since=since)
        total = len(competitions)
        print(f"{total} outdoor target competitions with results\n")

        for index, competition in enumerate(competitions, start=1):
            summary.competitions_seen += 1
            if self._cache.is_done(competition.id, stage):
                summary.competitions_skipped += 1
                continue

            label = f"[{index}/{total}] {competition.start} {competition.name[:44]}"
            print(label)
            try:
                if not self._cache.has(CATEGORIES, competition.id):
                    self._cache.put(CATEGORIES, competition.id,
                                    self._api.categories(competition.id))
                    summary.calls += 1
                if stage == STAGE_RESULTS:
                    complete = self.harvest_results(competition, summary)
                elif stage == STAGE_SCORECARDS:
                    complete = self.harvest_scorecards(competition, summary)
                elif stage == STAGE_META:
                    complete = True
                else:
                    raise ValueError(f"unknown stage {stage!r}")
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # noqa: BLE001 - one failure must not stop a run
                summary.failures.append((competition.name, str(exc)))
                logger.exception("Failed on competition %s", competition.id)
                print(f"   ERROR: {str(exc)[:90]}")
                continue

            if not complete:
                summary.incomplete += 1
                print("   deferred - qualification not harvested yet")
                continue
            self._cache.mark_done(competition.id, stage)
            summary.competitions_done += 1
            print(f"   done - {summary.calls} call(s) so far, "
                  f"{summary.cached} already cached")

            if limit and summary.competitions_done >= limit:
                print(f"\nStopping after {limit} competitions as requested.")
                break

        summary.duration_seconds = time.monotonic() - started
        return summary



def _as_dict(competition: Competition) -> dict:
    """A :class:`Competition` as plain JSON, for storing in the cache."""
    return {
        "id": competition.id,
        "name": competition.name,
        "start": competition.start,
        "place": competition.place,
        "country": competition.country,
        "categories": list(competition.categories),
        "level": competition.level,
        "sub_level": competition.sub_level,
    }


def _as_competition(raw: dict) -> Competition:
    """Rebuild a :class:`Competition` from its cached form."""
    return Competition(
        id=int(raw["id"]),
        name=str(raw.get("name") or ""),
        start=str(raw.get("start") or ""),
        place=str(raw.get("place") or ""),
        country=str(raw.get("country") or ""),
        categories=tuple(raw.get("categories") or ()),
        level=str(raw.get("level") or ""),
        sub_level=str(raw.get("sub_level") or ""),
    )


def _results_of(block: object) -> list[dict]:
    """The ``Results`` list from a cached qualification payload.

    The cache stores whatever the API returned. ``qualification_block`` hands
    back a single block, but a payload fetched by an older version of this code
    may be the surrounding list, so both shapes are accepted rather than
    assuming one and failing on the other.
    """
    if isinstance(block, list):
        block = block[0] if block else {}
    if not isinstance(block, dict):
        return []
    results = block.get("Results")
    return results if isinstance(results, list) else []



def _make_console_printable() -> None:
    """Stop a competition's name from being able to kill a long run.

    The console on Windows defaults to cp1252, and the archive is full of names
    it cannot encode - Turkish dotless i, Spanish and Vietnamese accents, the
    en dash the feed uses in "Stage 1 - 2". Printing one raised
    ``UnicodeEncodeError`` from inside the progress line and took down a harvest
    that had already fetched 136 competitions successfully.

    Nothing about the *data* was ever at risk - it is stored as JSON and was
    intact - but an hour of fetching was, so output is made lossy rather than
    fatal: an unencodable character prints as a replacement and the run
    continues.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):  # not a reconfigurable stream
            pass


def main(argv: list[str] | None = None) -> int:
    _make_console_printable()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--stage", default=STAGE_RESULTS,
                        choices=(STAGE_META, STAGE_RESULTS, STAGE_SCORECARDS))
    parser.add_argument("--since", default=RIO_2016.isoformat(),
                        help="ISO date; defaults to the 2016 Rio opening")
    parser.add_argument("--limit", type=int, help="stop after N competitions")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--refresh-catalogue", action="store_true",
                        help="re-read the competition list before harvesting")
    args = parser.parse_args(argv)

    since = date.fromisoformat(args.since)
    with ResponseCache(args.cache) as cache:
        harvester = Harvester(cache)
        try:
            if args.refresh_catalogue:
                harvester.catalogue(since=since, refresh=True)
            summary = harvester.run(stage=args.stage, since=since, limit=args.limit)
        except KeyboardInterrupt:
            print("\nInterrupted. Everything fetched so far is in the cache and "
                  "will be skipped on the next run.\n")
            return 130

        rule = "=" * 72
        print(f"\n{rule}")
        print(f"HARVEST SUMMARY - stage {args.stage}")
        print(rule)
        print(f"  competitions seen      : {summary.competitions_seen}")
        print(f"  completed this run     : {summary.competitions_done}")
        print(f"  already complete       : {summary.competitions_skipped}")
        print(f"  categories visited     : {summary.categories}")
        print(f"  network calls          : {summary.calls}")
        print(f"  served from cache      : {summary.cached}")
        if summary.athletes:
            print(f"  athlete scorecards     : {summary.athletes}")
        print(f"  elapsed                : {summary.duration_seconds:.1f}s")
        print(f"  cache                  : {cache.path}  "
              f"({cache.competition_count()} competitions)")
        for content, count in cache.summary().items():
            print(f"      {content:16} {count:>8}")
        if summary.failures:
            print(f"\n  {len(summary.failures)} failure(s):")
            for where, why in summary.failures[:10]:
                print(f"    {where[:50]}: {why[:80]}")
        print(rule + "\n")
        return 1 if summary.failures else 0


if __name__ == "__main__":
    sys.exit(main())
