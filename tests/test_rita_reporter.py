"""Rita Reporter: the decisions that would be expensive to get wrong.

These cover the rules that are easy to break later - which competition is
chosen, how a venue resolves, what the new sections do when data is missing,
and the two ways the Korean edition can be silently corrupted. Nothing here
touches the database or the network.
"""

from __future__ import annotations

from datetime import date

import pytest

from reporting.competition_extras import (
    AthleteRun, CompetitionExtras, MatchLine, Placing, extras_count,
    extras_sections,
)
from reporting.i18n import ENGLISH, KOREAN, localise
from rita_reporter.runner import find_source
from rita_reporter.weather import Conditions, DayWeather, resolve_venue


def _run(name="A", event="Recurve Male Senior", **kwargs) -> AthleteRun:
    return AthleteRun(name=name, aai_id="AAI-0001", event=event, **kwargs)


class TestVenueGazetteer:
    """Venues are looked up, never guessed."""

    @pytest.mark.parametrize("venue", [
        "Jagatpura Archery Range , Jaipur Rajasthan",
        "JAGATPURA ARCHERY RANGE, JAIPUR, RAJASTHAN",
        "Jagatpura Shooting Range , Jaipur, Rajasthan",
    ])
    def test_the_same_range_typed_three_ways_resolves_once(self, venue):
        resolved = resolve_venue(venue)
        assert resolved is not None
        assert resolved[0] == "Jagatpura, Jaipur"

    def test_an_unknown_venue_is_unknown_not_approximate(self):
        assert resolve_venue("Somewhere Nobody Recorded") is None

    def test_the_longest_key_wins_over_the_city(self):
        assert resolve_venue("Jagatpura, Jaipur")[1] == pytest.approx(26.7853)


class TestConditions:
    def test_missing_weather_states_the_reason(self):
        conditions = Conditions(venue="X", error="the archive was unreachable")
        assert not conditions.available
        assert "not available" in conditions.summary

    def test_wind_bands_follow_the_archery_scale(self):
        def band(kmh):
            return DayWeather(date(2026, 1, 1), 20.0, 50.0, kmh, kmh, "E",
                              0.0).wind_band
        assert band(4.0) == "light"
        assert band(12.0) == "moderate"
        assert band(20.0) == "strong"
        assert band(30.0) == "severe"


class TestExtrasSections:
    """The sections appear only when there is something to show."""

    def test_conditions_is_always_written_even_with_no_weather(self):
        # It says why it is empty, which is the point of writing it.
        extras = CompetitionExtras(
            weather_note="the venue is not in the gazetteer")
        assert extras_count(extras) == 1
        html = extras_sections(extras, "", 5)
        assert "5. Conditions" in html
        assert "not in the gazetteer" in html

    def test_a_bracket_and_placings_add_two_more_sections(self):
        run = _run(matches=[MatchLine("R16", "B", 6, 4, True)],
                   final_position=2, medal="Silver")
        extras = CompetitionExtras(
            runs=[run],
            placings=[Placing("A", "Recurve Male Senior", 7, 2, "Silver")])
        assert extras_count(extras) == 3
        html = extras_sections(extras, "", 5)
        assert "5. Elimination brackets" in html
        assert "6. Final placings" in html
        assert "7. Conditions" in html

    def test_an_athlete_with_no_matches_is_named_not_hidden(self):
        extras = CompetitionExtras(runs=[
            _run(name="Shooter", matches=[MatchLine("R16", "B", 6, 4, True)]),
            _run(name="Absentee"),
        ])
        html = extras_sections(extras, "", 5)
        assert "Did not reach the eliminations" in html
        assert "Absentee" in html

    def test_a_partial_bracket_says_so(self):
        run = _run(matches=[MatchLine("R16", "B", 6, 4, True)],
                   final_position=2, medal="Silver", bracket_on_record=False)
        html = extras_sections(CompetitionExtras(runs=[run]), "", 5)
        assert "does not print the rounds that decided the top four" in html

    def test_a_complete_bracket_does_not(self):
        run = _run(matches=[MatchLine("Final", "B", 6, 4, True)],
                   final_position=1, medal="Gold", bracket_on_record=True)
        html = extras_sections(CompetitionExtras(runs=[run]), "", 5)
        assert "does not print the rounds" not in html


class TestBracketCompleteness:
    """An NRT plays four matches per archer; a short bracket must say so.

    Half a draw shown without comment reads as a short competition rather than
    a gap in the archive, and a coach would draw the wrong conclusion.
    """

    def test_a_full_nrt_bracket_is_not_flagged(self):
        run = _run(expected_matches=4, matches=[
            MatchLine(r, "X", 6, 4, True)
            for r in ("R16", "Quarter", "Semi", "Final")])
        assert run.short_by == 0
        assert CompetitionExtras(runs=[run]).incomplete_runs == []

    def test_a_short_bracket_reports_how_many_are_missing(self):
        run = _run(expected_matches=4,
                   matches=[MatchLine("R16", "X", 6, 4, True)])
        assert run.short_by == 3

    def test_the_section_names_the_shortfall(self):
        run = _run(expected_matches=4,
                   matches=[MatchLine("R16", "X", 6, 4, True)])
        html = extras_sections(
            CompetitionExtras(runs=[run], competition_type="NRT",
                              expected_matches=4), "", 5)
        assert "Not every match this format plays is on record" in html
        assert "3 matches are unaccounted for" in html
        assert "1 of the 4 matches" in html

    def test_the_shortfall_does_not_claim_the_data_was_lost(self):
        """A missing match is usually a bye, and the sheet does not say.

        The squad's one short entry at the 1st NRT is in the bracket that
        carries two byes and a walkover, so calling its missing match lost
        would have been wrong.
        """
        run = _run(expected_matches=4,
                   matches=[MatchLine("R16", "X", 6, 4, True)])
        html = extras_sections(
            CompetitionExtras(runs=[run], competition_type="NRT",
                              expected_matches=4), "", 5)
        assert "usually a bye" in html
        assert "incomplete in the archive" not in html

    def test_a_format_without_a_fixed_count_is_never_flagged(self):
        # Direct elimination knocks archers out, so there is no figure to
        # check against and claiming one would invent a defect.
        run = _run(expected_matches=None,
                   matches=[MatchLine("R32", "X", 6, 4, True)])
        assert run.short_by == 0
        html = extras_sections(CompetitionExtras(runs=[run]), "", 5)
        assert "Not every match this format plays" not in html

    def test_an_archer_who_never_reached_the_bracket_is_not_short(self):
        # No matches means they did not qualify for it, not that data is lost.
        assert _run(expected_matches=4).short_by == 0

    def test_the_expected_counts_match_the_project_format_table(self):
        from rita_reporter.extras import EXPECTED_MATCHES
        assert EXPECTED_MATCHES["NRT"] == 4
        assert EXPECTED_MATCHES["Final NRT"] == 3
        # Direct-elimination formats are deliberately absent.
        assert "National Championship" not in EXPECTED_MATCHES
        assert "Khelo India Games" not in EXPECTED_MATCHES


class TestMovementAndScores:
    def test_movement_is_seed_minus_final(self):
        assert Placing("A", "E", 7, 2, None).movement == 5
        assert Placing("A", "E", 2, 7, None).movement == -5

    def test_movement_is_unknown_without_both_numbers(self):
        assert Placing("A", "E", None, 2, None).movement is None
        assert Placing("A", "E", 7, None, None).movement is None

    def test_a_missing_score_does_not_invent_one(self):
        match = MatchLine("Final", "B", None, None, None)
        assert "&ndash;" in match.line
        assert match.margin is None

    def test_wins_and_losses_ignore_unresolved_matches(self):
        run = _run(matches=[
            MatchLine("R16", "B", 6, 0, True),
            MatchLine("Quarter", "C", 4, 6, False),
            MatchLine("Semi", "D", None, None, None),
        ])
        assert (run.wins, run.losses) == (1, 1)


class TestSourceLookup:
    """The qualification analysis is built from the PDF, so finding it matters."""

    def test_an_exact_filename_wins(self, tmp_path):
        folder = tmp_path / "Results" / "Complete"
        folder.mkdir(parents=True)
        (folder / "Comp A.pdf").write_bytes(b"%PDF-")
        assert find_source("Comp A.pdf", tmp_path) == folder / "Comp A.pdf"

    def test_a_re_uploaded_copy_still_resolves(self, tmp_path):
        # The archive records "Comp A..pdf"; the file on disk gained a suffix.
        folder = tmp_path / "Results" / "Complete"
        folder.mkdir(parents=True)
        (folder / "Comp A (1).pdf").write_bytes(b"%PDF-")
        assert find_source("Comp A..pdf", tmp_path) is not None

    def test_a_missing_document_is_none_not_a_wrong_one(self, tmp_path):
        folder = tmp_path / "Results" / "Complete"
        folder.mkdir(parents=True)
        (folder / "Something Else.pdf").write_bytes(b"%PDF-")
        assert find_source("Comp A.pdf", tmp_path) is None

    def test_an_empty_name_asks_for_nothing(self, tmp_path):
        assert find_source("", tmp_path) is None


class TestKoreanEdition:
    """The two ways the Korean report can be silently corrupted."""

    def test_a_competition_name_is_not_translated(self):
        html = ('<h1><span translate="no">1ST NTPC National Ranking '
                'Archery Tournament</span></h1>')
        assert "National Ranking Archery Tournament" in localise(html, KOREAN)

    def test_an_unprotected_name_would_be_mangled(self):
        # Documents why the protection exists.
        assert "National Ranking Tournament" not in localise(
            "<h1>National Ranking Tournament</h1>", KOREAN)

    def test_the_document_title_is_held_whole(self):
        html = "<title>1ST NTPC National Ranking - Squad Report</title>"
        assert "National Ranking" in localise(html, KOREAN)

    def test_section_headings_translate_under_any_number(self):
        # The number depends on which sections were included, so the catalogue
        # keys carry none.
        for number in (5, 6, 7):
            out = localise(f"<h2>{number}. Elimination brackets</h2>", KOREAN)
            assert "결선 토너먼트" in out
            assert f"{number}." in out

    def test_english_is_returned_untouched(self):
        html = "<p>Final placings</p>"
        assert localise(html, ENGLISH) == html

    def test_match_outcomes_translate_without_eating_prose(self):
        # "Won"/"Lost" are deliberately absent as bare words, so a sentence
        # starting "Won 3 and lost 1" survives to reach its pattern.
        out = localise("<li>Won 3 and lost 1 in the eliminations.</li>", KOREAN)
        assert "3승 1패" in out
