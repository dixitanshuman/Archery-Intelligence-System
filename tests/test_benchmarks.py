"""Tests for benchmark selection, round validation and statistics.

Everything here runs offline against a stub API. The rules the benchmark rests
on - only ranks 1/2/3/32, only standard 720 rounds, "the last N *valid*
competitions" - are exactly the ones that would fail silently in production, so
they are pinned with the real shapes the live feed returns.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook

from benchmarks.discovery import CompetitionCatalogue
from benchmarks.extraction import ScoreRecord, extract_category
from benchmarks.pipeline import BenchmarkPipeline
from benchmarks.rounds import classify_round
from benchmarks.rules import (
    CATEGORY_LABELS,
    CATEGORY_ROW_ORDER,
    RANK_ANCHORS,
    RANKS,
    CompetitionSource,
)
from benchmarks.statistics import MEASURES, compute_benchmarks
from benchmarks.workbook import benchmark_columns, write_benchmark_workbook
from scrapers.worldarchery.api import Competition
from scrapers.worldarchery.categories import ELIGIBLE_CODES

SENIOR_LEVEL = "Senior"


# ---------------------------------------------------------------------------
# Stub API
# ---------------------------------------------------------------------------


def _standard_ends(arrows_per_end: int = 6, ends: int = 6, face: str = "10") -> list[dict]:
    return [{"End": n, "Arrows": [face] * arrows_per_end} for n in range(1, ends + 1)]


def _scorecard(distances: int, face: str = "10") -> list[dict]:
    return [
        {"Distance": d, "Score": 360, "Ends": _standard_ends(face=face)}
        for d in range(1, distances + 1)
    ]


def _standings(field_size: int, top: int = 690) -> list[dict]:
    return [
        {
            "Rnk": rank,
            "Score": top - rank,
            "Athlete": {"Id": str(1000 + rank), "GName": f"A{rank}", "FName": "B", "NOC": "KOR"},
        }
        for rank in range(1, field_size + 1)
    ]


class StubApi:
    """Serves canned standings and scorecards; counts what was asked for."""

    def __init__(self, standings=None, scorecards=None, gold_header: str = "X"):
        self._standings = standings or {}
        self._scorecards = scorecards or {}
        self._gold_header = gold_header
        self.requested: list[tuple[int, str]] = []

    def qualification_block(self, competition_id: int, category: str) -> dict:
        self.requested.append((competition_id, category))
        results = self._standings.get((competition_id, category), _standings(64))
        return {"Code": category, "GoldHeader": self._gold_header, "Results": results}

    def arrows(self, competition_id: int, category: str, athlete_id: str) -> list[dict]:
        return self._scorecards.get((competition_id, category), _scorecard(2))


def _competition(comp_id: int, start: str, tag: str, categories: tuple[str, ...]) -> Competition:
    return Competition(
        id=comp_id,
        name=f"Comp {comp_id}",
        start=start,
        place="Somewhere",
        country="Nowhere",
        categories=categories,
        level="World Cup",
        sub_level=tag,
    )


# ---------------------------------------------------------------------------
# Round validation
# ---------------------------------------------------------------------------


def test_two_distances_of_36_tens_is_a_720_round():
    api = StubApi()
    check = classify_round(api, 1, "RM", {"GoldHeader": "X"}, _standings(64))
    assert check
    assert check.arrows == 72
    assert check.max_arrow_value == 10


def test_single_36_arrow_distance_is_rejected():
    """Madrid 2026 compound: one distance, 358 out of 360, not a 720 round."""
    api = StubApi(scorecards={(1, "CM"): _scorecard(1)})
    check = classify_round(api, 1, "CM", {"GoldHeader": "X"}, _standings(64, top=360))
    assert not check
    assert "36 arrows" in check.reason


def test_eleven_point_faces_are_rejected():
    """Antalya 2025: an 11-point inner ring is a different scoring system."""
    api = StubApi(scorecards={(1, "RM"): _scorecard(1, face="11")})
    check = classify_round(api, 1, "RM", {"GoldHeader": "11"}, _standings(64, top=589))
    assert not check
    assert "11" in check.reason


def test_falls_back_to_the_standings_header_without_a_scorecard():
    api = StubApi(scorecards={(1, "RM"): []}, gold_header="11")
    check = classify_round(api, 1, "RM", {"GoldHeader": "11"}, _standings(64))
    assert not check
    assert check.evidence == "standings header"


def test_no_results_is_not_a_valid_round():
    assert not classify_round(StubApi(), 1, "RM", {}, [])


# ---------------------------------------------------------------------------
# Rank filtering
# ---------------------------------------------------------------------------


def test_only_the_anchor_ranks_are_kept():
    api = StubApi()
    competition = _competition(1, "2025-01-01", "World Cup Stage", ("RM",))
    extraction = extract_category(api, competition, ELIGIBLE_CODES["RM"], "World Cup")
    assert [r.rank for r in extraction.records] == list(RANKS) == [1, 3, 8, 32]


def test_a_short_field_reports_rank_32_as_missing_but_still_counts():
    api = StubApi(standings={(1, "CU18W"): _standings(20)})
    competition = _competition(1, "2025-01-01", "World Archery Youth Championships", ("CU18W",))
    extraction = extract_category(api, competition, ELIGIBLE_CODES["CU18W"], "Youth")
    assert [r.rank for r in extraction.records] == [1, 3, 8]
    assert extraction.missing_ranks == (32,)
    assert extraction.usable


def test_a_zero_score_is_a_withdrawal_not_a_result():
    standings = _standings(64)
    standings[2]["Score"] = 0          # third place, which is an anchor rank
    api = StubApi(standings={(1, "RM"): standings})
    competition = _competition(1, "2025-01-01", "World Cup Stage", ("RM",))
    extraction = extract_category(api, competition, ELIGIBLE_CODES["RM"], "World Cup")
    assert [r.rank for r in extraction.records] == [1, 8, 32]


# ---------------------------------------------------------------------------
# Selection: "the last N valid competitions"
# ---------------------------------------------------------------------------


def test_a_rejected_competition_does_not_consume_the_quota():
    """An invalid round is skipped over, and the walk reaches one further back."""
    tag = "World Cup Stage"
    competitions = [
        _competition(cid, f"202{5 - i}-06-01", tag, ("RM",))
        for i, cid in enumerate([90, 91, 92, 93])
    ]
    # The newest competition ran a single 36-arrow distance.
    api = StubApi(scorecards={(90, "RM"): _scorecard(1)})
    catalogue = CompetitionCatalogue(api, competitions=competitions)
    source = CompetitionSource("World Cup", tag, 2, frozenset({SENIOR_LEVEL}))

    pipeline = BenchmarkPipeline(api=api, catalogue=catalogue, progress=False)
    result = pipeline.run(categories=())  # no categories; drive _collect directly
    pipeline._collect(source, "RM", result)  # noqa: SLF001 - exercising one source

    taken = [d.competition_id for d in result.decisions if d.accepted]
    assert taken == [91, 92], "should skip the invalid stage and take the next two"
    assert not result.shortfalls


def test_validity_is_decided_per_category():
    """Madrid 2026 shape: recurve valid, compound not, at the same competition."""
    tag = "World Cup Stage"
    competitions = [_competition(90, "2026-07-07", tag, ("RM", "CM"))]
    api = StubApi(scorecards={(90, "CM"): _scorecard(1)})
    catalogue = CompetitionCatalogue(api, competitions=competitions)

    assert classify_round(api, 90, "RM", {"GoldHeader": "X"}, _standings(64))
    assert not classify_round(api, 90, "CM", {"GoldHeader": "X"}, _standings(64))
    assert catalogue.candidates(
        CompetitionSource("World Cup", tag, 12, frozenset({SENIOR_LEVEL})), "CM"
    ) == competitions


def test_a_category_the_competition_never_ran_is_not_a_candidate():
    catalogue = CompetitionCatalogue(
        StubApi(), competitions=[_competition(1, "2024-07-25", "Summer Olympic Games", ("RM", "RW"))]
    )
    source = CompetitionSource("Olympics", "Summer Olympic Games", 3, frozenset({SENIOR_LEVEL}))
    assert catalogue.candidates(source, "RM")
    assert not catalogue.candidates(source, "CM"), "no compound at the Olympics"


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


def _record(score: int, date: str, rank: int = 1, code: str = "RM") -> ScoreRecord:
    return ScoreRecord(
        competition_id=hash((score, date)) % 10_000,
        competition_name="Comp",
        competition_date=date,
        competition_year=int(date[:4]),
        competition_type="World Cup",
        competition_tag="World Cup Stage",
        venue="Somewhere",
        category_code=code,
        event_level="Senior",
        event_name="Recurve",
        gender="Male",
        rank=rank,
        qualification_score=score,
        athlete_name="A",
        athlete_noc="KOR",
        athlete_id="1",
        field_size=64,
    )


def test_peak_consistency_and_form_match_the_worked_example():
    """The brief's example: 684 682 687 680 685 688 686."""
    scores = [684, 682, 687, 680, 685, 688, 686]
    dates = [f"2020-01-{day:02d}" for day in range(1, len(scores) + 1)]
    records = [_record(s, d) for s, d in zip(scores, dates)]

    benchmark = compute_benchmarks(records)["RM"].by_rank[1]

    # Best four: 688 687 686 685
    assert benchmark.peak == pytest.approx(686.5)
    assert benchmark.consistency == pytest.approx(round(sum(scores) / len(scores), 2))
    # Latest four by date: 680 685 688 686
    assert benchmark.form == pytest.approx(684.75)
    assert benchmark.sample_size == 7
    assert not benchmark.short_sample


def test_value_still_keys_on_the_stored_measure_codes():
    """P, A and F are the workbook's and the database's contract; the names moved, the codes did not."""
    scores = [684, 682, 687, 680, 685, 688, 686]
    records = [_record(s, f"2020-01-{day:02d}") for day, s in enumerate(scores, start=1)]
    benchmark = compute_benchmarks(records)["RM"].by_rank[1]
    # Three different numbers, so a swapped pair of codes cannot pass.
    assert (benchmark.value("P"), benchmark.value("A"), benchmark.value("F")) == (
        pytest.approx(686.5), pytest.approx(round(sum(scores) / 7, 2)), pytest.approx(684.75))
    assert len({benchmark.value("P"), benchmark.value("A"), benchmark.value("F")}) == 3
    assert not hasattr(benchmark, "potential") and not hasattr(benchmark, "average")
    assert [name for _, name in MEASURES] == ["Peak", "Consistency", "Form"]
    assert [code for code, _ in MEASURES] == ["P", "A", "F"]


def test_form_follows_competition_date_not_input_order():
    records = [
        _record(600, "2019-01-01"),
        _record(700, "2025-01-01"),
        _record(610, "2020-01-01"),
        _record(690, "2024-01-01"),
        _record(620, "2021-01-01"),
    ]
    benchmark = compute_benchmarks(records)["RM"].by_rank[1]
    # Latest four: 2025, 2024, 2021, 2020 -> 700 690 620 610
    assert benchmark.form == pytest.approx(655.0)
    assert benchmark.scores[0] == 700, "scores are stored newest first"


def test_a_sample_shorter_than_the_window_is_flagged_not_padded():
    benchmark = compute_benchmarks([_record(690, "2025-01-01"), _record(680, "2024-01-01")])[
        "RM"
    ].by_rank[1]
    assert benchmark.short_sample
    assert benchmark.peak == pytest.approx(685.0)
    assert benchmark.form == pytest.approx(685.0)
    assert benchmark.sample_size == 2


def test_a_rank_with_no_scores_yields_blanks_rather_than_zero():
    benchmark = compute_benchmarks([_record(690, "2025-01-01")])["RM"].by_rank[32]
    assert benchmark.peak is None and benchmark.consistency is None and benchmark.form is None
    assert benchmark.sample_size == 0


# ---------------------------------------------------------------------------
# Workbook
# ---------------------------------------------------------------------------


def test_generated_workbook_keeps_the_template_row_order(tmp_path: Path):
    """The twelve category rows still match the supplied workbook exactly.

    Its *header* deliberately no longer does. `Benchmarks.xlsx` was supplied
    against the original anchor set, and the 2026 revision retired 95 for 75
    and moved the rank behind it from second place to eighth. Asserting the old
    header would pin the code to a superseded specification; the rows are what
    the template still governs, and the header is checked against the rules
    instead - see `test_column_headers_are_derived_from_the_rules`.
    """
    template = Path(__file__).resolve().parent.parent / "Benchmarks.xlsx"
    if not template.exists():  # pragma: no cover - template is part of the repo
        pytest.skip("Benchmarks.xlsx template not present")

    expected = load_workbook(template)["Sheet1"]
    expected_labels = [expected.cell(row=r, column=1).value for r in range(2, 14)]

    path = write_benchmark_workbook(
        compute_benchmarks([_record(690, "2025-01-01")]), tmp_path / "out.xlsx"
    )
    actual = load_workbook(path)["Sheet1"]

    assert [actual.cell(row=r, column=1).value for r in range(2, 14)] == expected_labels
    assert [c.value for c in actual[1]] == list(benchmark_columns())


def test_column_headers_are_derived_from_the_rules():
    columns = benchmark_columns()
    assert columns[0] == "Benchmark"
    assert len(columns) == 1 + 3 * len(RANKS)
    for rank in RANKS:
        assert f"P({RANK_ANCHORS[rank]})" in columns


def test_every_category_has_a_row_and_a_label():
    assert len(CATEGORY_ROW_ORDER) == 12
    assert set(CATEGORY_ROW_ORDER) == set(ELIGIBLE_CODES)
    assert all(CATEGORY_LABELS[code] for code in CATEGORY_ROW_ORDER)
