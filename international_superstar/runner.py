"""Run one incremental World Archery update.

Orchestration only. Every piece of real work belongs to something that already
existed and is called here rather than reimplemented:

    discovery   Harvester.catalogue          (scrapers/worldarchery/harvest.py)
    assessment  international_superstar.state
    harvest     Harvester.harvest_results / harvest_scorecards
    cache       ResponseCache                (scrapers/worldarchery/cache.py)
    build       scrapers.worldarchery.build  (via the loader's generators)
    load        InternationalLoader          (database/international.py)

The shape of a run is: work out what needs doing before doing any of it, then do
only that, one competition at a time, and report. Nothing here decides how to
parse a match or name a round - those questions were answered once, in the
modules above, and are answered the same way whether a competition arrives
through the first full harvest or through this.

**One competition's failure is one competition's failure.** Each is harvested
inside its own try, and a competition that raises is left unmarked in the cache,
so the next run finds it outstanding and tries again. Nothing about it is
committed to Postgres, because the load runs afterwards and is scoped to the
competitions that actually succeeded.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date

from database.connection import connect
from database.international import InternationalLoader
from international_superstar.identity import (
    IdentityOutcome, settle_identities,
)
from international_superstar.state import (
    CURRENT, EXCLUDED, INCOMPLETE, NEW, RECHECK_DAYS, UNLOADED,
    CompetitionPlan, assess, excluded_competitions,
)
from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import (
    CATEGORIES, RIO_2016, STAGE_RESULTS, STAGE_SCORECARDS, Harvester,
)
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["Superstar", "RunReport"]


@dataclass(slots=True)
class RunReport:
    """What one run found and did."""

    discovered: int = 0
    plans: list[CompetitionPlan] = field(default_factory=list)
    processed: list[int] = field(default_factory=list)
    failed: list[tuple[int, str, str]] = field(default_factory=list)
    results_calls: int = 0
    scorecard_calls: int = 0
    cached_hits: int = 0
    before: dict[str, int] = field(default_factory=dict)
    after: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    identity: IdentityOutcome | None = None
    duration_seconds: float = 0.0
    dry_run: bool = False

    def by_state(self, state: str) -> list[CompetitionPlan]:
        return [p for p in self.plans if p.state == state]

    @property
    def outstanding(self) -> list[CompetitionPlan]:
        return [p for p in self.plans if p.needs_work]

    @property
    def succeeded(self) -> bool:
        return not self.failed


#: The tables a run reports on, in the order a reader wants them.
TRACKED = (
    "wa_competitions", "wa_events", "wa_athletes", "wa_qualification",
    "wa_elimination_matches", "wa_final_ranks", "wa_match_arrows",
    "wa_qualification_arrows",
)


class Superstar:
    """The incremental update, start to finish."""

    def __init__(self, cache: ResponseCache, *, api=None,
                 since: date = RIO_2016, recheck_days: int = RECHECK_DAYS,
                 use_database: bool = True):
        """*use_database* off keeps a run entirely off Postgres.

        Not a convenience. A test that drives a stub World Archery still calls
        `run`, and `run` loads what it harvested - so with this defaulted on and
        no way to turn it off, a test suite writes its fixtures into the
        production archive. It did: "Test Cup", "Bad" and "Good B" reached
        `wa_competitions`, with three events and ten result rows behind them,
        and were removed by hand.

        Tests pass ``use_database=False``. Nothing else should.
        """
        self._cache = cache
        self._harvester = Harvester(cache, api=api) if api else Harvester(cache)
        self._since = since
        self._recheck_days = recheck_days
        self._use_database = use_database

    # -- discovery ---------------------------------------------------------

    def plan(self, *, refresh: bool = True, force_recheck: bool = False,
             limit: int | None = None) -> list[CompetitionPlan]:
        """Assess every competition in the window. No writes, no result fetches.

        *refresh* re-reads the World Archery competition list, which is the one
        network call a plan makes and the only way a genuinely new competition
        can be discovered. It costs about two minutes server-side, which is why
        the catalogue is otherwise cached.
        """
        competitions = self._harvester.catalogue(since=self._since, refresh=refresh)
        loaded = self._loaded_events()
        # Computed once: the 1440 test reads every cached qualification
        # block, which is not something to do per competition.
        excluded = excluded_competitions(self._cache)
        plans = [
            assess(competition, self._cache, loaded,
                   recheck_days=self._recheck_days, force_recheck=force_recheck,
                   excluded=excluded)
            for competition in competitions
        ]
        # Newest first: a competition that just finished is the one most likely
        # to be why somebody ran this.
        plans.sort(key=lambda p: (not p.needs_work, p.competition.start),
                   reverse=False)
        plans.sort(key=lambda p: p.needs_work, reverse=True)
        if limit is not None:
            keep = [p for p in plans if p.needs_work][:limit]
            plans = keep + [p for p in plans if not p.needs_work]
        return plans

    def _loaded_events(self) -> dict[int, int]:
        """How many events Postgres holds for each competition."""
        if not self._use_database:
            return {}
        try:
            with connect(readonly=True) as conn, conn.cursor() as cur:
                cur.execute("select wa_competition_id, count(*) as n "
                            "from wa_events group by 1")
                return {int(r["wa_competition_id"]): int(r["n"])
                        for r in cur.fetchall()}
        except Exception as exc:                       # noqa: BLE001
            logger.warning("Could not read wa_events: %s", exc)
            return {}

    def table_counts(self) -> dict[str, int]:
        """Row counts for the archive's tables, or empty if unreadable.

        Public because `--status` reports them: an operator asking where the
        archive stands wants its size, not only what is outstanding.
        """
        return self._table_counts()

    def _table_counts(self) -> dict[str, int]:
        if not self._use_database:
            return {}
        try:
            with connect(readonly=True) as conn, conn.cursor() as cur:
                out = {}
                for table in TRACKED:
                    cur.execute(f"select count(*) as n from {table}")
                    out[table] = int(cur.fetchone()["n"])
                return out
        except Exception as exc:                       # noqa: BLE001
            logger.warning("Could not count tables: %s", exc)
            return {}

    # -- the run -----------------------------------------------------------

    def run(self, *, dry_run: bool = False, refresh: bool = True,
            force_recheck: bool = False, limit: int | None = None,
            skip_scorecards: bool = False, ask: bool = True) -> RunReport:
        started = time.monotonic()
        report = RunReport(dry_run=dry_run)

        plans = self.plan(refresh=refresh, force_recheck=force_recheck, limit=limit)
        report.plans = plans
        report.discovered = len(plans)

        if dry_run:
            report.duration_seconds = time.monotonic() - started
            return report

        report.before = self._table_counts()

        for plan in plans:
            if not (plan.needs_results or plan.needs_scorecards):
                continue
            try:
                self._harvest_one(plan, report, skip_scorecards=skip_scorecards)
            except KeyboardInterrupt:
                raise
            except Exception as exc:                   # noqa: BLE001
                # Left unmarked in the cache on purpose: the next run finds it
                # outstanding and retries. Nothing of it reaches Postgres,
                # because the load below is scoped to what succeeded.
                logger.exception("Competition %s failed", plan.id)
                report.failed.append((plan.id, plan.name, str(exc)[:200]))
                continue
            report.processed.append(plan.id)

        # Load whatever is now harvested and not yet in Postgres, plus anything
        # this run touched. Scoped, so the 3.9 million arrows already loaded are
        # not rewritten to add one competition.
        to_load = {p.id for p in plans if p.needs_load and p.id not in
                   {f[0] for f in report.failed}}
        to_load |= set(report.processed)
        if to_load and self._use_database:
            self._load(to_load, report)

        report.after = self._table_counts()

        # An update brings in athletes as well as results. Most resolve
        # themselves; the ones that cannot are asked about now, while somebody
        # is at the terminal and the evidence is in front of them. Never in a
        # dry run, and never without a terminal - see
        # `international_superstar.identity`.
        if self._use_database:
            report.identity = self._settle_identities(ask=ask)

        report.duration_seconds = time.monotonic() - started
        return report

    def _settle_identities(self, *, ask: bool) -> IdentityOutcome | None:
        try:
            with connect() as conn:
                return settle_identities(conn, ask=ask)
        except Exception as exc:                       # noqa: BLE001
            # A failure here must not lose a harvest that succeeded. The
            # athletes stay unlinked and the next run asks again.
            logger.exception("Identity pass failed")
            self_report = f"identity pass failed: {str(exc)[:120]}"
            logger.warning(self_report)
            return None

    def _harvest_one(self, plan: CompetitionPlan, report: RunReport, *,
                     skip_scorecards: bool) -> None:
        """Fetch what this competition is missing, and only that."""
        from scrapers.worldarchery.harvest import HarvestSummary

        competition = plan.competition
        if not self._cache.has(CATEGORIES, competition.id):
            self._cache.put(CATEGORIES, competition.id,
                            self._harvester._api.categories(competition.id))
            report.results_calls += 1

        if plan.needs_results:
            summary = HarvestSummary()
            # A competition already in the cache is being re-harvested because
            # something in it looked unfinished, so the empty blocks are exactly
            # the ones worth asking about again.
            complete = self._harvester.harvest_results(
                competition, summary, refetch_empty=plan.state != NEW)
            report.results_calls += summary.calls
            report.cached_hits += summary.cached
            if complete:
                self._cache.mark_done(competition.id, STAGE_RESULTS)

        # Scorecards are attempted whenever results were just fetched, not only
        # when the plan asked for them. The plan is drawn before any request is
        # made, so a competition being harvested for the first time has no
        # cached standings yet and reports no scorecards pending - it would take
        # two runs to collect them. `harvest_scorecards` is itself incremental,
        # so asking when there is nothing to do costs nothing.
        wants_scorecards = plan.needs_scorecards or plan.needs_results
        if wants_scorecards and not skip_scorecards:
            summary = HarvestSummary()
            complete = self._harvester.harvest_scorecards(competition, summary)
            report.scorecard_calls += summary.calls
            report.cached_hits += summary.cached
            if complete:
                self._cache.mark_done(competition.id, STAGE_SCORECARDS)
            else:
                report.warnings.append(
                    f"{competition.name[:44]}: scorecards deferred, "
                    "qualification not fully harvested yet")

    def _load(self, competitions: set[int], report: RunReport) -> None:
        """Load exactly these competitions into Postgres.

        A fresh `InternationalLoader` scoped to them: every statement is an
        upsert on a natural key, and the arrow tables delete only these
        competitions' rows before rewriting them.
        """
        try:
            with connect() as conn:
                loader = InternationalLoader(conn, self._cache, only=competitions)
                loader.load()
                for table, count in loader.counts.items():
                    if count and table.endswith(")"):
                        report.warnings.append(f"{table}: {count}")
        except Exception as exc:                       # noqa: BLE001
            logger.exception("Load failed")
            report.failed.append((0, "database load", str(exc)[:200]))
