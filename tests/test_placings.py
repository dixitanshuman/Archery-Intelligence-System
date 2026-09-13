"""Deriving 4th to 16th from the placement matches a ranking tournament shoots."""

from __future__ import annotations

import sys

import pytest
from openpyxl import Workbook, load_workbook

import derive_placings as placings
from extractors.archery.competition import classify_competition

MATCH_COLUMNS = [
    "source_file", "source_sha256", "record_type", "record_index",
    "extracted_at", "run_id", "min_confidence", "Comp_Name", "Comp_Date",
    "Venue", "Gender", "Event Distance", "Event Level", "Event Name", "Round",
    "aai-id1", "archer1", "aai-id2", "archer2", "score 1", "score 2",
    "shoot-off", "shoot-off archer1", "shoot-off archer2", "aai-winner",
    "winner",
]
RANK_COLUMNS = [
    "source_file", "source_sha256", "record_type", "record_index",
    "extracted_at", "run_id", "min_confidence", "Comp_Name", "Comp_Date",
    "Venue", "Phase", "Event Name", "Event Level", "Event Distance", "Gender",
    "Category", "Position", "Athlete Name", "AAI ID", "Medal", "Page",
]

COMP = "4th NTPC National Ranking Archery Tournament"


def match(round_name: str, one: str, two: str, winner: str | None,
          *, comp: str = COMP) -> dict:
    return {
        "Comp_Name": comp, "Comp_Date": "2026-03-07", "Gender": "Male",
        "Event Level": "Senior", "Event Name": "Recurve", "Round": round_name,
        "archer1": one, "aai-id1": f"AAI-{abs(hash(one)) % 9000 + 1000}",
        "archer2": two, "aai-id2": f"AAI-{abs(hash(two)) % 9000 + 1000}",
        "winner": winner,
        "aai-winner": (f"AAI-{abs(hash(winner)) % 9000 + 1000}"
                       if winner else None),
    }


def rank(position: int, who: str, *, comp: str = COMP) -> dict:
    return {
        "Comp_Name": comp, "Comp_Date": "2026-03-07", "Gender": "Male",
        "Event Level": "Senior", "Event Name": "Recurve",
        "Position": position, "Athlete Name": who,
    }


@pytest.fixture
def book(tmp_path, monkeypatch):
    """Build a workbook, run the script over it, hand back what it wrote."""
    path = tmp_path / "Master_Results_Elimination.xlsx"

    def build(matches: list[dict], ranks: list[dict], argv: list[str]):
        wb = Workbook()
        ms = wb.active
        ms.title = "Matches"
        ms.append(MATCH_COLUMNS)
        for row in matches:
            ms.append([row.get(c) for c in MATCH_COLUMNS])
        rs = wb.create_sheet("Final Ranks")
        rs.append(RANK_COLUMNS)
        for row in ranks:
            rs.append([row.get(c) for c in RANK_COLUMNS])
        wb.save(path)
        wb.close()

        monkeypatch.setattr(placings, "PATH", path)
        monkeypatch.setattr(sys, "argv", ["derive_nrt_placings.py", *argv])
        code = placings.main()

        after = load_workbook(path)
        written = [
            dict(zip(RANK_COLUMNS, row))
            for row in after["Final Ranks"].iter_rows(min_row=2,
                                                      values_only=True)
        ]
        after.close()
        return code, written

    return build


class TestDerivation:
    def test_each_placement_match_decides_its_two_places(self, book) -> None:
        code, written = book(
            [match("5th-6th", "Winner", "Loser", "Winner")], [], [])
        assert code == 0
        placed = {r["Position"]: r["Athlete Name"] for r in written}
        assert placed == {5: "Winner", 6: "Loser"}

    def test_the_full_ladder(self, book) -> None:
        rounds = [
            ("Final", 1, 2), ("3rd-4th", 3, 4), ("5th-6th", 5, 6),
            ("7th-8th", 7, 8), ("9th-10th", 9, 10), ("11th-12th", 11, 12),
            ("13th-14th", 13, 14), ("15th-16th", 15, 16),
        ]
        _code, written = book(
            [match(name, f"W{hi}", f"L{lo}", f"W{hi}")
             for name, hi, lo in rounds], [], [])
        placed = {r["Position"]: r["Athlete Name"] for r in written}
        assert placed == {
            **{hi: f"W{hi}" for _n, hi, _lo in rounds},
            **{lo: f"L{lo}" for _n, _hi, lo in rounds},
        }

    def test_a_recorded_position_is_never_overwritten(self, book) -> None:
        """The printed column wins where it exists, whatever the bracket says."""
        _code, written = book(
            [match("5th-6th", "Winner", "Loser", "Winner")],
            [rank(5, "Someone Else")], [])
        at_five = [r["Athlete Name"] for r in written if r["Position"] == 5]
        assert at_five == ["Someone Else"]
        assert {r["Position"] for r in written} == {5, 6}

    def test_a_match_with_no_winner_decides_nothing(self, book) -> None:
        """A tie the document left open was settled by a shoot-off, not a total.

        Picking a winner here would invent the arrow that actually decided it.
        """
        _code, written = book(
            [match("5th-6th", "One", "Two", None)], [], [])
        assert written == []

    def test_one_archer_cannot_hold_two_places(self, book) -> None:
        _code, written = book(
            [match("9th-10th", "Krishna", "Other", "Krishna")],
            [rank(8, "Krishna")], [])
        assert [r["Position"] for r in written] == [8]

    def test_only_the_podium_carries_a_medal(self, book) -> None:
        _code, written = book(
            [match("Final", "Gold", "Silver", "Gold"),
             match("3rd-4th", "Bronze", "Fourth", "Bronze")], [], [])
        medals = {r["Position"]: r["Medal"] for r in written}
        assert medals == {1: "Gold", 2: "Silver", 3: "Bronze", 4: None}

    def test_a_selection_trial_is_settled_to_eighth(self, book) -> None:
        trial = "Selection Trial for the World Cup Stage - 4"
        _code, written = book(
            [match("5th-6th", "Winner", "Loser", "Winner", comp=trial),
             match("9th-10th", "Ninth", "Tenth", "Ninth", comp=trial)], [], [])
        assert {r["Position"] for r in written} == {5, 6}, "8 is the ceiling"

    def test_elsewhere_only_the_podium_is_recorded(self, book) -> None:
        """A 3rd-4th match decides fourth, and fourth is not wanted here."""
        champs = "44th NTPC Junior National Archery Championship"
        _code, written = book(
            [match("3rd-4th", "Bronze", "Fourth", "Bronze", comp=champs),
             match("5th-6th", "Fifth", "Sixth", "Fifth", comp=champs)], [], [])
        assert {r["Position"] for r in written} == {3}

    def test_all_types_lifts_the_ceiling(self, book) -> None:
        champs = "44th NTPC Junior National Archery Championship"
        _code, written = book(
            [match("5th-6th", "Winner", "Loser", "Winner", comp=champs)],
            [], ["--all-types"])
        assert {r["Position"] for r in written} == {5, 6}

    def test_dry_run_writes_nothing(self, book) -> None:
        _code, written = book(
            [match("5th-6th", "Winner", "Loser", "Winner")], [], ["--dry-run"])
        assert written == []


class TestMapping:
    def test_every_round_decides_consecutive_places_winner_first(self) -> None:
        for round_name, (high, low) in placings.FROM_MATCH.items():
            assert low == high + 1, round_name
            assert high % 2 == 1, f"{round_name} should start on an odd place"

    def test_the_ladder_is_unbroken_to_sixteenth(self) -> None:
        decided = sorted(p for pair in placings.FROM_MATCH.values()
                         for p in pair)
        assert decided == list(range(1, 17))

    def test_how_deep_each_kind_of_competition_goes(self) -> None:
        deep = {
            "4th NTPC National Ranking Archery Tournament": 16,
            "FINAL NTPC NATIONAL RANKING ARCHERY TOURNAMENT": 16,
            "Final NTPC Khelo India National Ranking for Women": 16,
            "1st NTPC Khelo India National Ranking for Women": 16,
            "Selection Trial for the World Cup Stage - 4": 8,
            "44th NTPC Junior National Archery Championship": 3,
            "38th National Games": 3,
        }
        for name, expected in deep.items():
            got = placings.CEILING.get(classify_competition(name),
                                       placings.DEFAULT_CEILING)
            assert got == expected, name


def _jaipur(extra_matches: list[dict] = (), extra_ranks: list[dict] = ()):
    """The shape of 1st NTPC Jaipur 2025 Compound Women Junior: the top eight
    agree with their labels, and from the 9th-10th match down the published
    ranking has closed a gap, so each archer is recorded one place higher."""
    matches = [
        match("5th-6th", "Fifth", "Sixth", "Fifth"),
        match("7th-8th", "Seventh", "Eighth", "Seventh"),
        match("9th-10th", "Sharanya", "Shivani", "Sharanya"),
        match("11th-12th", "Akshata", "Chetna", "Akshata"),
        *extra_matches,
    ]
    ranks = [
        rank(5, "Fifth"), rank(6, "Sixth"), rank(7, "Seventh"),
        rank(8, "Sharanya"), rank(9, "Shivani"),
        rank(10, "Akshata"), rank(11, "Chetna"),
        *extra_ranks,
    ]
    return matches, ranks


class TestClosedGaps:
    """The operator's decision of 2026-09-14: a round keeps its draw label, and
    a ranking that closes the gap left by an absent or disqualified archer is
    not a disagreement with it."""

    def test_the_shifted_ranking_is_reported_once_and_not_as_disagreements(
            self, book, capsys) -> None:
        matches, ranks = _jaipur()
        book(matches, ranks, ["--dry-run"])
        out = capsys.readouterr().out
        assert "1 event(s) whose published ranking closes a gap" in out
        assert "from 9" in out
        assert "contradiction" not in out

    def test_no_place_is_derived_below_the_gap(self, book) -> None:
        """The 13th-14th match is the draw's; its archers finished 12th and
        13th, so writing them 13th and 14th would be wrong by one."""
        matches, ranks = _jaipur([match("13th-14th", "Ekta", "Nidhi", "Ekta")])
        _code, written = book(matches, ranks, [])
        assert {r["Athlete Name"] for r in written} == {
            "Fifth", "Sixth", "Seventh", "Sharanya", "Shivani", "Akshata", "Chetna"}

    def test_places_above_the_gap_are_still_derived(self, book) -> None:
        matches, ranks = _jaipur([match("3rd-4th", "Bronze", "Fourth", "Bronze")])
        _code, written = book(matches, ranks, [])
        placed = {r["Position"]: r["Athlete Name"] for r in written}
        assert (placed[3], placed[4]) == ("Bronze", "Fourth")

    def test_nothing_recorded_is_changed(self, book) -> None:
        matches, ranks = _jaipur()
        _code, written = book(matches, ranks, ["--overwrite-disagreements"])
        placed = {r["Position"]: r["Athlete Name"] for r in written}
        assert (placed[8], placed[9], placed[10], placed[11]) == (
            "Sharanya", "Shivani", "Akshata", "Chetna")


class TestWhatIsNotAGap:
    def pairs(self, *matches: tuple[str, int, str, str]):
        """(round, winner label position, winner, loser)"""
        return [(r, [(p, w, None), (p + 1, l, None)]) for r, p, w, l in matches]

    def test_a_swapped_winner_is_not_a_gap(self) -> None:
        """Puri 2025: the page ranks Bhagwan Das 13th and Priyansh 14th, and
        the bracket names Priyansh the winner. Opposite directions."""
        pairs = self.pairs(("13th-14th", 13, "Priyansh", "Bhagwan Das"))
        recorded = {13: ("Bhagwan Das", None), 14: ("Priyansh", None)}
        assert placings.closed_gap(pairs, recorded) is None

    def test_one_archer_a_place_off_is_not_enough(self) -> None:
        """Could as easily be a misplaced name; it stays a contradiction."""
        pairs = self.pairs(("9th-10th", 9, "Krishna", "Other"))
        assert placings.closed_gap(pairs, {8: ("Krishna", None)}) is None

    def test_a_ranking_cannot_close_a_gap_downward(self) -> None:
        pairs = self.pairs(("9th-10th", 9, "Winner", "Loser"))
        recorded = {10: ("Winner", None), 11: ("Loser", None)}
        assert placings.closed_gap(pairs, recorded) is None

    def test_a_shift_cannot_shrink_further_down(self) -> None:
        """Vacancies above a place only accumulate."""
        pairs = self.pairs(("9th-10th", 9, "A", "B"), ("11th-12th", 11, "C", "D"))
        recorded = {7: ("A", None), 8: ("B", None), 10: ("C", None), 11: ("D", None)}
        assert placings.closed_gap(pairs, recorded) is None

    def test_an_agreeing_event_has_no_gap(self) -> None:
        pairs = self.pairs(("9th-10th", 9, "A", "B"))
        assert placings.closed_gap(pairs, {9: ("A", None), 10: ("B", None)}) is None

    def test_the_id_decides_before_the_name(self) -> None:
        """The ranking column prints shorter names than the bracket."""
        pairs = [("9th-10th", [(9, "VINAYA BABA NARNAWARE", "AAI-1"),
                               (10, "Other Archer", "AAI-2")])]
        recorded = {8: ("VINAYA BABA", "AAI-1"), 9: ("Other", "AAI-2")}
        assert placings.closed_gap(pairs, recorded) == 9


def _aai(name: str) -> str:
    """The id match() gives an archer, so a recorded row can carry the same."""
    return f"AAI-{abs(hash(name)) % 9000 + 1000}"


TRIAL = "Selection Trial for the World Cup Stage - 4"


class TestTrialStandings:
    """A selection trial's final rank is its combined standing - a different
    order from its bracket by design - so it is not compared against the
    bracket. Measured on the real master: 226 of 241 reported disagreements."""

    def standing(self, position: int, who: str) -> dict:
        return {**rank(position, who, comp=TRIAL), "AAI ID": _aai(who),
                "record_type": placings.TRIAL_STANDING}

    def test_a_standing_is_not_reported_as_a_disagreement(self, book, capsys) -> None:
        """Atanu Das finished second in the trial and lost a bracket match."""
        book([match("Final", "Dhiraj", "Yashdeep", "Dhiraj", comp=TRIAL)],
             [self.standing(1, "Dhiraj"), self.standing(2, "Atanu Das")],
             ["--dry-run"])
        assert "held by a different archer" not in capsys.readouterr().out

    def test_a_standing_is_never_written_over(self, book) -> None:
        """Still held: excluded from the comparison, not from the ranking."""
        _code, written = book(
            [match("Final", "Dhiraj", "Yashdeep", "Dhiraj", comp=TRIAL)],
            [self.standing(1, "Dhiraj"), self.standing(2, "Atanu Das")],
            ["--overwrite-disagreements"])
        placed = {r["Position"]: r["Athlete Name"] for r in written}
        assert placed == {1: "Dhiraj", 2: "Atanu Das"}

    def test_a_trial_without_a_standing_is_still_compared(self, book, capsys) -> None:
        """Its rows came from the bracket, so they describe the bracket."""
        bracket_row = {**rank(2, "Atanu Das", comp=TRIAL), "AAI ID": _aai("Atanu Das"),
                       "record_type": "Elimination Ranks"}
        book([match("Final", "Dhiraj", "Yashdeep", "Dhiraj", comp=TRIAL)],
             [bracket_row], ["--dry-run"])
        assert "held by a different archer" in capsys.readouterr().out

    def test_the_label_is_the_one_the_trial_stage_writes(self) -> None:
        import apply_trial_final_ranks
        assert placings.TRIAL_STANDING == apply_trial_final_ranks.RECORD_TYPE == "Trial Standing"
