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
