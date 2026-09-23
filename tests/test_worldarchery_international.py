"""Tests for the international harvest: rounds, cache and the built outputs.

Everything runs offline against a stub API and a temporary cache. The three
things pinned here are the ones that would fail silently in production:

* the round a match belongs to, which the feed spells two different ways
  depending on the year;
* the cache's ability to tell "fetched, and empty" from "never fetched", which
  is the whole basis of resuming a hundred-thousand-request run;
* which of two different numbers ``score`` holds, since a recurve 6 and a
  compound 145 share a column.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook

import scrapers.worldarchery.build as build
from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import (
    ARROWS, CATALOGUE, MATCHES, QUALIFICATION, RANKING, Harvester,
)
from scrapers.worldarchery.rounds import round_for


# ---------------------------------------------------------------------------
# Rounds
# ---------------------------------------------------------------------------


class TestRoundNaming:
    """The count names the round; the phase only breaks the one-match tie."""

    @pytest.mark.parametrize("phase, matches, expected", [
        (0, 1, "Final"),
        (1, 1, "3rd-4th"),
        (2, 2, "Semi"),
        (4, 4, "Quarter"),
        (8, 8, "R16"),
        (16, 16, "R32"),
        (48, 64, "R128"),
    ])
    def test_standard_bracket(self, phase, matches, expected):
        assert round_for(phase, matches) == expected

    def test_round_of_64_is_spelled_two_ways_and_means_one_thing(self):
        """Rio 2016 calls it phase 32; everything since calls it phase 24."""
        assert round_for(32, 32) == "R64"   # Rio 2016
        assert round_for(24, 32) == "R64"   # every competition since

    def test_gold_and_bronze_are_separated_by_phase_not_count(self):
        assert round_for(0, 1) != round_for(1, 1)

    def test_short_round_still_lands_right(self):
        """Byes leave a round under its nominal size; it still lands right."""
        assert round_for(8, 7) == "R16"

    def test_a_small_field_runs_every_round_at_the_same_size(self):
        """The World Games shoot two matches in every phase.

        Naming rounds by how many matches they hold calls all five of these
        "Semi", and the bracket then says an archer played five semi-finals.
        """
        assert round_for(2, 2) == "Semi"
        assert round_for(4, 2) == "Quarter"
        assert round_for(8, 2) == "R16"
        assert round_for(16, 2) == "R32"
        assert round_for(32, 2) == "R64"

    def test_unplaceable_match_is_recorded_not_guessed(self):
        assert round_for(None, 5) == "Lower bracket"


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


class TestResponseCache:
    def test_empty_result_is_remembered_as_fetched(self, tmp_path):
        """"Fetched and empty" must not look like "never fetched".

        Without this every competition with no matches is re-fetched on every
        run, forever.
        """
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            cache.put(MATCHES, 42, [], cat_code="RM")
            assert cache.get(MATCHES, 42, "RM") == []
            assert cache.has(MATCHES, 42, "RM") is True
            assert cache.has(MATCHES, 42, "RW") is False
            assert cache.get(MATCHES, 42, "RW") is None

    def test_keys_include_athlete_so_scorecards_do_not_collide(self, tmp_path):
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            cache.put(ARROWS, 1, [{"Score": 350}], cat_code="RM", athlete_id="7")
            cache.put(ARROWS, 1, [{"Score": 300}], cat_code="RM", athlete_id="8")
            assert cache.get(ARROWS, 1, "RM", "7")[0]["Score"] == 350
            assert cache.get(ARROWS, 1, "RM", "8")[0]["Score"] == 300

    def test_progress_survives_reopening(self, tmp_path):
        path = tmp_path / "c.sqlite"
        with ResponseCache(path) as cache:
            cache.mark_done(99, "results")
        with ResponseCache(path) as reopened:
            assert reopened.is_done(99, "results")
            assert reopened.done_competitions("results") == {99}
            assert not reopened.is_done(99, "scorecards")


# ---------------------------------------------------------------------------
# Harvest, against a stub API
# ---------------------------------------------------------------------------


class StubApi:
    """Counts calls so "did it re-fetch?" is answerable."""

    def __init__(self):
        self.calls = 0

    def catalogue(self):
        from scrapers.worldarchery.api import Competition
        return [Competition(id=1, name="Test Cup", start="2020-05-01",
                            place="Pune", country="India",
                            categories=("RM", "BM"), level="World Cup",
                            sub_level="World Cup Stage")]

    def categories(self, competition_id):
        self.calls += 1
        return [{"Code": "RM"}]

    def qualification_block(self, competition_id, category):
        self.calls += 1
        return {"GoldHeader": "10+X", "XnineHeader": "X", "Results": [
            {"Rnk": 1, "Score": 680, "Gold": 30, "Xnine": 12,
             "Athlete": {"Id": "7", "GName": "Ada", "FName": "Archer", "NOC": "IND"}}]}

    def matches(self, competition_id, category):
        self.calls += 1
        return [_match()]

    def ranking(self, competition_id, category):
        self.calls += 1
        return [{"Rnk": 1, "Athlete": {"Id": "7", "GName": "Ada",
                                       "FName": "Archer", "NOC": "IND"}}]

    def arrows(self, competition_id, category, athlete_id):
        self.calls += 1
        return [
            {"Distance": 1, "Score": 340, "Ends": [
                {"End": 1, "Arrows": ["X", "10", "9"], "Sum": 29, "Total": 29},
                {"End": 2, "Arrows": ["9", "M", "9*"], "Sum": 18, "Total": 47}]},
            {"Distance": 2, "Score": 340, "Ends": [
                {"End": 1, "Arrows": ["10", "10", "10"], "Sum": 30, "Total": 30}]},
        ]


def _match():
    return {
        "Phase": 0, "Cat": "RM", "MatchMode": 1,
        "NumEnds": 5, "NumArrowsEnd": 3, "NumArrowsTB": 1,
        "Competitor1": {
            "MatchNo": 0, "QualRank": 1, "Arr": "9,10,9,9,9,8",
            "SP": "28|26", "Score": 6, "ArrTB": "", "TB": "",
            "Bye": False, "Irm": "", "WinLose": True,
            "Athlete": {"Id": "7", "GName": "Ada", "FName": "Archer", "NOC": "IND"}},
        "Competitor2": {
            "MatchNo": 1, "QualRank": 2, "Arr": "8,8,X,9,M,9*",
            "SP": "26|18", "Score": 0, "ArrTB": "", "TB": "",
            "Bye": False, "Irm": "", "WinLose": False,
            "Athlete": {"Id": "8", "GName": "Bo", "FName": "Bowman", "NOC": "KOR"}},
    }


class TestHarvest:
    def test_out_of_scope_categories_are_never_fetched(self, tmp_path):
        """Barebow rides in the same feed and must not be harvested."""
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=api)
            harvester.run(stage="results")
            assert cache.has(QUALIFICATION, 1, "RM")
            assert not cache.has(QUALIFICATION, 1, "BM")

    def test_second_run_fetches_nothing(self, tmp_path):
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            Harvester(cache, api=api).run(stage="results")
            after_first = api.calls
            Harvester(cache, api=api).run(stage="results")
            assert api.calls == after_first

    def test_arrows_stage_reads_athletes_from_the_cache(self, tmp_path):
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=api)
            harvester.run(stage="results")
            harvester.run(stage="scorecards")
            assert cache.has(ARROWS, 1, "RM", "7")

    def test_catalogue_is_cached(self, tmp_path):
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=api)
            harvester.catalogue(since=__import__("datetime").date(2016, 8, 5))
            assert cache.get(CATALOGUE, 0) is not None


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------


@pytest.fixture()
def built(tmp_path):
    """Rows exactly as the loader consumes them.

    These used to be read back out of spreadsheets. There are no spreadsheets
    now - the generators feed Postgres directly - so the tests read the
    generators, which is both closer to what runs and free of a CSV round trip
    that turned every value into a string.
    """
    with ResponseCache(tmp_path / "c.sqlite") as cache:
        harvester = Harvester(cache, api=StubApi())
        harvester.run(stage="results")
        harvester.run(stage="scorecards")
        meta = build._meta(cache)

        def rows(columns, generator):
            return [dict(zip(columns, row)) for row in generator]

        return {
            "qualification": rows(build.QUAL_COLUMNS,
                                  build._qualification_rows(cache, meta)),
            "matches": rows(build.ELIM_COLUMNS,
                            build._elimination_rows(cache, meta)),
            "ranking": rows(build.RANK_COLUMNS,
                            build._ranking_rows(cache, meta)),
            "profile": rows(build.PROFILE_COLUMNS,
                            build._profile_rows(cache, meta)),
            "match_arrows": rows(build.ELIM_ARROW_COLUMNS,
                                 build._arrow_rows(cache, meta)),
            "qual_arrows": rows(build.QUAL_ARROW_COLUMNS,
                                build._qualification_arrow_rows(cache, meta)),
        }


class TestGeneratedRows:
    def test_qualification_carries_halves_from_the_scorecard(self, built):
        row = built["qualification"][0]
        assert (row["Score 1"], row["Score 2"]) == (340, 340)
        assert row["Total"] == 680
        assert row["Gold Header"] == "10+X"

    def test_match_records_which_kind_of_score_it_holds(self, built):
        """A recurve 6 and a compound 145 share one column."""
        row = built["matches"][0]
        assert row["Match Mode"] == "Set"
        assert (row["score 1"], row["score 2"]) == (6, 0)
        assert row["winner"] == "Ada Archer"
        assert row["Round"] == "Final"

    def test_ranking_names_the_medal(self, built):
        row = built["ranking"][0]
        assert row["Position"] == 1
        assert row["Medal"] == "Gold"

    def test_every_arrow_of_every_set_is_a_row(self, built):
        rows = built["match_arrows"]
        # Two competitors, six arrows each.
        assert len(rows) == 12
        first = rows[0]
        assert (first["Set No"], first["Arrow No"], first["Arrow"]) == (1, 1, "9")
        assert first["Set Total"] == 28
        assert {r["Name"] for r in rows} == {"Ada Archer", "Bo Bowman"}

    def test_marked_and_special_faces_still_score(self, built):
        """X is ten, M is zero, and a shoot-off mark does not cost the score."""
        values = {r["Arrow"]: r["Arrow Value"] for r in built["match_arrows"]}
        assert values["X"] == 10
        assert values["M"] == 0
        assert values["9*"] == 9

    def test_match_key_links_arrows_to_their_match(self, built):
        """The arrows have no database id to join on, so they carry this."""
        keys = {r["Match Key"] for r in built["matches"]}
        assert keys and keys == {r["Match Key"] for r in built["match_arrows"]}

    def test_profile_summarises_the_archer(self, built):
        profile = {r["Name"]: r for r in built["profile"]}
        ada = profile["Ada Archer"]
        assert ada["NOC"] == "IND"
        assert ada["Gold"] == 1
        assert ada["Matches"] == 1
        assert ada["Matches Won"] == 1


class TestQualificationArrows:
    """The scorecard's arrows, not just its per-distance totals.

    World Archery publishes the whole qualification round arrow by arrow. Taking
    only the distance ``Score`` off it - which is all the halves need - throws
    away 72 arrows per archer.
    """

    def test_every_arrow_of_every_end_is_a_row(self, built):
        rows = built["qual_arrows"]
        # Two distances: 2 ends of 3, then 1 end of 3.
        assert len(rows) == 9
        assert {r["Distance No"] for r in rows} == {1, 2}

    def test_end_total_and_running_total_are_both_kept(self, built):
        second = [r for r in built["qual_arrows"]
                  if r["Distance No"] == 1 and r["End No"] == 2]
        assert second[0]["End Total"] == 18
        assert second[0]["Running Total"] == 47

    def test_special_faces_score_here_too(self, built):
        values = {r["Arrow"]: r["Arrow Value"] for r in built["qual_arrows"]}
        assert (values["X"], values["M"], values["9*"]) == (10, 0, 9)


class TestScorecardStageOrdering:
    """A competition must not be marked done for work that did not happen.

    The arrows stage reads its athlete list from the cached qualification. Run
    it against a competition whose qualification has not been harvested and
    there is nothing to fetch - but marking it done anyway means no later run
    ever fetches those scorecards. The competitions it would silently skip are
    exactly the ones still being harvested when the stage started.
    """

    def test_competition_without_qualification_is_not_marked_done(self, tmp_path):
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=api)
            summary = harvester.run(stage="scorecards")   # no results stage first

            assert not cache.is_done(1, "scorecards")
            assert summary.incomplete == 1
            assert summary.competitions_done == 0

    def test_it_is_picked_up_once_qualification_exists(self, tmp_path):
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=api)
            harvester.run(stage="scorecards")             # too early, defers
            harvester.run(stage="results")            # now the standings exist
            harvester.run(stage="scorecards")             # and this can finish

            assert cache.is_done(1, "scorecards")
            assert cache.has(ARROWS, 1, "RM", "7")


class TestEmptyQualificationIsAnAnswer:
    """A category can publish brackets and no qualification standings.

    42 of them do in this archive. An empty block is a finished answer, not a
    missing one - testing the truthiness of the cached payload instead of
    asking whether it was fetched defers those competitions on every run and
    never completes them.
    """

    class NoStandings(StubApi):
        def qualification_block(self, competition_id, category):
            self.calls += 1
            return {"GoldHeader": "10+X", "XnineHeader": "X", "Results": []}

    def test_competition_completes_with_no_standings(self, tmp_path):
        api = self.NoStandings()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=api)
            harvester.run(stage="results")
            summary = harvester.run(stage="scorecards")

            assert cache.is_done(1, "scorecards")
            assert summary.incomplete == 0

    def test_a_genuinely_unfetched_category_still_defers(self, tmp_path):
        """The distinction must survive: absent is still absent."""
        api = StubApi()
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            summary = Harvester(cache, api=api).run(stage="scorecards")
            assert not cache.is_done(1, "scorecards")
            assert summary.incomplete == 1


class TestStageRename:
    """Renaming a stage must not throw away what it already finished.

    The scorecard stage had 79 competitions behind it - roughly twelve thousand
    requests - when it was renamed from "arrows". Losing that record would have
    re-fetched every one of them.
    """

    def test_progress_carries_across_the_rename(self, tmp_path):
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            cache.mark_done(7, "arrows")
            cache.mark_done(8, "arrows")
            moved = cache.rename_stage("arrows", "scorecards")

            assert moved == 2
            assert cache.done_competitions("scorecards") == {7, 8}
            assert cache.done_competitions("arrows") == set()

    def test_rename_is_idempotent(self, tmp_path):
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            cache.mark_done(7, "arrows")
            cache.rename_stage("arrows", "scorecards")
            cache.rename_stage("arrows", "scorecards")
            assert cache.done_competitions("scorecards") == {7}

    def test_a_competition_done_under_both_names_survives_once(self, tmp_path):
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            cache.mark_done(7, "arrows")
            cache.mark_done(7, "scorecards")
            cache.rename_stage("arrows", "scorecards")
            assert cache.done_competitions("scorecards") == {7}
            assert cache.done_competitions("arrows") == set()

    def test_harvester_migrates_on_open(self, tmp_path):
        path = tmp_path / "c.sqlite"
        with ResponseCache(path) as cache:
            cache.mark_done(7, "arrows")
        with ResponseCache(path) as cache:
            Harvester(cache, api=StubApi())
            assert cache.done_competitions("scorecards") == {7}


def _bye_match():
    """A seed advancing against World Archery's empty-slot placeholder."""
    return {
        "Phase": 24, "Cat": "RM", "MatchMode": 1,
        "NumEnds": 5, "NumArrowsEnd": 3,
        "Competitor1": {
            "MatchNo": 64, "QualRank": 1, "Arr": "", "SP": "", "Score": 0,
            "ArrTB": "", "TB": "", "Bye": False, "Irm": "", "WinLose": True,
            "Athlete": {"Id": "7", "GName": "Ada", "FName": "Archer", "NOC": "IND"}},
        "Competitor2": {
            "MatchNo": 65, "QualRank": 0, "Arr": "", "SP": "", "Score": 0,
            "ArrTB": "", "TB": "", "Bye": False, "Irm": "", "WinLose": False,
            "Athlete": {"Id": "0", "FName": None, "GName": None, "NOC": None}},
    }


class TestEmptyBracketSlot:
    """Athlete id "0" is an empty slot, not an archer.

    31% of matches in this archive have one, and the feed's own ``Bye`` flag
    reads false on every single one - so trusting the flag records a third of
    the bracket as contests that were never shot, against a nameless opponent
    who loses them all.
    """

    class WithBye(StubApi):
        def matches(self, competition_id, category):
            self.calls += 1
            return [_match(), _bye_match()]

    @pytest.fixture()
    def rows(self, tmp_path):
        with ResponseCache(tmp_path / "c.sqlite") as cache:
            harvester = Harvester(cache, api=self.WithBye())
            harvester.run(stage="results")
            harvester.run(stage="scorecards")
            meta = build._meta(cache)
            return {
                "matches": [dict(zip(build.ELIM_COLUMNS, r))
                            for r in build._elimination_rows(cache, meta)],
                "arrows": [dict(zip(build.ELIM_ARROW_COLUMNS, r))
                           for r in build._arrow_rows(cache, meta)],
                "profile": [dict(zip(build.PROFILE_COLUMNS, r))
                            for r in build._profile_rows(cache, meta)],
            }

    def test_bye_is_flagged_despite_the_feed_flag_saying_otherwise(self, rows):
        bye = [m for m in rows["matches"] if m["Round"] == "R64"][0]
        assert bye["bye"] == "Yes"

    def test_the_empty_slot_gets_no_identity(self, rows):
        bye = [m for m in rows["matches"] if m["Round"] == "R64"][0]
        assert bye["wa-id2"] is None
        assert bye["archer2"] is None
        assert bye["noc2"] is None

    def test_the_real_archer_keeps_theirs(self, rows):
        bye = [m for m in rows["matches"] if m["Round"] == "R64"][0]
        assert bye["wa-id1"] == "7"
        assert bye["archer1"] == "Ada Archer"

    def test_the_empty_slot_never_becomes_an_athlete(self, rows):
        assert "0" not in {p["wa_athlete_id"] for p in rows["profile"]}

    def test_a_bye_is_not_counted_as_a_match_played(self, rows):
        ada = [p for p in rows["profile"] if p["wa_athlete_id"] == "7"][0]
        assert ada["Matches"] == 1   # the real match, not the bye

    def test_no_arrows_are_attributed_to_the_empty_slot(self, rows):
        assert "0" not in {a["wa_athlete_id"] for a in rows["arrows"]}


class TestOversizedRound:
    """A round cannot hold more matches than its name allows.

    The World Games run ten matches under phase 2. Trusting the phase there
    labelled a whole non-standard bracket as semi-finals - and a semi-final
    round has two matches, never ten. Short rounds still trust the phase,
    because byes and withdrawals genuinely shrink a round.
    """

    def test_a_round_too_large_for_its_phase_is_not_named(self):
        assert round_for(2, 10) == "Lower bracket"
        assert round_for(4, 6) == "Lower bracket"

    def test_a_round_short_of_its_size_still_trusts_the_phase(self):
        assert round_for(8, 7) == "R16"
        assert round_for(16, 15) == "R32"

    def test_exact_sizes_are_unaffected(self):
        assert round_for(2, 2) == "Semi"
        assert round_for(4, 4) == "Quarter"


class TestNationalResetLeavesInternationalAlone:
    """A reload of the national masters must not empty the international tables.

    `reset_database.py` truncates with ``cascade`` before every ``--refresh``.
    While `wa_athletes.athlete_id` was a foreign key to `athletes`, truncating
    the roster cascaded into the whole international schema: one routine
    refresh deleted 1.06 million elimination arrows, 2.1 million qualification
    arrows and every international result, and the load that followed reported
    success because it had never been asked to load them.

    Two things stop it now, and both are checked because either alone is
    insufficient: the tables are excluded from the reset, and the key the
    cascade travelled along is gone.
    """

    def test_international_tables_are_excluded_from_the_reset(self):
        import reset_database

        assert reset_database._protected("wa_match_arrows")
        assert reset_database._protected("wa_athletes")
        assert reset_database._protected("schema_migrations")

    def test_national_tables_are_still_reset(self):
        import reset_database

        assert not reset_database._protected("qualification_results")
        assert not reset_database._protected("athletes")
        assert not reset_database._protected("trial_standings")

    def test_the_cascade_path_is_severed(self):
        """Excluding the tables is not enough - the cascade followed the key."""
        migration = Path("db/migrations/0014_decouple_international.sql")
        assert migration.exists()
        assert "drop constraint if exists wa_athletes_athlete_id_fkey" in \
            migration.read_text(encoding="utf-8")


class TestLinkDurability:
    """The link between the archives must survive a national reload.

    `athletes.athlete_id` is a bigserial, and the national reset empties the
    roster with ``truncate ... restart identity`` before every refresh. Identical
    input happens to reproduce identical ids, which is what makes storing only
    that id dangerous: it works until one archer is added or removed upstream,
    and then every link past that point silently points at the wrong person. The
    join still returns somebody, so nothing reports it.
    """

    def test_the_link_column_is_the_aai_number(self):
        migration = Path("db/migrations/0015_link_on_aai_id.sql")
        assert migration.exists()
        body = migration.read_text(encoding="utf-8")
        assert "add column if not exists aai_id" in body
        # The view must join on the durable identifier, not the serial.
        assert "join athletes a on a.aai_id = w.aai_id" in body

    def test_linker_writes_both_and_repairs_the_serial(self):
        source = Path("link_wa_athletes.py").read_text(encoding="utf-8")
        assert "set athlete_id = %s, aai_id = %s" in source
        assert "carry_wa_links(conn)" in source
        shared = Path("database/wa_links.py").read_text(encoding="utf-8")
        assert "where w.aai_id = a.aai_id" in shared

    def test_only_trusted_tiers_are_written(self):
        """The fuzzy tier pairs archers who merely have similar names."""
        import link_wa_athletes

        assert "contains-all-parts" in link_wa_athletes.TRUSTED
        assert "contains-all-parts-fuzzy" not in link_wa_athletes.TRUSTED
        assert link_wa_athletes.TARGET_NOC == "IND"


class TestRosterDuplicate:
    """One archer, two AAI numbers, is a defect in the register.

    The roster held Komalika Bari twice - identical name, date of birth, state,
    association and profile photograph, under AAI-5502 and AAI-7845. Loaded as
    it stood that became two athletes, and her record would split depending on
    which number a document printed.

    It takes the opposite fix to a shared id: a shared id is one number naming
    two people and is corrected on the row; this is two numbers naming one
    person, the rows are right, and the retired number is mapped instead.
    """

    def test_the_retired_number_is_recorded(self):
        from database.loader import load_roster_duplicates

        retired = load_roster_duplicates()
        assert retired.get("AAI-7845") == "AAI-5502"

    def test_a_retired_number_never_becomes_a_second_athlete(self):
        source = Path("database/loader.py").read_text(encoding="utf-8")
        # skipped when the roster is loaded ...
        assert "if aai_id.upper() in self._retired_ids:" in source
        # ... and remapped wherever a result carries it.
        assert "aai_id = self._retired_ids.get(aai_id.upper(), aai_id)" in source


class TestRecordedDecisions:
    """A person's answer is kept, including when the answer is "no"."""

    def test_declining_is_a_decision_and_is_honoured(self):
        import link_wa_athletes

        decisions = link_wa_athletes.load_decisions()
        assert decisions, "decisions file should not be empty"
        # A chosen number, and a deliberate refusal, are both recorded.
        assert decisions.get("27737") == "AAI-5502"
        assert "none" not in {str(v) for v in decisions.values()}
        assert None in decisions.values()

    def test_a_declined_athlete_is_not_asked_about_again(self):
        source = Path("link_wa_athletes.py").read_text(encoding="utf-8")
        assert "if chosen is None:" in source
        assert "declined += 1" in source


class TestIdentityPin:
    """An archer pinned to one number keeps it whatever a document prints.

    The register issued Komalika Bari two numbers. A rule written against the
    second one catches only that one - a third appearing tomorrow would split
    her record again, and nothing would notice. The pin keys on the name
    instead, so it catches a number nobody has seen yet.

    That reach is also the danger, so the override is reported whenever the row
    carried a different number: it means either a fresh duplicate in the
    register or a misprint, and both want a person's eyes.
    """

    def test_the_pin_is_recorded_and_order_insensitive(self):
        from database.loader import load_identity_pins
        from database.loader import name_key

        pins = load_identity_pins()
        # Keyed on name_key, so "Komalika Bari" and "Bari Komalika" are one key.
        assert pins.get(name_key("Komalika Bari")) == "AAI-5502"
        assert pins.get(name_key("Bari Komalika")) == "AAI-5502"

    def test_an_unknown_number_is_overridden_and_reported(self):
        source = Path("database/loader.py").read_text(encoding="utf-8")
        assert "pinned = self._pins.get(name_key(name))" in source
        assert "identity_pin_overrode_id" in source

    def test_the_override_is_reported_once_per_number_not_once_per_row(self):
        """An archer appears on dozens of rows; that is one finding, not dozens."""
        source = Path("database/loader.py").read_text(encoding="utf-8")
        assert "self._pins_reported" in source
        assert "if key not in self._pins_reported:" in source

    def test_three_mechanisms_stay_distinct(self):
        """Each fixes a different defect and none substitutes for another."""
        from database.loader import (
            load_confirmed_aliases, load_identity_pins, load_roster_duplicates,
        )

        # a spelling confirmed for an archer; a number the register retired;
        # and a name that outranks whatever number a document carries.
        assert isinstance(load_confirmed_aliases(), set)
        assert load_roster_duplicates().get("AAI-7845") == "AAI-5502"
        assert load_identity_pins()
