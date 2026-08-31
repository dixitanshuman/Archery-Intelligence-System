"""Tests for elimination (match-play) extraction.

These pin the readings that would otherwise be wrong in a way nobody notices:
a unit read as an opponent, a target number read as a score, a winner decided
from numbers that cannot decide it, or a bracket page half read and written out
as though it were whole. Each of those produces a plausible-looking row.

Brackets are built here from word coordinates rather than from PDFs, because
that is the interface the parser actually has, and it lets one test state one
layout quirk. The coordinates copy real geometry: the four layout families in
the corpus differ in whether the seed leads, whether a target number is
printed, whether the score column carries a rank beside it, and whether the
match number sits left of the names or beside the round label.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import (
    WINNER_ADVANCED,
    WINNER_BYE,
    WINNER_SCORE,
    WINNER_SHOOT_OFF,
    WINNER_STAR,
    WINNER_WALKOVER,
    read_section,
)
from extractors.archery.elimination.columns import find_sections
from extractors.archery.elimination.records import (
    MATCH_COLUMNS,
    MATCH_RECORD_TYPE,
    PLACING_RECORD_TYPE,
    SCORING_CUMULATIVE,
    SCORING_SET_POINTS,
    AthleteIndex,
    build_records,
)
from extractors.archery.elimination.rounds import parse_round_label
from extractors.archery.elimination.tokens import (
    STATUS_BYE,
    STATUS_DNS,
    as_target_label,
    is_heading_cell,
    looks_like_name,
    parse_placing,
    parse_score,
    strip_loser_prefix,
)
from extractors.archery.layout import group_lines
from extractors.loaders.base import Word


# ---------------------------------------------------------------------------
# Building a page out of words
# ---------------------------------------------------------------------------


def _words(rows: list[tuple[float, list[tuple[float, str]]]], page: int = 1) -> list[Word]:
    """Turn ``(top, [(x, text), ...])`` rows into positioned words.

    Each item is placed at its stated x with a width proportional to its
    length, which is close enough to real rendering for the gap rules that
    separate one column from the next.
    """
    built: list[Word] = []
    for top, items in rows:
        for x, text in items:
            for part in text.split(" "):
                width = max(len(part) * 4.2, 4.0)
                built.append(
                    Word(text=part, x0=x, x1=x + width, top=top, bottom=top + 8, page=page)
                )
                x += width + 2.0
    return built


def _read(rows, page: int = 1):
    """Read one bracket page and return what came off it."""
    lines = group_lines(_words(rows, page))
    sections = find_sections(page, lines)
    assert sections, "no bracket header was recognised"
    return read_section(sections[0])


#: A complete eight-archer bracket in the landscape layout: seed, name, unit,
#: set points, with the match number printed above each pair and the winner
#: reprinted one column to the right.
_EIGHT_ARCHER_BRACKET = [
    (20.0, [(200.0, "SENIOR RECURVE MEN")]),
    (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final"), (430.0, "Finals")]),
    (55.0, [(105.0, "M#1")]),
    (70.0, [(50.0, "1"), (66.0, "Bommadevara Dhiraj"), (158.0, "SSCB"), (215.0, "6")]),
    (80.0, [(237.0, "Bommadevara Dhiraj"), (322.0, "SSCB"), (380.0, "6")]),
    (90.0, [(50.0, "8"), (66.0, "Sukhchain Singh"), (158.0, "SSCB"), (215.0, "2")]),
    (105.0, [(105.0, "M#2")]),
    (120.0, [(50.0, "5"), (66.0, "Ujjwal Dhama"), (158.0, "Uttar Pradesh"), (215.0, "7")]),
    (130.0, [(237.0, "Ujjwal Dhama"), (322.0, "Uttar Pradesh"), (380.0, "4")]),
    (140.0, [(50.0, "4"), (66.0, "Neeraj Chauhan"), (158.0, "AIPSCB"), (215.0, "1")]),
    (160.0, [(273.0, "M#5")]),
    (175.0, [(395.0, "Bommadevara Dhiraj"), (487.0, "SSCB"), (546.0, "6")]),
]


class TestReadingABracket:
    def test_pairs_archers_and_reads_their_scores(self):
        page = _read(_EIGHT_ARCHER_BRACKET)
        quarters = [m for m in page.matches if m.round.code == "1/4"]
        assert len(quarters) == 2
        first = quarters[0]
        assert (first.a.name, first.a.seed, first.a.score.value) == (
            "Bommadevara Dhiraj", 1, 6,
        )
        assert (first.b.name, first.b.seed, first.b.score.value) == (
            "Sukhchain Singh", 8, 2,
        )
        assert first.marker is not None and first.marker.number == 1
        assert not page.problems

    def test_a_unit_is_not_read_as_the_opponent(self):
        """The commonest way to invent a match: "SSCB" is a unit, not an archer."""
        page = _read(_EIGHT_ARCHER_BRACKET)
        names = {m.a.name for m in page.matches} | {m.b.name for m in page.matches}
        assert "SSCB" not in names
        assert "Uttar Pradesh" not in names

    def test_the_scores_and_the_advance_agree(self):
        """Both say the same thing here, and the decisive one is reported."""
        page = _read(_EIGHT_ARCHER_BRACKET)
        first = [m for m in page.matches if m.round.code == "1/4"][0]
        assert first.winner is first.a
        assert first.winner_source == WINNER_SCORE
        assert not first.warnings

    def test_the_next_column_settles_a_match_with_no_scores(self):
        """One competition prints its brackets with no scores at all."""
        rows = [
            (40.0, [(100.0, "1\\8 Elimination"), (260.0, "Quarter Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Ayush Rao"), (158.0, "Haryana")]),
            (80.0, [(237.0, "Om Anil Kadam"), (322.0, "Maharashtra")]),
            (90.0, [(50.0, "16"), (66.0, "Om Anil Kadam"), (158.0, "Maharashtra")]),
        ]
        match = _read(rows).matches[0]
        assert match.winner.name == "Om Anil Kadam"
        assert match.winner_source == WINNER_ADVANCED

    def test_a_disagreement_exchanges_the_scores_and_says_so(self):
        """The pages that do this have the pair's scores the wrong way round.

        The advance is the document's own statement of who went through and is
        trusted; the scores are taken as printed against the wrong archers and
        exchanged, so the winner is not left holding the loser's total.
        """
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "2")]),
            (80.0, [(237.0, "Anita Kumari"), (322.0, "Delhi"), (380.0, "6")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "6")]),
        ]
        match = _read(rows).matches[0]
        assert match.winner.name == "Anita Kumari"  # the bracket's own statement
        assert (match.a.score.value, match.b.score.value) == (6, 2)
        assert match.warnings and "exchanged" in match.warnings[0]

    def test_a_column_with_no_match_of_its_own_produces_none(self):
        """The last column lists who came through; it is not a round."""
        page = _read(_EIGHT_ARCHER_BRACKET)
        assert not [m for m in page.matches if m.round.code == "Final"]

    def test_a_final_with_no_match_number_is_still_a_match(self):
        """Scores mean a match was shot, whatever the column does not say.

        The final has nothing after it and often no match number of its own -
        the number beside it belongs to the entry, as a target. Read as an
        advancement list it would take every gold and bronze match with it.
        """
        rows = [
            (40.0, [(100.0, "1/4 EL"), (320.0, "Semi-Final"), (530.0, "Final")]),
            (60.0, [(47.0, "17"), (62.0, "Goldi Mishra"), (182.0, "Jharkhand"), (257.0, "3")]),
            (70.0, [(277.0, "25"), (292.0, "Aditya Jawa"), (389.0, "Rajasthan"), (465.0, "6")]),
            (80.0, [(47.0, "18"), (62.0, "Aditya Jawa"), (182.0, "Rajasthan"), (257.0, "7")]),
            (95.0, [(486.0, "1"), (499.0, "Aditya Jawa"), (594.0, "Rajasthan"), (670.0, "3")]),
            (140.0, [(486.0, "2"), (499.0, "Agastay Singh"), (594.0, "Haryana"), (670.0, "7")]),
        ]
        page = _read(rows)
        finals = [m for m in page.matches if m.round.code == "Final"]
        assert len(finals) == 1
        assert finals[0].winner.name == "Agastay Singh"
        assert not page.problems


class TestScoresAndShootOffs:
    @pytest.mark.parametrize(
        "text, value, shoot_off, starred",
        [
            ("6", 6, None, False),
            ("149", 149, None, False),
            ("5,9", 5, "9", False),
            ("5,9*", 5, "9", True),
            ("5,X", 5, "X", False),
            ("149(10)", 149, "10", False),
            ("147(10*)", 147, "10", True),
            ("145(X)", 145, "X", False),
        ],
    )
    def test_every_score_notation_in_the_corpus(self, text, value, shoot_off, starred):
        score = parse_score(text)
        assert score is not None
        assert (score.value, score.shoot_off, score.starred) == (value, shoot_off, starred)

    @pytest.mark.parametrize(
        "text", ["DNS", "AB", "ABS", "W/O", "-", "DQF", "DSQ", "DISQUALIFIED", "WITHDRAWN"]
    )
    def test_absence_is_recognised(self, text):
        assert parse_score(text).status == STATUS_DNS

    def test_an_outcome_word_closes_its_own_column(self):
        """``DQF`` is a score, so it cannot annex the next column's archer.

        Read as text it joins the fragment to its right and becomes that
        entry's name, which loses a real archer and leaves the round with an
        odd number of entrants - which is how one Jaipur page failed to pair.
        """
        rows = [
            (40.0, [(100.0, "1/8 ELIMINATION"), (280.0, "1/4 ELIMINATION")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(30.0, "1"), (52.0, "Anita Kumari"), (158.0, "Delhi"), (231.0, "6")]),
            (
                90.0,
                [
                    (30.0, "16"),
                    (52.0, "Beena Rao"),
                    (158.0, "Punjab"),
                    (231.0, "DQF"),
                    (252.0, "28"),
                    (285.0, "Chandni Verma"),
                    (358.0, "1"),
                ],
            ),
            (110.0, [(252.0, "28"), (285.0, "Deepa Rani"), (358.0, "7")]),
        ]
        read = _read(rows)
        names = {e.name for m in read.matches for e in (m.a, m.b)}
        assert "Chandni Verma" in names
        assert not any("DQF" in name for name in names)

    def test_a_bye_is_not_a_score(self):
        assert parse_score("BYE").status == STATUS_BYE
        assert parse_score("byeee").status == STATUS_BYE

    def test_a_state_is_not_a_score(self):
        assert parse_score("Haryana") is None

    def test_a_shoot_off_is_decided_by_the_arrow(self):
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "5(9)")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "5(10)")]),
        ]
        match = _read(rows).matches[0]
        assert match.winner.name == "Beena Rao"
        assert match.winner_source == WINNER_SHOOT_OFF
        assert match.went_to_shoot_off

    def test_an_x_is_settled_by_the_star_not_by_the_number(self):
        """X beats 10 on closeness to centre, which the numbers cannot express."""
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "5(X)*")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "5(10)")]),
        ]
        match = _read(rows).matches[0]
        assert match.winner.name == "Anita Kumari"
        assert match.winner_source == WINNER_STAR


class TestByesAndWalkovers:
    def test_a_bye_advances_the_other_archer(self):
        rows = [
            (40.0, [(100.0, "1/8 ELIMINATION"), (280.0, "1/4 ELIMINATION")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(30.0, "1"), (42.0, "9"), (52.0, "Kondapavuluri Yuktha Sri"), (208.0, "0")]),
            (90.0, [(30.0, "16"), (42.0, "9"), (52.0, "BYE"), (208.0, "0")]),
        ]
        match = _read(rows).matches[0]
        assert match.is_bye
        assert match.winner.name == "Kondapavuluri Yuktha Sri"
        assert match.winner_source == WINNER_BYE

    def test_an_archer_who_did_not_start_loses(self):
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "DNS")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab")]),
        ]
        match = _read(rows).matches[0]
        assert match.is_walkover
        assert match.winner.name == "Beena Rao"
        assert match.winner_source == WINNER_WALKOVER


class TestColumnQuirks:
    def test_a_target_number_is_not_taken_for_a_score(self):
        """``… Haryana 141 | 9 Purvasha Shende 134``: the 141 is a score."""
        rows = [
            (40.0, [(100.0, "1/8 Elimination"), (280.0, "1/4 Elimination")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(30.0, "10"), (42.0, "9"), (52.0, "Deepshikha"), (150.0, "Haryana"),
                    (208.0, "141"), (241.0, "9"), (252.0, "Purvasha Shende"),
                    (330.0, "Maharashtra"), (390.0, "134")]),
            (90.0, [(30.0, "8"), (42.0, "9"), (52.0, "Anita Kumari"), (150.0, "Delhi"),
                    (208.0, "142")]),
        ]
        page = _read(rows)
        first = page.matches[0]
        assert first.a.name == "Deepshikha"
        assert first.a.score.value == 141
        assert first.a.target == 9

    def test_a_labelled_target_is_not_taken_for_a_seed(self):
        assert as_target_label("T-5") == 5
        assert as_target_label("Tejal") is None

    def test_a_wrapped_name_is_read_whole(self):
        """A long name wraps, with the unit and score on the middle line."""
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (67.0, [(66.0, "Kondapavuluri")]),
            (70.0, [(50.0, "1"), (158.0, "Andhra Pradesh"), (215.0, "6")]),
            (73.0, [(66.0, "Yuktha Sri")]),
            (95.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "2")]),
        ]
        match = _read(rows).matches[0]
        assert match.a.name == "Kondapavuluri Yuktha Sri"
        assert match.a.unit == "Andhra Pradesh"
        assert match.a.score.value == 6

    def test_a_column_heading_row_is_not_read_as_archers(self):
        assert is_heading_cell("Rank Score T.No")
        assert is_heading_cell("State/Ut")
        assert not is_heading_cell("Sahil Rajesh jadhav")

    def test_a_final_position_is_not_read_as_an_archer(self):
        assert parse_placing("13TH") == 13
        assert parse_placing("13") is None
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "6")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "2")]),
            (110.0, [(560.0, "Anita Kumari"), (650.0, "1st")]),
        ]
        page = _read(rows)
        assert [(p.position, p.name) for p in page.placings] == [(1, "Anita Kumari")]
        names = {m.a.name for m in page.matches} | {m.b.name for m in page.matches}
        assert names == {"Anita Kumari", "Beena Rao"}

    def test_the_loser_bracket_label_is_split_off_the_name(self):
        assert strip_loser_prefix("Loser of M#5Ujjwal Dhama") == ("Ujjwal Dhama", 5)
        assert strip_loser_prefix("Loser of M# 5 Ujjwal Dhama") == ("Ujjwal Dhama", 5)
        assert strip_loser_prefix("Ujjwal Dhama") == ("Ujjwal Dhama", None)


class TestPageProblems:
    def test_an_unpairable_column_is_reported_rather_than_guessed(self):
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "6")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "2")]),
            (110.0, [(50.0, "3"), (66.0, "Chandni Devi"), (158.0, "Bihar"), (215.0, "4")]),
        ]
        page = _read(rows)
        assert page.problems
        assert "cannot be paired" in page.problems[0]
        assert not page.matches

    def test_a_page_that_is_not_a_bracket_yields_no_section(self):
        lines = group_lines(
            _words(
                [
                    (20.0, [(60.0, "S NO."), (160.0, "NAME"), (280.0, "STATE/UNIT"),
                            (380.0, "SET POINT"), (480.0, "MEDAL")]),
                    (40.0, [(70.0, "1"), (95.0, "Aarav Punia"), (294.0, "Haryana"),
                            (402.0, "7-3"), (491.0, "Gold")]),
                ]
            )
        )
        assert find_sections(1, lines) == []


class TestRounds:
    @pytest.mark.parametrize(
        "label, code",
        [
            ("1/8 EL", "1/8"),
            ("1/16 ELIMINATION", "1/16"),
            ("1\\8 Elimination", "1/8"),
            ("Quarter Final", "1/4"),
            ("Semi Final", "Semifinal"),
            ("SEMIFINALS", "Semifinal"),
            ("Semi - Final", "Semifinal"),
            ("Finals", "Final"),
            ("GOLD MEDAL MATCH", "Final"),
            ("Bronze Medal Match", "Bronze"),
        ],
    )
    def test_the_spellings_used_across_the_corpus(self, label, code):
        assert parse_round_label(label).code == code

    def test_rounds_are_ordered_by_progression(self):
        order = [parse_round_label(x).order for x in ("1/32 EL", "1/8 EL", "1/4 EL", "Semi Final", "Final")]
        assert order == sorted(order)
        assert len(set(order)) == len(order)

    def test_an_unknown_label_is_not_guessed_at(self):
        assert not parse_round_label("Round of something").is_known


class TestRecords:
    def _data(self):
        from extractors.archery.elimination.reader import CategoryBracket, EliminationData
        from extractors.archery.headings import EventHeading

        page = _read(_EIGHT_ARCHER_BRACKET)
        heading = EventHeading("SENIOR RECURVE MEN", "Male", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Men Senior", heading=heading)
        bracket.matches = page.matches
        bracket.placings = page.placings
        data = EliminationData(categories={"Recurve Men Senior": bracket})
        return data

    def test_every_declared_column_is_written(self):
        from extractors.archery.document_header import DocumentHeader

        header = DocumentHeader("Trial", "17-04-2026", "Delhi", "")
        records, _ = build_records(self._data(), header)
        matches = [r for r in records if r.record_type == MATCH_RECORD_TYPE]
        assert matches
        for record in matches:
            assert set(record.column_names()) == set(MATCH_COLUMNS)

    def test_set_points_and_cumulative_scores_are_labelled_apart(self):
        from extractors.archery.document_header import DocumentHeader

        header = DocumentHeader("Trial", "17-04-2026", "Delhi", "")
        records, _ = build_records(self._data(), header)
        systems = {
            r.value("Scoring System")
            for r in records
            if r.record_type == MATCH_RECORD_TYPE
        }
        assert systems == {SCORING_SET_POINTS}

    def test_a_bye_is_not_written_as_a_match(self):
        """Nobody shot it, so counting it would put a win on a record."""
        from extractors.archery.document_header import DocumentHeader
        from extractors.archery.elimination.reader import CategoryBracket, EliminationData
        from extractors.archery.headings import EventHeading

        rows = [
            (40.0, [(100.0, "1/8 ELIMINATION"), (280.0, "1/4 ELIMINATION")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(30.0, "1"), (52.0, "Anita Kumari"), (208.0, "0")]),
            (90.0, [(30.0, "16"), (52.0, "BYE"), (208.0, "0")]),
            (110.0, [(105.0, "M#2")]),
            (125.0, [(30.0, "9"), (52.0, "Beena Rao"), (208.0, "6")]),
            (145.0, [(30.0, "8"), (52.0, "Chandni Devi"), (208.0, "2")]),
        ]
        page = _read(rows)
        assert len(page.matches) == 2  # both are read
        heading = EventHeading("SENIOR RECURVE WOMEN", "Female", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Women Senior", heading=heading)
        bracket.matches = page.matches
        data = EliminationData(categories={"Recurve Women Senior": bracket})
        records, notes = build_records(data, DocumentHeader("T", "01-01-2026", "V", ""))
        matches = [r for r in records if r.record_type == MATCH_RECORD_TYPE]
        assert len(matches) == 1  # only the contested one is written
        assert matches[0].value("archer1") == "Beena Rao"
        assert any("bye" in note for note in notes)

    def test_a_walkover_is_not_written_as_a_match(self):
        """An archer marked DNS never shot, so neither did their opponent."""
        from extractors.archery.document_header import DocumentHeader
        from extractors.archery.elimination.reader import CategoryBracket, EliminationData
        from extractors.archery.headings import EventHeading

        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Anita Kumari"), (158.0, "Delhi"), (215.0, "DNS")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab")]),
            (110.0, [(105.0, "M#2")]),
            (125.0, [(50.0, "5"), (66.0, "Chandni Devi"), (158.0, "Bihar"), (215.0, "6")]),
            (145.0, [(50.0, "4"), (66.0, "Divya Rani"), (158.0, "Odisha"), (215.0, "2")]),
        ]
        page = _read(rows)
        heading = EventHeading("SENIOR RECURVE WOMEN", "Female", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Women Senior", heading=heading)
        bracket.matches = page.matches
        data = EliminationData(categories={"Recurve Women Senior": bracket})
        records, notes = build_records(data, DocumentHeader("T", "01-01-2026", "V", ""))
        matches = [r for r in records if r.record_type == MATCH_RECORD_TYPE]
        assert len(matches) == 1
        assert matches[0].value("archer1") == "Chandni Devi"
        assert any("walkover" in note for note in notes)

    def test_an_id_comes_from_the_document_before_the_national_roster(self):
        """A name that repeats nationally usually appears once in one competition."""
        from extractors.archery.elimination.roster import ProfileRoster

        roster = ProfileRoster(
            groups={("Recurve", "Men"): {"AAI-90": "Harsh Kumar", "AAI-91": "Harsh Kumar"}}
        )
        index = AthleteIndex({}, roster, {"AAI-7": "Harsh Kumar", "AAI-8": "Anil Rao"})
        assert index.resolve("Recurve Men Senior", "Harsh Kumar").aai_id == "AAI-7"

    def test_a_place_decider_says_which_places_it_decided(self):
        """`Round` carries the classification bracket rather than a flag column."""
        from extractors.archery.document_header import DocumentHeader
        from extractors.archery.elimination.bracket import Placing
        from extractors.archery.elimination.reader import CategoryBracket, EliminationData
        from extractors.archery.headings import EventHeading

        rows = [
            (40.0, [(100.0, "Semi Final"), (300.0, "Finals")]),
            (55.0, [(305.0, "M#10")]),
            (70.0, [(250.0, "1"), (266.0, "Ujjwal Dhama"), (358.0, "Uttar Pradesh"),
                    (415.0, "6")]),
            (90.0, [(250.0, "2"), (266.0, "Rahul"), (358.0, "SSCB"), (415.0, "2")]),
        ]
        page = _read(rows)
        assert page.matches
        for match in page.matches:
            match.classification = True
        heading = EventHeading("SENIOR RECURVE MEN", "Male", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Men Senior", heading=heading)
        bracket.matches = page.matches
        bracket.placings = [
            Placing(3, "Ujjwal Dhama", "", 1),
            Placing(4, "Rahul", "", 1),
        ]
        data = EliminationData(categories={"Recurve Men Senior": bracket})
        records, _ = build_records(data, DocumentHeader("T", "01-01-2026", "V", ""))
        rounds = {
            r.value("Round") for r in records if r.record_type == MATCH_RECORD_TYPE
        }
        assert rounds == {"3rd-4th"}

    def test_a_lower_round_that_decides_no_places_is_just_lower_bracket(self):
        """It narrows a range rather than settling a pair, so it says so."""
        from extractors.archery.document_header import DocumentHeader
        from extractors.archery.elimination.bracket import Placing
        from extractors.archery.elimination.reader import CategoryBracket, EliminationData
        from extractors.archery.headings import EventHeading

        rows = [
            (40.0, [(100.0, "Semi Final"), (300.0, "Finals")]),
            (55.0, [(105.0, "M#7")]),
            (70.0, [(50.0, "1"), (66.0, "Ujjwal Dhama"), (158.0, "Uttar Pradesh"),
                    (215.0, "6")]),
            (90.0, [(50.0, "2"), (66.0, "Rahul"), (158.0, "SSCB"), (215.0, "2")]),
        ]
        page = _read(rows)
        for match in page.matches:
            match.classification = True
        heading = EventHeading("SENIOR RECURVE MEN", "Male", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Men Senior", heading=heading)
        bracket.matches = page.matches
        bracket.placings = [
            Placing(5, "Ujjwal Dhama", "", 1),
            Placing(8, "Rahul", "", 1),
        ]
        data = EliminationData(categories={"Recurve Men Senior": bracket})
        records, _ = build_records(data, DocumentHeader("T", "01-01-2026", "V", ""))
        rounds = {
            r.value("Round") for r in records if r.record_type == MATCH_RECORD_TYPE
        }
        assert rounds == {"Lower bracket"}

    def test_an_id_is_taken_from_the_entry_list_but_never_guessed(self):
        index = AthleteIndex(
            {"Recurve Men Senior": {"AAI-1": "Bommadevara Dhiraj", "AAI-2": "Sukhchain Singh"}}
        )
        assert index.resolve("Recurve Men Senior", "Bommadevara Dhiraj").aai_id == "AAI-1"
        # Two archers of the same name cannot be told apart, so neither is used.
        ambiguous = AthleteIndex(
            {"Recurve Men Senior": {"AAI-3": "Harsh Kumar", "AAI-4": "Harsh Kumar"}}
        )
        resolved = ambiguous.resolve("Recurve Men Senior", "Harsh Kumar")
        assert resolved.aai_id == ""
        assert "matches 2 archers" in resolved.note


class TestNationalRankingNumbering:
    """A ranking tournament numbers its matches straight through the draw.

    These are the two mappings the operator gave, which is what stops a
    "Finals" column holding four matches reading as four finals.
    """

    def _rounds(self, per_round: int, rounds: int) -> dict[int, str]:
        from extractors.archery.elimination.records import (
            _Numbering,
            _round_from_number,
        )

        plan = _Numbering(size=per_round * 2, per_round=per_round, rounds=rounds)
        return {n: _round_from_number(plan, n) for n in range(1, per_round * rounds + 1)}

    def test_a_sixteen_archer_draw(self):
        rounds = self._rounds(per_round=8, rounds=4)
        assert {rounds[n] for n in range(1, 9)} == {"R16"}
        assert {rounds[n] for n in range(9, 13)} == {"Quarter"}
        assert {rounds[n] for n in range(13, 17)} == {"Lower bracket"}
        assert {rounds[n] for n in (17, 18)} == {"Semi"}
        assert {rounds[n] for n in range(19, 25)} == {"Lower bracket"}
        assert rounds[25] == "Final"
        assert rounds[26] == "3rd-4th"
        assert rounds[27] == "5th-6th"
        assert rounds[28] == "7th-8th"
        assert rounds[29] == "9th-10th"
        assert rounds[32] == "15th-16th"

    def test_an_eight_archer_draw(self):
        rounds = self._rounds(per_round=4, rounds=3)
        assert {rounds[n] for n in range(1, 5)} == {"Quarter"}
        assert {rounds[n] for n in (5, 6)} == {"Semi"}
        assert {rounds[n] for n in (7, 8)} == {"Lower bracket"}
        assert rounds[9] == "Final"
        assert rounds[10] == "3rd-4th"
        assert rounds[11] == "5th-6th"
        assert rounds[12] == "7th-8th"

    def _bracket(self, numbers: list[int | None], per_round: int):
        """A bracket of ``len(numbers)`` matches carrying those match numbers."""
        from extractors.archery.elimination.bracket import Entry, Marker, Match
        from extractors.archery.elimination.reader import CategoryBracket
        from extractors.archery.elimination.rounds import parse_round_label
        from extractors.archery.headings import EventHeading

        heading = EventHeading("SENIOR RECURVE MEN", "Male", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Men Senior", heading=heading)
        for position, number in enumerate(numbers):
            # The column a match was printed in: the opening round holds the
            # first per_round matches, everything after it a later one.
            label = "1/8 EL" if position < per_round else "1/4 EL"
            entry = lambda n: Entry(band=0, top=0.0, bottom=0.0, page=1, name=n)
            match = Match(
                a=entry(f"A{position}"),
                b=entry(f"B{position}"),
                round=parse_round_label(label),
                page=1,
                band=0,
                marker=None if number is None else Marker(0.0, number, True, 0.0),
            )
            bracket.matches.append(match)
        return bracket

    def test_a_draw_missing_one_match_number_is_still_recognised(self):
        """Pages lose the odd marker; the draw is still the draw.

        This is the sixteen-archer ranking draw as Jagannath Puri prints it -
        thirty-two matches numbered straight through, with M#2 and M#19 never
        tied to a pairing. Rejecting it would send every classification match
        back to its column heading, and the four matches in the "Finals"
        column would read as four finals.
        """
        from extractors.archery.elimination.records import numbering_plan

        numbers = [n if n not in (2, 19) else None for n in range(1, 33)]
        plan = numbering_plan(self._bracket(numbers, per_round=8))
        assert plan is not None
        assert (plan.size, plan.per_round, plan.rounds) == (16, 8, 4)

    def test_a_knockout_numbered_straight_through_is_left_alone(self):
        """Sixteen archers, fifteen matches and a bronze, numbered 1 to 16.

        The Khelo India Games run this shape. Its numbers never pass sixteen,
        so nothing about them says the draw ranks anybody below fourth - and
        read as a placement draw its semi-finals would become lower bracket.
        """
        from extractors.archery.elimination.records import numbering_plan

        assert numbering_plan(self._bracket(list(range(1, 17)), per_round=8)) is None

    def test_a_championship_that_restarts_its_numbering_is_left_alone(self):
        """Repeated numbers mean targets per round, not one run through."""
        from extractors.archery.elimination.reader import CategoryBracket
        from extractors.archery.elimination.records import numbering_plan
        from extractors.archery.headings import EventHeading

        page = _read(_EIGHT_ARCHER_BRACKET)
        heading = EventHeading("SENIOR RECURVE MEN", "Male", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Men Senior", heading=heading)
        bracket.matches = page.matches
        for match in bracket.matches:  # every column numbered 1, 2, 3 …
            if match.marker is not None:
                object.__setattr__(match.marker, "number", 1)
        assert numbering_plan(bracket) is None


class TestCompetitionType:
    @pytest.mark.parametrize(
        "title, expected",
        [
            ("4th NTPC National Ranking Archery Tournament", "NRT"),
            ("FINAL NTPC NATIONAL RANKING ARCHERY TOURNAMENT", "Final NRT"),
            # A Khelo India ranking tournament is an ordinary ranking
            # tournament; only the Games are their own competition.
            ("1st NTPC Khelo India National Ranking for Women", "NRT"),
            # Two ranking finals share a name and run different draws: the
            # women's takes sixteen archers, the open one eight.
            (
                "Final NTPC Khelo India National Ranking for Women Archery Tournament",
                "Final Women NRT",
            ),
            (
                "Final NTPC National Ranking Archery Tournament held at DDA Yamuna",
                "Final NRT",
            ),
            ("KHELO INDIA YOUTH GAMES - 2025", "Khelo India Games"),
            ("44th NTPC Junior National Archery Championship", "National Championship"),
            ("38th National Games - 2025", "National Games"),
            ("Selection Trial for the World Cup Stage - 4", "Selection Trial"),
            ("Assessment Trail For The Junior & Sub-Junior Archers", "Selection Trial"),
            ("A gathering of archers", "Other"),
        ],
    )
    def test_every_series_in_the_corpus(self, title, expected):
        from extractors.archery.competition import classify_competition

        assert classify_competition(title) == expected


class TestNameRecognition:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("Sukhchain Singh", True),
            ("BYE", True),
            ("147(10*)", False),
            ("T.No.", False),
            ("13TH", False),
            ("M#7", False),
            ("6", False),
        ],
    )
    def test_what_reads_as_a_name(self, text, expected):
        assert looks_like_name(text) is expected


class TestHandMadeIdentifications:
    """An operator's decision outranks every rule, because it exists to."""

    def _index(self, decisions):
        from extractors.archery.elimination.records import AthleteIndex

        return AthleteIndex(
            {"Recurve Women Sub Junior": {"AAI-1": "Khushi Kumari", "AAI-2": "Khushi Kumari"}},
            decisions=decisions,
        )

    def _decisions(self, rows):
        from extractors.archery.elimination.decisions import Decisions, _key
        from extractors.archery.elimination.roster import roster_key

        made = Decisions()
        for name, aai, event, gender in rows:
            bow = roster_key(event, gender)[0] if event else ""
            women = roster_key(event, gender)[1] if gender else ""
            made.entries[(_key(name), bow, women)] = aai
        return made

    def test_a_decision_settles_a_name_two_archers_share(self):
        decided = self._decisions([("Khushi Kumari", "AAI-2", "", "")])
        found = self._index(decided).resolve("Recurve Women Sub Junior", "KHUSHI KUMARI")
        assert found.aai_id == "AAI-2"
        assert found.note == "identified by hand"

    def test_without_one_the_name_stays_ambiguous(self):
        from extractors.archery.elimination.decisions import Decisions

        found = self._index(Decisions()).resolve("Recurve Women Sub Junior", "Khushi Kumari")
        assert found.aai_id == ""
        assert found.ambiguous

    def test_a_decision_can_be_narrowed_to_one_bow_style(self):
        """The same name in two disciplines can be two different archers."""
        decided = self._decisions([("Khushi Kumari", "AAI-2", "Compound", "")])
        # Narrowed to compound, so a recurve bracket does not take it.
        assert self._index(decided).resolve(
            "Recurve Women Sub Junior", "Khushi Kumari"
        ).aai_id == ""

    def test_spelling_and_spacing_do_not_matter(self):
        decided = self._decisions([("khushi   kumari", "AAI-2", "", "")])
        assert self._index(decided).resolve(
            "Recurve Women Sub Junior", "KHUSHI KUMARI"
        ).aai_id == "AAI-2"


class TestSeedSeparatesArchersOfOneName:
    """A bracket's seed is a qualification rank, so it names one archer.

    The 41st Sub-Junior Championship draws two archers called Khushi Kumari,
    who qualified 12th on 653 and 45th on 608. Without this the pair is
    ambiguous and eight matches keep no identifier.
    """

    CATEGORY = "Recurve Women Sub Junior"

    def _index(self, totals):
        from extractors.archery.elimination.records import AthleteIndex

        return AthleteIndex(
            {self.CATEGORY: {"AAI-7095": "KHUSHI KUMARI", "AAI-9196": "Khushi Kumari"}},
            qualification_totals={self.CATEGORY: totals},
        )

    #: The rest of the field: eleven archers above 653, so the first Khushi
    #: qualifies 12th, and thirty-two more between the two totals, so the
    #: second qualifies 45th - the ranks the championship actually gave them.
    _FIELD = {
        **{f"AAI-hi{n}": 700 - n for n in range(11)},
        **{f"AAI-mid{n}": 652 - n for n in range(32)},
    }

    def test_the_seed_picks_the_archer_who_qualified_there(self):
        index = self._index({**self._FIELD, "AAI-7095": 653, "AAI-9196": 608})
        assert index.resolve(self.CATEGORY, "Khushi Kumari", 12).aai_id == "AAI-7095"
        assert index.resolve(self.CATEGORY, "Khushi Kumari", 45).aai_id == "AAI-9196"

    def test_without_a_seed_the_name_stays_ambiguous(self):
        index = self._index({**self._FIELD, "AAI-7095": 653, "AAI-9196": 608})
        found = index.resolve(self.CATEGORY, "Khushi Kumari")
        assert found.aai_id == "" and found.ambiguous

    def test_a_seed_outside_both_spans_decides_nothing(self):
        index = self._index({**self._FIELD, "AAI-7095": 653, "AAI-9196": 608})
        found = index.resolve(self.CATEGORY, "Khushi Kumari", 30)
        assert found.aai_id == "" and found.ambiguous

    def test_two_candidates_tied_on_the_same_total_decide_nothing(self):
        """A tie is broken by tens, which these tables do not print."""
        index = self._index({**self._FIELD, "AAI-7095": 653, "AAI-9196": 653})
        found = index.resolve(self.CATEGORY, "Khushi Kumari", 12)
        assert found.aai_id == "" and found.ambiguous

    def test_a_tie_with_somebody_else_does_not_block_it(self):
        """The other 653 is not called Khushi, so the name already excluded them."""
        index = self._index(
            {**self._FIELD, "AAI-other": 653, "AAI-7095": 653, "AAI-9196": 608}
        )
        # Both span (12, 13); only one of them is a candidate.
        assert index.resolve(self.CATEGORY, "Khushi Kumari", 13).aai_id == "AAI-7095"


class TestRecoveringMatchNumbers:
    """A page that loses a match number must not lose the round with it."""

    def _bracket(self, numbers, per_round=8, tops=None):
        from extractors.archery.elimination.bracket import Entry, Marker, Match
        from extractors.archery.elimination.reader import CategoryBracket
        from extractors.archery.elimination.rounds import parse_round_label
        from extractors.archery.headings import EventHeading

        heading = EventHeading("SENIOR RECURVE MEN", "Male", "Recurve", "Senior", "70m")
        bracket = CategoryBracket(label="Recurve Men Senior", heading=heading)
        labels = ("1/8 EL", "1/4 EL", "Semi Final", "Finals")
        for position, number in enumerate(numbers):
            block = position // per_round
            top = float(tops[position]) if tops else float(position % per_round)
            entry = lambda n, t: Entry(band=0, top=t, bottom=t, page=1, name=n)
            bracket.matches.append(
                Match(
                    a=entry(f"A{position}", top),
                    b=entry(f"B{position}", top),
                    round=parse_round_label(labels[min(block, 3)]),
                    page=1,
                    band=block,
                    marker=None if number is None else Marker(top, number, True, 0.0),
                )
            )
        return bracket

    def test_a_round_printed_in_order_gives_back_two_gaps(self):
        from extractors.archery.elimination.records import (
            fill_missing_numbers,
            numbering_plan,
        )

        numbers = [n if n not in (19, 23) else None for n in range(1, 33)]
        bracket = self._bracket(numbers)
        plan = numbering_plan(bracket)
        assert plan is not None
        assert fill_missing_numbers(bracket, plan) == 2
        assert sorted(m.marker.number for m in bracket.matches) == list(range(1, 33))

    def test_a_round_printed_out_of_order_is_left_alone(self):
        """Ambaji prints its semi block across two sheets, out of number order."""
        from extractors.archery.elimination.records import (
            fill_missing_numbers,
            numbering_plan,
        )

        numbers = [n if n not in (19, 23) else None for n in range(1, 33)]
        # Swap two printed numbers so the page order contradicts the numbering.
        numbers[19 - 1], numbers[20 - 1] = numbers[20 - 1], numbers[19 - 1]
        bracket = self._bracket(numbers)
        plan = numbering_plan(bracket)
        assert fill_missing_numbers(bracket, plan) == 0

    def test_an_unnumbered_match_is_lower_bracket_once_the_main_ones_are_placed(self):
        """The column heading says "Semi", but both semi-finals are accounted for."""
        from extractors.archery.elimination.records import (
            _infer_placing_rounds,
            _round_name,
            mark_lower_bracket,
            numbering_plan,
        )

        numbers = [n if n != 22 else None for n in range(1, 33)]
        bracket = self._bracket(numbers)
        plan = numbering_plan(bracket)
        assert mark_lower_bracket(bracket, plan) == 1
        blank = next(m for m in bracket.matches if m.marker is None)
        assert blank.round.name == "Semi"  # what the column said
        assert _round_name(blank, {}, _infer_placing_rounds(bracket), plan) == "Lower bracket"

    def test_it_decides_nothing_while_a_main_bracket_number_is_missing(self):
        from extractors.archery.elimination.records import mark_lower_bracket, numbering_plan

        # M#17 is a semi-final and unaccounted for, so the blank could be it.
        numbers = [n if n != 17 else None for n in range(1, 33)]
        bracket = self._bracket(numbers)
        plan = numbering_plan(bracket)
        # The single-gap rule would fill it; check the deduction alone declines.
        assert mark_lower_bracket(bracket, plan) == 0


class TestOperatorExclusions:
    """An operator can take a match out as well as identify one."""

    def _decisions(self, tmp_path):
        from openpyxl import Workbook

        from extractors.archery.elimination.decisions import DECISION_COLUMNS, load_decisions

        path = tmp_path / "decisions.xlsx"
        wb = Workbook(); ws = wb.active
        ws.append(list(DECISION_COLUMNS))
        ws.append(("Dhron T Gupta", "", "Compound", "Men", "drop", "no identifier exists"))
        ws.append(("Samarth", "AAI-9234", "Recurve", "Men", "", "the Sub Junior of the two"))
        wb.save(path)
        return load_decisions(path)

    def test_a_dropped_name_is_reported_as_dropped(self, tmp_path):
        made = self._decisions(tmp_path)
        assert made.is_dropped("Dhron T Gupta", "Compound", "Male")
        assert not made.is_dropped("Samarth", "Recurve", "Male")

    def test_a_drop_row_needs_no_identifier(self, tmp_path):
        made = self._decisions(tmp_path)
        assert made.lookup("Dhron T Gupta", "Compound", "Male") == ""
        assert made.lookup("Samarth", "Recurve", "Male") == "AAI-9234"

    def test_a_drop_is_scoped_like_an_identification(self, tmp_path):
        """Named for compound men, so a recurve archer of that name stays."""
        made = self._decisions(tmp_path)
        assert not made.is_dropped("Dhron T Gupta", "Recurve", "Male")


class TestCompetitionAgeCategory:
    def test_the_youth_games_are_a_sub_junior_competition(self):
        from extractors.archery.headings import age_from_text

        assert age_from_text("KHELO INDIA YOUTH GAMES - 2025 held at Bhagalpur") == "Sub Junior"

    def test_youth_alone_carries_no_age(self):
        """This trial's draw is Junior and Cadet; its title merely names a Youth event."""
        from extractors.archery.headings import age_from_text

        title = (
            "Selection Trial for the Junior & Cadet (Recurve & Compound) Archers for "
            "the Asia Cup WRT Stage 2 & World Archery Youth Championship"
        )
        assert age_from_text(title) is None

    def test_a_title_naming_no_age_still_names_none(self):
        """The operator's rule stands: a bare heading is Senior, decided elsewhere."""
        from extractors.archery.headings import age_from_text

        assert age_from_text("FINAL NTPC NATIONAL RANKING ARCHERY TOURNAMENT") is None


class TestRepeatedShootOffs:
    """A tie shot can itself tie, and they shoot again.

    ``5,10,X`` is five set points, a first tie arrow of 10 that settled
    nothing, and a second of X that did. Every arrow is printed and the last
    one is the result. Read as anything but a score it becomes a block of text
    beside the name, and where it is printed to the left of the name it takes
    the name's place and the archer is dropped from their round.
    """

    @pytest.mark.parametrize(
        "text, value, decisive",
        [
            ("5,10,X", 5, "X"),
            ("5,10,10,9", 5, "9"),
            ("5,9", 5, "9"),
            ("145,10,X", 145, "X"),
        ],
    )
    def test_the_last_arrow_is_the_one_that_decided_it(self, text, value, decisive):
        score = parse_score(text)
        assert score is not None
        assert (score.value, score.shoot_off) == (value, decisive)

    def test_a_repeated_shoot_off_is_not_read_as_a_name(self):
        assert not looks_like_name("5,10,X")

    def test_the_archer_beside_one_is_still_read(self):
        """Raipur p21 prints the shoot-off left of the name it belongs to."""
        rows = [
            (40.0, [(100.0, "1/4 EL"), (260.0, "Semi Final")]),
            (55.0, [(105.0, "M#1")]),
            (70.0, [(50.0, "1"), (66.0, "Kalpana Regar"), (158.0, "Rajasthan"), (215.0, "5,10,X")]),
            (90.0, [(50.0, "8"), (66.0, "Beena Rao"), (158.0, "Punjab"), (215.0, "5,10,9")]),
        ]
        match = _read(rows).matches[0]
        assert {match.a.name, match.b.name} == {"Kalpana Regar", "Beena Rao"}
        assert match.a.score.shoot_off == "X"


class TestNamesBrokenByTheTextLayer:
    """A name broken apart matches no archer, so it takes no identifier."""

    @pytest.mark.parametrize(
        "printed, repaired",
        [
            # A lone capital heads the word after it, so the space closes.
            ("Madhura Shailendra D hamangaonkar", "Madhura Shailendra Dhamangaonkar"),
            ("Kshetrimayum Manglemsana D evi", "Kshetrimayum Manglemsana Devi"),
            # A capital ending a longer word heads the *next* word, which lost
            # it, so the space moves left. Closing it would make one word of
            # two and the archer would still match nothing: the roster has
            # "Madhuravarshini", not "MadhuravarshiniMuruganantham".
            ("Thirumuru Ganesh ManiR atnam", "Thirumuru Ganesh Mani Ratnam"),
            ("MadhuravarshiniM uruganantham", "Madhuravarshini Muruganantham"),
        ],
    )
    def test_a_word_split_in_the_middle_is_repaired(self, printed, repaired):
        from extractors.archery.elimination.bracket import _repair

        assert _repair(printed) == repaired

    @pytest.mark.parametrize(
        "name",
        [
            "T Chikitha",          # an initial, followed by a capital
            "B GOPICHANDU",        # the same
            "SHWETA SINGH haryana",  # all-capitals name, then a lower-case unit
            "Raj Aditi kumari",    # nothing stranded
            "L.R. Smaran Sarvesh",
        ],
    )
    def test_a_name_that_is_not_broken_is_left_alone(self, name):
        from extractors.archery.elimination.bracket import _repair

        assert _repair(name) == name
