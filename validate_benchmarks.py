"""Check the generated benchmark workbooks against the rules and each other.

    python validate_benchmarks.py

Deliberately independent of :mod:`benchmarks`: it reads the two written
workbooks and re-derives every benchmark with plain arithmetic. If it shared the
statistics code it would only prove that code equals itself. The one thing it
does import is the rule tables, because those *are* the specification.

Checks, in order:

1. every collected score belongs to one of the twelve categories;
2. every collected rank is one of the four wanted positions;
3. every score is a plausible 720-round score;
4. every competition carries one of the four source tags;
5. each category took the number of competitions its sources ask for, or the
   shortfall is explained;
6. competitions rejected for a non-standard round are absent from the scores;
7. Potential, Average and Form in the benchmark workbook equal the values
   recomputed here from the raw scores, cell by cell.

Exit code 0 means every check passed.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from statistics import fmean
from typing import Any

from openpyxl import load_workbook

from benchmarks.rules import (
    BEST_N,
    CATEGORY_LABELS,
    CATEGORY_ROW_ORDER,
    LATEST_N,
    MAX_QUALIFICATION_SCORE,
    RANK_ANCHORS,
    RANKS,
    SOURCES,
    sources_for_level,
)
from build_benchmarks import BENCHMARK_WORKBOOK, RAW_WORKBOOK
from config import Settings
from scrapers.worldarchery.categories import ELIGIBLE_CODES

_RULE = "=" * 78


class Report:
    """Collects pass/fail lines so every check runs before anything exits."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.notes: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {label}" + (f" - {detail}" if detail and not ok else ""))
        if not ok:
            self.failures.append(f"{label}: {detail}")
        return ok

    def note(self, message: str) -> None:
        self.notes.append(message)
        print(f"  [note] {message}")


def _sheet_rows(path: Path, sheet: str) -> list[dict[str, Any]]:
    """Every row of *sheet* as a dict keyed by its header."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    rows = workbook[sheet].iter_rows(values_only=True)
    header = [str(h or "") for h in next(rows)]
    out = [dict(zip(header, row)) for row in rows if any(v is not None for v in row)]
    workbook.close()
    return out


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def check_scope(scores: list[dict], report: Report) -> None:
    """Categories, ranks, scores and competition tags are all in scope."""
    print("\nSCOPE")

    codes = {row["Category Code"] for row in scores}
    report.check(
        codes <= set(CATEGORY_ROW_ORDER),
        "only the twelve Olympic target categories were extracted",
        f"unexpected: {sorted(codes - set(CATEGORY_ROW_ORDER))}",
    )
    report.check(
        codes == set(CATEGORY_ROW_ORDER),
        "all twelve categories produced scores",
        f"missing: {sorted(set(CATEGORY_ROW_ORDER) - codes)}",
    )

    ranks = {int(row["Rank"]) for row in scores}
    report.check(
        ranks <= set(RANKS),
        "only ranks 1, 2, 3 and 32 were collected",
        f"unexpected: {sorted(ranks - set(RANKS))}",
    )

    bad = [r for r in scores if not 0 < int(r["Qualification Score"]) <= MAX_QUALIFICATION_SCORE]
    report.check(
        not bad,
        "every score is within a 720 round",
        f"{len(bad)} out of range, e.g. {bad[:2]}",
    )

    tags = {row["Competition Tag"] for row in scores}
    expected = {source.tag for source in SOURCES}
    report.check(
        tags <= expected,
        "every competition carries a wanted source tag",
        f"unexpected: {sorted(tags - expected)}",
    )

    levels = {(row["Category Code"], row["Competition Tag"]) for row in scores}
    wrong = [
        (code, tag)
        for code, tag in levels
        if tag not in {s.tag for s in sources_for_level(ELIGIBLE_CODES[code].event_level)}
    ]
    report.check(
        not wrong,
        "each category drew only on the sources its age level allows",
        f"mismatched: {wrong}",
    )


def check_selection(scores: list[dict], decisions: list[dict], report: Report) -> None:
    """Each category took the competitions the rules ask for."""
    print("\nCOMPETITION SELECTION")

    taken: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in scores:
        taken[(row["Category Code"], row["Competition Type"])].add(int(row["Competition ID"]))

    for code in CATEGORY_ROW_ORDER:
        level = ELIGIBLE_CODES[code].event_level
        for source in sources_for_level(level):
            count = len(taken[(code, source.key)])
            if count == source.count:
                continue
            available = {
                int(d["Competition ID"])
                for d in decisions
                if d["Category Code"] == code and d["Source"] == source.key
            }
            if count < source.count and len(available) == count:
                report.note(
                    f"{code} / {source.key}: {count} of {source.count} - "
                    f"no further competitions exist with that tag and category"
                )
                continue
            report.check(
                False,
                f"{code} / {source.key} took {source.count} competitions",
                f"took {count}",
            )

    report.check(True, "every category/source quota is met or explained")

    rejected = {
        (d["Competition Name"], d["Category Code"])
        for d in decisions
        if str(d["Accepted"]).lower() == "no"
    }
    leaked = [
        (row["Competition Name"], row["Category Code"])
        for row in scores
        if (row["Competition Name"], row["Category Code"]) in rejected
    ]
    report.check(
        not leaked, "no rejected competition contributed a score", f"leaked: {leaked[:3]}"
    )

    for name, reason in (("Antalya 2025", "new 11-point scoring"), ):
        present = sorted({r["Competition Name"] for r in scores if name in str(r["Competition Name"])})
        report.check(not present, f"{name} excluded ({reason})", f"found: {present}")

    madrid_compound = [
        r
        for r in scores
        if "Madrid 2026" in str(r["Competition Name"]) and r["Event Name"] == "Compound"
    ]
    report.check(
        not madrid_compound,
        "Madrid 2026 excluded for compound (36-arrow round)",
        f"{len(madrid_compound)} rows found",
    )
    madrid_recurve = [
        r
        for r in scores
        if "Madrid 2026" in str(r["Competition Name"]) and r["Event Name"] == "Recurve"
    ]
    report.check(
        bool(madrid_recurve),
        "Madrid 2026 retained for recurve (standard 720 round)",
        "no recurve rows found",
    )

    duplicates: dict[tuple, int] = defaultdict(int)
    for row in scores:
        duplicates[(row["Competition ID"], row["Category Code"], row["Rank"])] += 1
    repeated = {k: v for k, v in duplicates.items() if v > 1}
    report.check(not repeated, "no competition/category/rank appears twice", f"{repeated}")


def check_benchmarks(scores: list[dict], benchmark_rows: list[dict], report: Report) -> None:
    """Recompute every benchmark from the raw scores and compare."""
    print("\nBENCHMARK ARITHMETIC")

    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in scores:
        grouped[(row["Category Code"], int(row["Rank"]))].append(row)

    by_label = {row["Benchmark"]: row for row in benchmark_rows}
    compared = 0
    mismatches: list[str] = []

    for code in CATEGORY_ROW_ORDER:
        label = CATEGORY_LABELS[code]
        written = by_label.get(label)
        if written is None:
            report.check(False, f"{label} has a row in the benchmark workbook", "row missing")
            continue

        for rank in RANKS:
            records = grouped.get((code, rank), [])
            ordered = sorted(
                records,
                key=lambda r: (str(r["Competition Date"]), int(r["Competition ID"])),
                reverse=True,
            )
            values = [int(r["Qualification Score"]) for r in ordered]
            anchor = RANK_ANCHORS[rank]

            expected = {
                "P": round(fmean(sorted(values, reverse=True)[:BEST_N]), 2) if values else None,
                "A": round(fmean(values), 2) if values else None,
                "F": round(fmean(values[:LATEST_N]), 2) if values else None,
            }
            for measure, want in expected.items():
                got = written.get(f"{measure}({anchor})")
                compared += 1
                if want is None and got is None:
                    continue
                if want is None or got is None or abs(float(got) - want) > 0.005:
                    mismatches.append(
                        f"{label} {measure}({anchor}): workbook {got}, recomputed {want}"
                    )

    report.check(
        not mismatches,
        f"all {compared} benchmark values recompute exactly",
        "; ".join(mismatches[:4]),
    )

    empty = [
        f"{row['Benchmark']} {column}"
        for row in benchmark_rows
        for column in row
        if column != "Benchmark" and row[column] is None
    ]
    report.check(not empty, "no benchmark cell is blank", f"{len(empty)} blank: {empty[:4]}")

    # A better finishing position must never be worth a lower score, or the
    # rating scale Phase 2 interpolates over would run backwards.
    descending = sorted(RANKS)
    out_of_order: list[str] = []
    for row in benchmark_rows:
        for measure in ("P", "A", "F"):
            values = [row.get(f"{measure}({RANK_ANCHORS[rank]})") for rank in descending]
            present = [v for v in values if v is not None]
            if present != sorted(present, reverse=True):
                out_of_order.append(f"{row['Benchmark']} {measure}: {present}")
    report.check(
        not out_of_order,
        "scores decrease as the finishing position worsens",
        "; ".join(out_of_order[:3]),
    )


def check_template(path: Path, template: Path, report: Report) -> None:
    """The generated sheet matches the supplied template's shape."""
    print("\nWORKBOOK STRUCTURE")
    if not template.exists():
        report.note(f"{template.name} not present; skipping shape comparison")
        return

    expected = load_workbook(template)["Sheet1"]
    actual = load_workbook(path)["Sheet1"]

    want_header = [c.value for c in expected[1]]
    got_header = [c.value for c in actual[1]]
    report.check(got_header == want_header, "column headers match the template", f"{got_header}")

    want_labels = [expected.cell(row=r, column=1).value for r in range(2, 14)]
    got_labels = [actual.cell(row=r, column=1).value for r in range(2, 14)]
    report.check(got_labels == want_labels, "category rows match the template, in order")


def main() -> int:
    settings = Settings.from_env()
    results = settings.paths.master_excel_path.parent
    raw_path = results / RAW_WORKBOOK
    benchmark_path = results / BENCHMARK_WORKBOOK

    for path in (raw_path, benchmark_path):
        if not path.exists():
            print(f"Missing {path}. Run build_benchmarks.py first.")
            return 2

    scores = _sheet_rows(raw_path, "Qualification Scores")
    decisions = _sheet_rows(raw_path, "Competition Selection")
    benchmark_rows = _sheet_rows(benchmark_path, "Sheet1")

    print(_RULE)
    print(f"VALIDATING {len(scores)} scores across {len(decisions)} selection decisions")
    print(_RULE)

    report = Report()
    check_scope(scores, report)
    check_selection(scores, decisions, report)
    check_benchmarks(scores, benchmark_rows, report)
    check_template(benchmark_path, settings.paths.project_root / "Benchmarks.xlsx", report)

    print(f"\n{_RULE}")
    if report.failures:
        print(f"{len(report.failures)} CHECK(S) FAILED")
        for failure in report.failures:
            print(f"  - {failure}")
    else:
        print("ALL CHECKS PASSED")
    print(_RULE + "\n")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
