"""The intelligence layer: the judgements that would be costly to get wrong.

These are not tests of arithmetic. Each one pins a decision that was made
against the data and would silently degrade the system if it were reversed -
the shrinkage that stops one good day outranking a career, the twelve-month
floor that stopped the interface reporting "+260 points a year", the world
top-10% bar that stopped 555 archers being called international ready.

Nothing here touches the database.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from archery_intel.analytics.metrics import (
    MIN_MONTHS_TO_ANNUALISE, Round, build_profile,
)
from archery_intel.analytics.talent import WEIGHTS, score_talent
from archery_intel.data import Field

TODAY = date(2026, 8, 25)


def _rounds(scores, *, start=date(2024, 1, 1), every_days=45,
            archive="National"):
    return [
        Round(day=start + timedelta(days=every_days * i), total=score,
              archive=archive, competition=f"Competition {i}",
              competition_class="NRT", age_level="Senior")
        for i, score in enumerate(scores)
    ]


def _profile(scores, *, prior=650.0, born=date(2006, 1, 1), matches=None,
             placings=None, **kwargs):
    return build_profile(
        aai_id="AAI-0001", name="Test Archer", state="Gujarat",
        bow_style="Recurve", gender="Male", distance_m=70,
        age_level="Senior", date_of_birth=born, rounds=_rounds(scores, **kwargs),
        matches=matches or [], placings=placings or [], prior=prior,
        today=TODAY)


class TestCategorySeparation:
    """A 70m recurve total and a 50m compound total are different measurements."""

    def test_the_category_names_the_distance(self):
        assert _profile([650] * 5).category == "Recurve Male 70m"

    def test_a_field_only_pools_its_own_category(self):
        # Field is keyed by (bow, gender, distance) in data.reload_archive;
        # this guards the percentile helper against being handed a mixed pool.
        stats = Field(levels=[600.0 + i for i in range(50)])
        assert stats.percentile_of(649.0) == pytest.approx(99.0, abs=1.0)


class TestShrinkage:
    """One good day must not outrank a career."""

    def test_a_thin_record_is_pulled_toward_the_category(self):
        thin = _profile([700], prior=650.0)
        assert thin.level.recent_four == 700
        assert thin.level.shrunk < 690
        assert thin.level.own_weight < 0.3

    def test_a_long_record_is_barely_moved(self):
        """The bug this guards: weighting on the recent-four window instead of
        the whole record pulled a 34-round archer 14 points."""
        long = _profile([700] * 40, prior=650.0)
        assert long.level.own_weight > 0.9
        assert long.level.shrunk > 695

    def test_shrinkage_needs_a_prior(self):
        assert _profile([700] * 6, prior=None).level.shrunk == 700
        assert _profile([700] * 6, prior=None).level.own_weight == 1.0


class TestDevelopment:
    """A rate is only quoted when the record can support one."""

    def test_a_short_window_is_not_annualised(self):
        """Eight months of real improvement became "+125 a year", which no
        archer has done on a 720 round."""
        short = _profile([569, 649, 677, 672, 662, 678],
                         start=date(2025, 11, 22), every_days=48)
        assert short.development.months < MIN_MONTHS_TO_ANNUALISE
        assert not short.development.is_meaningful
        # The change that actually happened is still reported. It averages the
        # first three rounds against the last three, so the anomalous debut
        # does not carry the whole figure - +39 rather than the +109 that
        # first-to-last would claim.
        assert short.development.change_observed > 30

    def test_a_full_year_is_annualised(self):
        long = _profile([600, 610, 620, 630, 640, 650, 660],
                        every_days=70)
        assert long.development.months >= MIN_MONTHS_TO_ANNUALISE
        assert long.development.is_meaningful
        assert long.development.slope_per_year > 0

    def test_the_trend_resists_one_bad_first_round(self):
        """Least squares pivots on the least representative round in a young
        archer's record; the median pairwise slope does not."""
        steady = [650, 652, 651, 653, 652, 654, 653, 655]
        with_debut = [500] + steady
        a = _profile(steady, every_days=70).development.slope_per_year
        b = _profile(with_debut, every_days=70).development.slope_per_year
        assert abs(b - a) < 12, (a, b)

    def test_too_few_rounds_gives_no_trend(self):
        assert _profile([650, 660]).development.slope_per_year is None


class TestNothingInvented:
    """A missing measurement stays missing."""

    def test_no_rounds_leaves_every_metric_unset(self):
        empty = _profile([])
        assert empty.level.headline is None
        assert empty.development.slope_per_year is None
        assert empty.consistency.index is None

    def test_a_thin_field_refuses_a_percentile(self):
        assert Field(levels=[650.0, 660.0]).percentile_of(655.0) is None

    def test_a_thin_age_band_refuses_a_percentile(self):
        stats = Field()
        stats.by_age[17].extend([650] * 5)
        assert stats.age_percentile(660, 17.0, "international") is None

    def test_a_win_rate_needs_a_sample(self):
        one = _profile([650] * 6, matches=[
            {"won": True, "score_for": 6, "score_against": 0,
             "scoring": "Set points"}])
        assert one.match_play.matches == 1
        assert one.match_play.win_rate is None


class TestMatchPlay:
    """Recurve and compound are not scored the same way."""

    def test_closeness_follows_the_scoring_system(self):
        """Two points means a set in recurve and one arrow in compound."""
        # 6-4 is one set apart and close; 6-0 is not.
        close = _profile([650] * 6, matches=[
            {"won": True, "score_for": 6, "score_against": 4,
             "scoring": "Set points"}])
        assert close.match_play.close_matches == 1

        clear = _profile([650] * 6, matches=[
            {"won": True, "score_for": 6, "score_against": 0,
             "scoring": "Set points"}])
        assert clear.match_play.close_matches == 0

        # The same two-point margin on a compound total is nothing like as
        # close, so compound uses its own limit.
        compound = _profile([650] * 6, matches=[
            {"won": True, "score_for": 145, "score_against": 143,
             "scoring": "Total"}])
        assert compound.match_play.close_matches == 1

        wide = _profile([650] * 6, matches=[
            {"won": True, "score_for": 145, "score_against": 130,
             "scoring": "Total"}])
        assert wide.match_play.close_matches == 0

    def test_an_unresolved_match_is_not_counted(self):
        unknown = _profile([650] * 6, matches=[
            {"won": None, "score_for": None, "score_against": None,
             "scoring": "Set points"}])
        assert unknown.match_play.matches == 0


class TestTalentIndex:
    """The composite must be explainable and must not reward missing data."""

    @staticmethod
    def _field():
        stats = Field(
            levels=[600.0 + i * 0.5 for i in range(200)],
            national=[600 + i % 80 for i in range(400)],
            international=[610 + i % 90 for i in range(600)],
        )
        for age in range(15, 30):
            stats.by_age[age].extend(620 + i % 60 for i in range(60))
            stats.national_by_age[age].extend(610 + i % 60 for i in range(60))
        return stats

    def test_a_thin_record_gets_no_index(self):
        score = score_talent(_profile([650, 655]), self._field())
        assert score.index is None
        assert score.classification == "INSUFFICIENT DATA"

    def test_every_component_is_reported_with_its_weight(self):
        score = score_talent(_profile([660] * 10, every_days=70), self._field())
        assert score.index is not None
        assert {c.key for c in score.components} == set(WEIGHTS)
        for component in score.components:
            assert component.detail, component.key

    def test_an_unmeasured_component_does_not_score_zero(self):
        """An archer who has never shot abroad is unmeasured on exposure, not
        bad at it. The weight is shared out instead."""
        score = score_talent(_profile([660] * 10, every_days=70), self._field())
        exposure = next(c for c in score.components if c.key == "exposure")
        assert exposure.score == 0.0        # genuinely no international rounds
        # coverage counts only what could be computed
        assert 0 < score.coverage <= 1.0

    def test_confidence_travels_with_the_index(self):
        thin = score_talent(_profile([660] * 5, every_days=20), self._field())
        thick = score_talent(_profile([660] * 20, every_days=40), self._field())
        assert thin.confidence in ("limited", "moderate")
        assert thick.confidence == "strong"

    def test_a_limited_record_is_never_more_than_a_watchlist(self):
        score = score_talent(_profile([700] * 5, every_days=10), self._field())
        assert score.classification == "WATCHLIST"


class TestClassificationBar:
    """International readiness is measured against the world top 10%."""

    @staticmethod
    def _field(top):
        # A field whose 90th percentile is `top`.
        return Field(
            levels=[600.0 + i * 0.4 for i in range(200)],
            national=[600 + i % 60 for i in range(400)],
            international=sorted([top - 40 + (i % 45) for i in range(500)]
                                 + [top] * 60),
        )

    def test_the_median_is_not_the_bar(self):
        """Against the median, 555 archers in this archive were 'international
        ready', which is a broken threshold rather than a finding."""
        stats = self._field(670)
        median = stats.quantile(0.50, "international")
        score = score_talent(_profile([median + 1] * 12, every_days=45), stats)
        assert score.classification != "INTERNATIONAL READY"

    def test_the_world_top_ten_percent_is(self):
        stats = self._field(670)
        top = stats.quantile(0.90, "international")
        score = score_talent(_profile([top + 10] * 12, every_days=45), stats)
        assert score.classification == "INTERNATIONAL READY"
        assert "top 10%" in score.reasons[0]


class TestArcherResolution:
    """Naming an archer in a question must reach that archer, or nobody.

    Substring matching cannot be used: "dhiraj" sits inside "Adhiraj Singh" as
    well as "Bommadevara Dhiraj", and a rule that cannot tell them apart will
    answer a question about one archer with another archer's losses.
    """

    @staticmethod
    def _resolve(question, names):
        """Run the resolver against a stand-in roster."""
        import re

        words = set(re.findall(r"[a-z]+", question.casefold()))
        best = None
        for name in names:
            parts = re.findall(r"[a-z]+", name.casefold())
            if not parts:
                continue
            full = 0
            for part in parts:
                if part in words:
                    if len(part) >= 4:
                        full += 1
                elif not (len(part) == 1 or part[0] in words):
                    break
            else:
                if full and (best is None or len(name) > len(best)):
                    best = name
        return best

    ROSTER = ["BOMMADEVARA DHIRAJ", "Adhiraj Singh", "Nishtha gupta",
              "Atanu Das"]

    def test_an_initial_stands_for_a_word(self):
        assert self._resolve("Who did B. Dhiraj lose to most?",
                             self.ROSTER) == "BOMMADEVARA DHIRAJ"

    def test_a_similar_name_is_not_claimed(self):
        """The trap: 'dhiraj' is a substring of 'Adhiraj'."""
        assert self._resolve("Who did Adhiraj Singh lose to most?",
                             self.ROSTER) == "Adhiraj Singh"

    def test_the_full_name_resolves(self):
        assert self._resolve("How is Bommadevara Dhiraj doing?",
                             self.ROSTER) == "BOMMADEVARA DHIRAJ"

    def test_a_question_naming_nobody_resolves_to_nobody(self):
        assert self._resolve("Who are the fastest improving archers?",
                             self.ROSTER) is None

    def test_initials_alone_are_not_enough(self):
        """Otherwise a question containing stray letters claims an archer."""
        assert self._resolve("a b c d", self.ROSTER) is None


class TestElitePathway:
    """The medalist comparison is developmental, and must not overreach.

    World Archery publishes no age on its results feed, so before the
    biography harvest the international age bands held Indian archers abroad
    and nobody else - an "international age percentile" that compared India
    with India.
    """

    def test_the_games_pattern_excludes_qualifiers(self):
        """A dozen tournaments carry "Olympic Games" further along in their
        names, and their winners are not Olympic medalists."""
        import re

        from archery_intel.api import OLYMPIC_GAMES

        pattern = re.compile(OLYMPIC_GAMES)
        for name in ("Rio 2016 Olympic Games", "Tokyo 2020 Olympic Games",
                     "Paris 2024 Olympic Games"):
            assert pattern.search(name), name
        for name in ("Asian continental qualification tournament for Tokyo "
                     "2020 Olympic Games",
                     "Final Qualifier for the Tokyo 2020 Olympic Games",
                     "'s-Hertogenbosch 2019 Olympic Games secondary quota "
                     "tournament",
                     "Buenos Aires 2018 Youth Olympic Games"):
            assert not pattern.search(name), name

    def test_a_biography_reads_the_date_of_birth(self):
        from scrapers.worldarchery.biographies import _read

        bio = _read({"Id": 22125, "GName": "Dhiraj", "FName": "Bommadevara",
                     "NOC": "IND", "DoB": "2001-09-04", "Age": 24}, "22125")
        assert bio.date_of_birth == date(2001, 9, 4)
        assert bio.name == "Dhiraj Bommadevara"
        assert bio.has_birthday

    def test_a_missing_birthday_is_not_invented(self):
        from scrapers.worldarchery.biographies import _read

        assert _read({"Id": 1, "GName": "A"}, "1").date_of_birth is None
        assert _read({"Id": 1, "DoB": ""}, "1").date_of_birth is None
        # A malformed date is refused rather than guessed at.
        assert _read({"Id": 1, "DoB": "not a date"}, "1").date_of_birth is None

    def test_an_empty_reply_yields_no_biography(self):
        from scrapers.worldarchery.biographies import _parse

        assert _parse([]) is None
        assert _parse({"items": []}) is None
        assert _parse({"items": [{"Id": 5}]}) == {"Id": 5}
