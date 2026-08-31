"""Decide what each World Archery competition actually needs.

This is the part that makes the existing pipeline incremental. The harvester
already knows how to fetch a competition and the loader already knows how to
build one; neither knows whether it is worth doing again. That question is
answered here, from the cache and the database, before a single request is made.

**Why "have we seen it?" is not enough.** `Harvester.new_competitions` reports
competitions the cache has never held, which is right for a first pass and wrong
for every pass after it. World Archery publishes a competition in instalments -
entries, then qualification, then the brackets, then the final placings, over
days or weeks - and the existing harvester marks a competition done the first
time it completes a pass. `harvest_results` then skips every category, because
`ResponseCache.has` is true for a block that was fetched while it was still
empty. A competition harvested on finals morning keeps its empty bracket
forever.

So a cached block is read here for *what is in it*, not merely whether it
exists, and four states come out:

``NEW``
    Nothing cached. Needs the full ``results`` stage.
``INCOMPLETE``
    Cached, but with gaps that could still fill - an empty bracket or an empty
    placings list on a competition recent enough to still be publishing, or
    scorecards that were never fetched.
``UNLOADED``
    Harvested and complete, but absent from Postgres or short of rows there.
``CURRENT``
    Nothing to do.

**Recency is what stops this re-asking forever.** An empty bracket on a 2017
competition is not a gap, it is a competition that ran no bracket - and dozens
did. Re-checking all 218 every run would cost ~4,000 requests to learn nothing.
A gap is therefore only worth re-asking about while the competition is recent
enough to still be publishing; past that window an empty block is taken as the
answer. :data:`RECHECK_DAYS` is that window and is deliberately generous.

Scorecards need no such rule. Whether an athlete's card is cached is a fact
about the cache, so the count of missing ones is exact and costs nothing to
compute.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from scrapers.worldarchery.api import Competition
from scrapers.worldarchery.build import (
    EXCLUDED_COMPETITIONS, _excluded_competitions,
)
from scrapers.worldarchery.cache import ResponseCache, has_rows
from scrapers.worldarchery.categories import categorise
from scrapers.worldarchery.harvest import (
    ARROWS, CATEGORIES, MATCHES, QUALIFICATION, RANKING,
    STAGE_RESULTS, STAGE_SCORECARDS,
)

__all__ = [
    "CompetitionPlan", "NEW", "INCOMPLETE", "UNLOADED", "CURRENT", "EXCLUDED",
    "RECHECK_DAYS", "assess", "excluded_competitions",
]

NEW = "NEW"
INCOMPLETE = "INCOMPLETE"
UNLOADED = "UNLOADED"
CURRENT = "CURRENT"
EXCLUDED = "EXCLUDED"

#: How long after a competition starts its published results may still change.
#: World Archery posts a stage within hours and the rest within days; three
#: months is far beyond that and still cheap, because only competitions with an
#: actual gap are re-asked at all.
RECHECK_DAYS = 90


def excluded_competitions(cache: ResponseCache) -> dict[int, str]:
    """Every competition the build refuses, with why - both kinds.

    The build excludes on two different grounds and a caller that checks only
    one will chase a competition that can never load. `EXCLUDED_COMPETITIONS`
    names Antalya 2025 by id; the 1440-round competitions are recognised instead
    from their own scores, because no field in the feed announces the round.

    A dry run found this the honest way: the 2026 Oceania Championships showed
    as needing a load, would have loaded nothing, and would have shown as
    needing a load again on every future run.
    """
    out: dict[int, str] = dict(EXCLUDED_COMPETITIONS)
    for comp_id in _excluded_competitions(cache):
        out.setdefault(
            comp_id,
            "qualification shot over a 1440 round, which is not comparable "
            "with the 720 the rest of the archive holds")
    return out


@dataclass(slots=True)
class CompetitionPlan:
    """What one competition needs, and why."""

    competition: Competition
    state: str
    needs_results: bool = False
    needs_scorecards: bool = False
    needs_load: bool = False
    scorecards_pending: int = 0
    reasons: list[str] = field(default_factory=list)

    @property
    def id(self) -> int:
        return self.competition.id

    @property
    def name(self) -> str:
        return self.competition.name

    @property
    def needs_work(self) -> bool:
        return self.needs_results or self.needs_scorecards or self.needs_load

    def why(self) -> str:
        return "; ".join(self.reasons) or "nothing outstanding"


def _eligible(competition: Competition) -> list[str]:
    """The individual category codes in scope, as the harvester defines them."""
    return [code for code in competition.categories if categorise(code)]


def _standings_athletes(cache: ResponseCache, comp_id: int, code: str) -> list[str]:
    """Athlete ids in a cached qualification block, in published order."""
    block = cache.get(QUALIFICATION, comp_id, code)
    if isinstance(block, list):
        block = block[0] if block else {}
    if not isinstance(block, dict):
        return []
    out = []
    for entry in block.get("Results") or []:
        identifier = str((entry.get("Athlete") or {}).get("Id") or "").strip()
        if identifier:
            out.append(identifier)
    return out


def assess(
    competition: Competition,
    cache: ResponseCache,
    loaded: dict[int, int],
    *,
    today: date | None = None,
    recheck_days: int = RECHECK_DAYS,
    force_recheck: bool = False,
    excluded: dict[int, str] | None = None,
) -> CompetitionPlan:
    """What this competition needs, from the cache and the database.

    *loaded* maps competition id to how many events Postgres holds for it, so a
    competition harvested but never loaded is caught without a second query per
    competition.

    Makes no network requests. Everything here is answered from state already on
    disk, which is what lets a run decide its own size before it starts.
    """
    today = today or date.today()
    plan = CompetitionPlan(competition=competition, state=CURRENT)

    # Both kinds of exclusion, or a competition the build drops on its scores
    # is reported as needing a load on every run and never gets one.
    excluded = EXCLUDED_COMPETITIONS if excluded is None else excluded
    if competition.id in excluded:
        plan.state = EXCLUDED
        plan.reasons.append(excluded[competition.id])
        return plan

    codes = _eligible(competition)
    if not codes:
        # Para, barebow, masters, team-only. Visited once for its metadata and
        # correctly yields nothing; there is no work here on any future run.
        plan.reasons.append("no individual recurve or compound categories")
        return plan

    seen_at_all = cache.has(CATEGORIES, competition.id) or cache.is_done(
        competition.id, STAGE_RESULTS)

    # -- the results stage -------------------------------------------------
    missing_blocks: list[str] = []
    empty_blocks: list[str] = []
    for code in codes:
        for label, content in (("qualification", QUALIFICATION),
                               ("matches", MATCHES),
                               ("placings", RANKING)):
            if not cache.has(content, competition.id, code):
                missing_blocks.append(f"{code} {label}")
            elif not has_rows(cache.get(content, competition.id, code)):
                empty_blocks.append(f"{code} {label}")

    if not seen_at_all or len(missing_blocks) == len(codes) * 3:
        plan.state = NEW
        plan.needs_results = True
        plan.reasons.append("never harvested")
    elif missing_blocks:
        plan.state = INCOMPLETE
        plan.needs_results = True
        plan.reasons.append(
            f"{len(missing_blocks)} block(s) never fetched"
            f" ({', '.join(missing_blocks[:3])}"
            f"{', ...' if len(missing_blocks) > 3 else ''})")

    # An empty block may simply not have been published yet. Worth one more ask
    # while the competition is recent; past that it is the answer.
    if empty_blocks and not plan.needs_results:
        started = _start_date(competition)
        fresh = started is None or (today - started) <= timedelta(days=recheck_days)
        if fresh or force_recheck:
            plan.state = INCOMPLETE
            plan.needs_results = True
            plan.reasons.append(
                f"{len(empty_blocks)} block(s) empty and the competition is "
                f"{'recent' if fresh else 'being force-checked'}"
                f" ({', '.join(empty_blocks[:3])}"
                f"{', ...' if len(empty_blocks) > 3 else ''})")

    # -- the scorecard stage -----------------------------------------------
    # Exact, and free: whether a card is cached is a fact about the cache.
    pending = 0
    for code in codes:
        if not cache.has(QUALIFICATION, competition.id, code):
            continue
        for athlete_id in _standings_athletes(cache, competition.id, code):
            if not cache.has(ARROWS, competition.id, code, athlete_id):
                pending += 1
    if pending:
        plan.scorecards_pending = pending
        plan.needs_scorecards = True
        if plan.state == CURRENT:
            plan.state = INCOMPLETE
        plan.reasons.append(f"{pending} scorecard(s) not harvested")

    # -- Postgres ----------------------------------------------------------
    # Only meaningful once the competition has something worth loading.
    if not plan.needs_results:
        expected = sum(
            1 for code in codes
            if has_rows(cache.get(QUALIFICATION, competition.id, code))
            or has_rows(cache.get(MATCHES, competition.id, code))
        )
        held = loaded.get(competition.id, 0)
        if expected and held < expected:
            plan.needs_load = True
            if plan.state == CURRENT:
                plan.state = UNLOADED
            plan.reasons.append(
                f"Postgres holds {held} of {expected} event(s)")
    else:
        # Whatever the harvest brings will need loading.
        plan.needs_load = True

    return plan


def _start_date(competition: Competition) -> date | None:
    try:
        return date.fromisoformat(competition.start[:10])
    except (TypeError, ValueError):
        return None
