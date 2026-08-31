"""Tests for International Superstar - the incremental update layer.

Everything runs offline against a stub API and a temporary cache. The scenarios
pinned here are the ones that decide whether an incremental updater is safe to
run unattended:

* an unchanged competition is left alone, and running twice changes nothing;
* a genuinely new competition is imported whole;
* a competition that gains results *after* it was first harvested is picked up,
  which the existing harvester alone cannot do;
* a competition that is not finished stays retryable rather than being marked
  done;
* World Archery's placeholder competitor never becomes an athlete or a match;
* one competition failing does not stop the run, and is retried next time.

Every test drives `Superstar` with ``use_database=False``. Without it a run
loads what it harvested, and these fixtures land in the production archive -
which is exactly what happened the first time this file was run.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from international_superstar.runner import Superstar
from international_superstar.state import (
    CURRENT, INCOMPLETE, NEW, UNLOADED, assess,
)
from scrapers.worldarchery.api import Competition
from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import (
    ARROWS, CATEGORIES, MATCHES, QUALIFICATION, RANKING, STAGE_RESULTS,
)

TODAY = date(2026, 8, 23)
RECENT = (TODAY - timedelta(days=10)).isoformat()
OLD = "2017-05-01"


def _competition(identifier=901, start=RECENT, name="Test Cup"):
    return Competition(id=identifier, name=name, start=start, place="Pune",
                       country="India", categories=("RM", "BM"),
                       level="World Cup", sub_level="World Cup Stage")


def _athlete(identifier="7", given="Ada", family="Archer", noc="IND"):
    return {"Id": identifier, "GName": given, "FName": family, "NOC": noc}


def _standings(*athletes):
    return {"GoldHeader": "10+X", "XnineHeader": "X", "Results": [
        {"Rnk": n, "Score": 680 - n, "Gold": 30, "Xnine": 12, "Athlete": a}
        for n, a in enumerate(athletes, start=1)]}


def _match(winner=_athlete(), loser=None, phase=0):
    loser = loser or _athlete("8", "Bo", "Bowman", "KOR")
    return {
        "Phase": phase, "Cat": "RM", "MatchMode": 1,
        "NumEnds": 5, "NumArrowsEnd": 3,
        "Competitor1": {"MatchNo": 0, "QualRank": 1, "Arr": "9,10,9",
                        "SP": "28", "Score": 6, "ArrTB": "", "TB": "",
                        "Bye": False, "Irm": "", "WinLose": True,
                        "Athlete": winner},
        "Competitor2": {"MatchNo": 1, "QualRank": 2, "Arr": "8,8,X",
                        "SP": "26", "Score": 0, "ArrTB": "", "TB": "",
                        "Bye": False, "Irm": "", "WinLose": False,
                        "Athlete": loser},
    }


def _bye_match():
    """A seed advancing against the empty-slot placeholder."""
    return {
        "Phase": 24, "Cat": "RM", "MatchMode": 1, "NumEnds": 5, "NumArrowsEnd": 3,
        "Competitor1": {"MatchNo": 64, "QualRank": 1, "Arr": "", "SP": "",
                        "Score": 0, "ArrTB": "", "TB": "", "Bye": False,
                        "Irm": "", "WinLose": True, "Athlete": _athlete()},
        "Competitor2": {"MatchNo": 65, "QualRank": 0, "Arr": "", "SP": "",
                        "Score": 0, "ArrTB": "", "TB": "", "Bye": False,
                        "Irm": "", "WinLose": False,
                        "Athlete": {"Id": "0", "FName": None, "GName": None,
                                    "NOC": None}},
    }


class StubApi:
    """A World Archery that can be told what it has published so far."""

    def __init__(self, competitions=None, *, matches=None, ranking=None,
                 standings=None, fail_on=None):
        self.competitions = competitions or [_competition()]
        self._matches = matches if matches is not None else [_match()]
        self._ranking = ranking if ranking is not None else [
            {"Rnk": 1, "Athlete": _athlete()}]
        self._standings = (standings if standings is not None
                           else _standings(_athlete()))
        self.fail_on = fail_on or set()
        self.calls = 0

    def catalogue(self):
        return list(self.competitions)

    def categories(self, competition_id):
        self.calls += 1
        return [{"Code": "RM"}]

    def qualification_block(self, competition_id, category):
        self.calls += 1
        if competition_id in self.fail_on:
            raise ConnectionError("World Archery is unreachable")
        return self._standings

    def matches(self, competition_id, category):
        self.calls += 1
        return self._matches

    def ranking(self, competition_id, category):
        self.calls += 1
        return self._ranking

    def arrows(self, competition_id, category, athlete_id):
        self.calls += 1
        return [{"Distance": 1, "Score": 340, "Ends": [
            {"End": 1, "Arrows": ["X", "10", "9"], "Sum": 29, "Total": 29}]}]


@pytest.fixture()
def cache(tmp_path):
    with ResponseCache(tmp_path / "wa.sqlite") as store:
        yield store


def _seed(cache, competition, *, standings=None, matches=None, ranking=None,
          mark_done=True, arrows_for=()):
    """Put a competition in the cache as an earlier run would have left it."""
    cache.put(CATEGORIES, competition.id, [{"Code": "RM"}])
    cache.put(QUALIFICATION, competition.id,
              standings if standings is not None else _standings(_athlete()),
              cat_code="RM")
    cache.put(MATCHES, competition.id,
              matches if matches is not None else [_match()], cat_code="RM")
    cache.put(RANKING, competition.id,
              ranking if ranking is not None else [{"Rnk": 1, "Athlete": _athlete()}],
              cat_code="RM")
    for athlete_id in arrows_for:
        cache.put(ARROWS, competition.id, [{"Distance": 1, "Score": 340}],
                  cat_code="RM", athlete_id=athlete_id)
    if mark_done:
        cache.mark_done(competition.id, STAGE_RESULTS)


# ---------------------------------------------------------------------------
# 1. An existing, complete competition is left alone
# ---------------------------------------------------------------------------


class TestAlreadyCurrent:
    def test_a_complete_loaded_competition_needs_nothing(self, cache):
        competition = _competition()
        _seed(cache, competition, arrows_for=("7",))
        plan = assess(competition, cache, {competition.id: 1}, today=TODAY)

        assert plan.state == CURRENT
        assert not plan.needs_work

    def test_harvested_but_not_loaded_is_caught(self, cache):
        competition = _competition()
        _seed(cache, competition, arrows_for=("7",))
        plan = assess(competition, cache, {}, today=TODAY)   # nothing in Postgres

        assert plan.state == UNLOADED
        assert plan.needs_load
        assert not plan.needs_results          # the harvest is already done


# ---------------------------------------------------------------------------
# 2. A new competition
# ---------------------------------------------------------------------------


class TestNewCompetition:
    def test_an_unseen_competition_needs_the_results_stage(self, cache):
        plan = assess(_competition(), cache, {}, today=TODAY)

        assert plan.state == NEW
        assert plan.needs_results and plan.needs_load
        assert "never harvested" in plan.why()

    def test_a_competition_with_no_eligible_categories_is_never_work(self, cache):
        """Para and barebow events ride the same feed and are correctly empty."""
        para = Competition(id=902, name="Para Championships", start=RECENT,
                           place="X", country="Y", categories=("RMO", "MW1"),
                           level="", sub_level="")
        plan = assess(para, cache, {}, today=TODAY)

        assert plan.state == CURRENT
        assert not plan.needs_work

    def test_harvesting_it_stores_every_content_type(self, cache):
        api = StubApi()
        Superstar(cache, api=api, use_database=False).run(refresh=False, skip_scorecards=False)

        for content in (QUALIFICATION, MATCHES, RANKING):
            assert cache.has(content, 901, "RM")
        assert cache.has(ARROWS, 901, "RM", "7")
        assert cache.is_done(901, STAGE_RESULTS)


# ---------------------------------------------------------------------------
# 3. Results published after the first harvest — the whole point
# ---------------------------------------------------------------------------


class TestProgressivePublication:
    def test_an_empty_bracket_on_a_recent_competition_is_rechecked(self, cache):
        """Harvested on finals morning: qualification only, brackets to come."""
        competition = _competition(start=RECENT)
        _seed(cache, competition, matches=[], ranking=[], arrows_for=("7",))

        plan = assess(competition, cache, {competition.id: 1}, today=TODAY)

        assert plan.state == INCOMPLETE
        assert plan.needs_results
        assert "empty" in plan.why()

    def test_an_empty_bracket_on_an_old_competition_is_the_answer(self, cache):
        """Dozens of competitions genuinely ran no bracket. Do not re-ask forever."""
        competition = _competition(identifier=903, start=OLD)
        _seed(cache, competition, matches=[], ranking=[], arrows_for=("7",))

        plan = assess(competition, cache, {competition.id: 1}, today=TODAY)

        assert plan.state == CURRENT
        assert not plan.needs_results

    def test_force_recheck_overrides_the_age_rule(self, cache):
        competition = _competition(identifier=903, start=OLD)
        _seed(cache, competition, matches=[], ranking=[], arrows_for=("7",))

        plan = assess(competition, cache, {competition.id: 1}, today=TODAY,
                      force_recheck=True)

        assert plan.needs_results

    def test_the_newly_published_bracket_is_actually_fetched(self, cache):
        """The existing harvester alone cannot do this: `has` is already true."""
        competition = _competition(start=RECENT)
        _seed(cache, competition, matches=[], ranking=[], arrows_for=("7",))
        assert cache.get(MATCHES, competition.id, "RM") == []

        api = StubApi(competitions=[competition])          # now publishing
        Superstar(cache, api=api, use_database=False).run(refresh=False)

        stored = cache.get(MATCHES, competition.id, "RM")
        assert stored and stored[0]["Cat"] == "RM"


# ---------------------------------------------------------------------------
# 4. Incomplete competitions stay retryable
# ---------------------------------------------------------------------------


class TestRetryable:
    def test_missing_scorecards_are_counted_exactly(self, cache):
        competition = _competition()
        _seed(cache, competition,
              standings=_standings(_athlete("7"), _athlete("8", "Bo", "Bowman")),
              arrows_for=("7",))                    # 8's card never fetched

        plan = assess(competition, cache, {competition.id: 1}, today=TODAY)

        assert plan.needs_scorecards
        assert plan.scorecards_pending == 1

    def test_skip_scorecards_leaves_them_outstanding(self, cache):
        competition = _competition()
        api = StubApi(competitions=[competition])
        superstar = Superstar(cache, api=api, use_database=False)
        superstar.run(refresh=False, skip_scorecards=True)

        assert not cache.has(ARROWS, competition.id, "RM", "7")
        plan = assess(competition, cache, {competition.id: 1}, today=TODAY)
        assert plan.needs_scorecards          # still there for the next run


# ---------------------------------------------------------------------------
# 5. The placeholder competitor
# ---------------------------------------------------------------------------


class TestPlaceholder:
    def test_a_bye_never_becomes_an_athlete_or_a_contest(self, cache):
        from scrapers.worldarchery import build

        competition = _competition()
        api = StubApi(competitions=[competition], matches=[_match(), _bye_match()])
        Superstar(cache, api=api, use_database=False).run(refresh=False)

        meta = build._meta(cache)
        profiles = [dict(zip(build.PROFILE_COLUMNS, r))
                    for r in build._profile_rows(cache, meta)]
        matches = [dict(zip(build.ELIM_COLUMNS, r))
                   for r in build._elimination_rows(cache, meta)]
        arrows = [dict(zip(build.ELIM_ARROW_COLUMNS, r))
                  for r in build._arrow_rows(cache, meta)]

        assert "0" not in {p["wa_athlete_id"] for p in profiles}
        assert "0" not in {a["wa_athlete_id"] for a in arrows}
        bye = [m for m in matches if m["bye"] == "Yes"]
        assert len(bye) == 1
        assert bye[0]["wa-id2"] is None and bye[0]["archer2"] is None


# ---------------------------------------------------------------------------
# 6. Failure isolation
# ---------------------------------------------------------------------------


class TestFailureHandling:
    def test_one_failure_does_not_stop_the_others(self, cache):
        good_a = _competition(901, name="Good A")
        bad = _competition(902, name="Bad")
        good_b = _competition(903, name="Good B")
        api = StubApi(competitions=[good_a, bad, good_b], fail_on={902})

        report = Superstar(cache, api=api, use_database=False).run(refresh=False)

        assert set(report.processed) == {901, 903}
        assert [f[0] for f in report.failed] == [902]
        assert not report.succeeded

    def test_a_failed_competition_is_not_marked_done_and_retries(self, cache):
        bad = _competition(902, name="Bad")
        api = StubApi(competitions=[bad], fail_on={902})
        Superstar(cache, api=api, use_database=False).run(refresh=False)

        assert not cache.is_done(902, STAGE_RESULTS)

        healed = StubApi(competitions=[bad])          # World Archery is back
        report = Superstar(cache, api=healed, use_database=False).run(refresh=False)

        assert report.processed == [902]
        assert report.succeeded
        assert cache.is_done(902, STAGE_RESULTS)


# ---------------------------------------------------------------------------
# 7. Idempotency
# ---------------------------------------------------------------------------


class TestIdempotent:
    def test_a_second_run_makes_no_requests(self, cache):
        api = StubApi()
        superstar = Superstar(cache, api=api, use_database=False)
        superstar.run(refresh=False)
        after_first = api.calls

        report = superstar.run(refresh=False)

        assert api.calls == after_first, "a settled archive must not be re-fetched"
        assert report.results_calls == 0
        assert report.scorecard_calls == 0

    def test_a_second_run_reports_nothing_outstanding(self, cache):
        api = StubApi()
        superstar = Superstar(cache, api=api, use_database=False)
        superstar.run(refresh=False)

        report = superstar.run(refresh=False, dry_run=True)
        # `needs_load` still depends on Postgres, which these tests do not use;
        # what must be true is that no harvesting is outstanding.
        assert all(not p.needs_results and not p.needs_scorecards
                   for p in report.plans)

    def test_building_twice_yields_identical_rows(self, cache):
        from scrapers.worldarchery import build

        api = StubApi()
        Superstar(cache, api=api, use_database=False).run(refresh=False)
        meta = build._meta(cache)
        first = list(build._elimination_rows(cache, meta))

        Superstar(cache, api=api, use_database=False).run(refresh=False)
        second = list(build._elimination_rows(cache, meta))

        assert first == second


# ---------------------------------------------------------------------------
# The dry run
# ---------------------------------------------------------------------------


class TestDryRun:
    def test_dry_run_writes_nothing_to_the_cache(self, cache):
        api = StubApi()
        report = Superstar(cache, api=api, use_database=False).run(refresh=False, dry_run=True)

        assert report.dry_run
        assert not cache.has(QUALIFICATION, 901, "RM")
        assert not cache.is_done(901, STAGE_RESULTS)
        assert report.by_state(NEW)

    def test_dry_run_still_says_what_it_would_do(self, cache):
        report = Superstar(cache, api=StubApi(), use_database=False).run(refresh=False, dry_run=True)

        plan = report.by_state(NEW)[0]
        assert plan.needs_results and plan.needs_load


class TestProductionIsolation:
    """A test run must not be able to reach the production archive.

    This file wrote "Test Cup", "Bad" and "Good B" into `wa_competitions` the
    first time it ran, with three events and ten result rows behind them,
    because `Superstar.run` loads what it harvests and there was no way to say
    "not this time". They were removed by hand and the switch below exists so it
    cannot happen again.
    """

    def test_database_access_is_refusable(self, cache):
        superstar = Superstar(cache, api=StubApi(), use_database=False)

        assert superstar._loaded_events() == {}
        assert superstar._table_counts() == {}

    def test_a_run_without_a_database_still_harvests(self, cache):
        api = StubApi()
        report = Superstar(cache, api=api, use_database=False).run(refresh=False)

        assert report.processed == [901]
        assert cache.has(QUALIFICATION, 901, "RM")
        assert report.before == {} and report.after == {}


class _Tty:
    """A stdin that claims to be a terminal and hands back scripted replies."""

    def __init__(self, *replies):
        self.replies = list(replies)

    def isatty(self):
        return True


class _NotATty:
    def isatty(self):
        return False


class TestAskingAboutIdentity:
    """A new Indian archer nobody can identify becomes a question, not a guess.

    The rules that matter are about *when* it asks. A prompt in a dry run would
    write a decision the run promised not to make; a prompt with no terminal
    reads EOF and hangs at the end of a long harvest.
    """

    def test_it_does_not_prompt_without_a_terminal(self, monkeypatch, tmp_path):
        import international_superstar.identity as identity

        asked = []
        monkeypatch.setattr("builtins.input",
                            lambda *_: asked.append(1) or "")
        monkeypatch.setattr(identity, "resolve", lambda conn: identity.Resolution(
            matched=[], unsettled=[identity.Unsettled("99", "Rahul", "13 candidates", [])],
            declined=0, total=1))
        monkeypatch.setattr(identity, "write_links", lambda conn, m: (0, 0))

        outcome = identity.settle_identities(None, ask=True, stream=_NotATty())

        assert not asked, "must not prompt when stdin is not a terminal"
        assert outcome.prompted is False
        assert len(outcome.outstanding) == 1

    def test_ask_can_be_refused_outright(self, monkeypatch):
        import international_superstar.identity as identity

        asked = []
        monkeypatch.setattr("builtins.input", lambda *_: asked.append(1) or "")
        monkeypatch.setattr(identity, "resolve", lambda conn: identity.Resolution(
            matched=[], unsettled=[identity.Unsettled("99", "Rahul", "13", [])],
            declined=0, total=1))
        monkeypatch.setattr(identity, "write_links", lambda conn, m: (0, 0))

        outcome = identity.settle_identities(None, ask=False, stream=_Tty())

        assert not asked
        assert outcome.prompted is False

    def test_a_dry_run_never_reaches_the_identity_pass(self, cache):
        api = StubApi()
        report = Superstar(cache, api=api, use_database=False).run(
            refresh=False, dry_run=True)

        assert report.identity is None

    def test_an_answer_becomes_a_recorded_decision(self, monkeypatch, tmp_path):
        """Recorded, so the same archer is never asked about twice."""
        import international_superstar.identity as identity

        decisions = tmp_path / "decisions.csv"
        monkeypatch.setattr(identity, "DECISIONS_FILE", decisions)
        identity._record([("99", "Rahul", "AAI-3508", "confirmed: test")])

        import csv
        rows = list(csv.reader(decisions.open(encoding="utf-8")))
        assert rows[0] == ["wa_athlete_id", "wa_name", "aai_id", "note"]
        assert rows[1][:3] == ["99", "Rahul", "AAI-3508"]

    def test_declining_is_recorded_as_an_answer_too(self, monkeypatch, tmp_path):
        import international_superstar.identity as identity

        decisions = tmp_path / "decisions.csv"
        monkeypatch.setattr(identity, "DECISIONS_FILE", decisions)
        identity._record([("99", "Rahul", "none", "confirmed: not on the roster")])

        import csv
        rows = list(csv.reader(decisions.open(encoding="utf-8")))
        assert rows[1][2] == "none"

    def test_a_typed_number_is_normalised(self):
        import international_superstar.identity as identity

        assert identity._as_aai("5502") == "AAI-5502"
        assert identity._as_aai("AAI-5502") == "AAI-5502"
        assert identity._as_aai("aai 5502") == "AAI-5502"
        assert identity._as_aai("not a number") is None


class TestStatusFlag:
    """`--status` answers from the cache; `--dry-run` re-reads the feed.

    Both write nothing, and that is why the distinction is worth having: the
    dry run spends minutes fetching a competition list to answer a question the
    cache can already answer in two seconds.
    """

    def test_the_flag_exists(self, capsys):
        import international_superstar.__main__ as cli
        with pytest.raises(SystemExit):
            cli.main(["--help"])
        assert "--status" in capsys.readouterr().out

    def test_status_implies_a_dry_run_and_skips_the_refresh(self):
        """Neither may be forgotten: one keeps it read-only, one keeps it fast."""
        import inspect
        import international_superstar.__main__ as cli
        source = inspect.getsource(cli.main)
        assert "args.dry_run or args.status" in source
        assert "args.no_refresh or args.status" in source

    def test_status_reports_the_archive_size(self):
        import inspect
        import international_superstar.__main__ as cli
        assert "table_counts()" in inspect.getsource(cli.main)

    def test_table_counts_is_public_because_the_cli_calls_it(self):
        from international_superstar.runner import Superstar
        assert callable(Superstar.table_counts)
