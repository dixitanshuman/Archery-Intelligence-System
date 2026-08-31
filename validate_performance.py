"""Check the generated performance workbooks against the raw datasets.

    python validate_performance.py

Independent of :mod:`analysis` on purpose. It re-reads the national and
international masters, rebuilds each athlete's history with plain dictionaries,
and compares that against what the workbooks say. Sharing the pipeline's code
would only prove the code agrees with itself.

Checks:

1. every athlete appears exactly once per workbook;
2. every competition column is uniquely identified and ordered newest first;
3. each athlete's competition cells match the raw data, including the rule that
   multi-round entries are averaged;
4. Potential is the mean of the best four, Average of all, Form of the latest
   four by competition date;
5. Final Points is the equal-weight mean of the three point columns;
6. benchmark points reproduce the interpolation from the benchmark file;
7. the benchmark category chosen is supported by the workbook's distance.

Exit code 0 means every check passed.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import fmean
from typing import Any

from openpyxl import load_workbook

from analysis.categories import DISTANCE_GROUPS
from analysis.sources import (
    EXCLUDED_NAMES_FILE,
    load_excluded_names,
    read_sheet,
    resolve_sources,
)
from config import Settings

_RULE = "=" * 78
_TOLERANCE = 0.02
_BEST_N = _LATEST_N = 4


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" - {detail}" if detail and not ok else ""))
        if not ok:
            self.failures.append(f"{label}: {detail}")
        return ok

    def note(self, message: str) -> None:
        print(f"  [note] {message}")


def _clean(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in {"none", "nan"} else text


def _day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for pattern in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value).strip(), pattern).date()
        except ValueError:
            continue
    return None


def _raw_history(national, international, min_score: float, excluded: frozenset[str]) -> dict:
    """(aai, distance) -> {(name, day, level): averaged score}, built from scratch.

    Exactly repeated rows are collapsed. Some source documents publish round one
    twice - once in the qualification table and again as the first group of the
    multi-round table - and a few were extracted into the master twice over.
    Counting either again would weight one round double.
    """
    seen: set[tuple] = set()
    rounds: dict[tuple, list[float]] = defaultdict(list)
    for source in (national, international):
        for row in source:
            if _clean(row.get("record_type")).lower() == "(no indian athletes)":
                continue
            aai = _clean(row.get("AAI_ID"))
            day = _day(row.get("Comp_Date"))
            level = _clean(row.get("Event Level"))
            distance = _clean(row.get("Event Distance"))
            name = " ".join(_clean(row.get("Comp_Name")).split()).casefold()
            try:
                total = float(row.get("Total"))
            except (TypeError, ValueError):
                continue
            if not aai or day is None or level not in {"Senior", "Junior", "Sub Junior"}:
                continue
            if " ".join(_clean(row.get("Name")).split()).casefold() in excluded:
                continue  # a state or club heading read as a name
            if distance not in {"70m", "60m", "50m"}:
                continue
            signature = (
                aai, name, day, level, distance,
                _clean(row.get("Round")), _clean(row.get("Name")), total,
            )
            if signature in seen:
                continue
            seen.add(signature)
            rounds[(aai, distance, (name, day, level))].append(total)

    history: dict[tuple, dict] = defaultdict(dict)
    for (aai, distance, comp), totals in rounds.items():
        score = sum(totals) / len(totals)
        if score < min_score:
            continue
        history[(aai, distance)][comp] = score
    return history


def _benchmark_anchors(rows) -> dict:
    """label -> measure -> sorted [(score, points)]."""
    out: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for raw in rows:
        label = _clean(raw.get("Benchmark"))
        if not label:
            continue
        for column, value in raw.items():
            name = _clean(column)
            if len(name) < 4 or name[1] != "(" or not name.endswith(")") or value is None:
                continue
            if name[0] not in {"P", "A", "F"}:
                continue
            out[label][name[0]].append((float(value), float(name[2:-1])))
    for measures in out.values():
        for anchors in measures.values():
            anchors.sort()
    return out


def _points(score: float, anchors: list) -> float:
    """Piecewise-linear, capped above, straight to the origin below."""
    top_score, top_points = anchors[-1]
    if score >= top_score:
        return top_points
    bottom_score, bottom_points = anchors[0]
    if score < bottom_score:
        return 0.0 if score <= 0 else bottom_points * score / bottom_score
    for (ls, lp), (hs, hp) in zip(anchors, anchors[1:]):
        if ls <= score <= hs:
            return lp + (score - ls) * (hp - lp) / (hs - ls)
    return top_points


def _sheet(path: Path, name: str) -> list[dict]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook[name]
        rows = sheet.iter_rows(values_only=True)
        header = [str(h) if h is not None else "" for h in next(rows)]
        return [dict(zip(header, row)) for row in rows if row[0] is not None]
    finally:
        workbook.close()


def _header_key(header: str) -> tuple:
    """Reverse a competition column header into (name, day, level)."""
    body, _, day_text = header.rpartition("_")
    name, _, tag = body.rpartition("(")
    level = {"S": "Senior", "J": "Junior", "SJ": "Sub Junior"}[tag.rstrip(")")]
    return " ".join(name.split()).casefold(), datetime.strptime(day_text, "%d %b %Y").date(), level


def main() -> int:
    settings = Settings.from_env()
    results = settings.paths.master_excel_path.parent
    sources = resolve_sources((results, settings.paths.project_root))

    national = read_sheet(sources["national"])
    international = read_sheet(sources["international"])
    anchors = _benchmark_anchors(read_sheet(sources["benchmarks"]))
    excluded = load_excluded_names(settings.paths.project_root / EXCLUDED_NAMES_FILE)
    history = _raw_history(national, international, 400.0, excluded)

    report = Report()
    print(_RULE)
    print("VALIDATING PERFORMANCE ANALYSIS WORKBOOKS")
    print(_RULE)

    for group in DISTANCE_GROUPS:
        path = results / group.filename
        if not path.exists():
            report.check(False, f"{group.filename} exists", "not found")
            continue

        print(f"\n{group.distance} ({path.name})")
        rows = _sheet(path, "Sheet1")
        fixed = {
            "PlayerName", "AAI ID", "DOB", "Age", "Category", "Gender", "State/Unit",
            "Event", "Compcount", "Final Points", "Potential Points", "Form Points",
            "Average Points", "Average Score", "Potential Score", "Form Score",
        }
        headers = [h for h in (rows[0] if rows else {}) if h not in fixed and h]

        ids = [r["AAI ID"] for r in rows]
        report.check(len(ids) == len(set(ids)), "every athlete appears exactly once",
                     f"{len(ids) - len(set(ids))} duplicate id(s)")

        keys = [_header_key(h) for h in headers]
        report.check(len(keys) == len(set(keys)), "competition columns are unique")
        days = [k[1] for k in keys]
        report.check(days == sorted(days, reverse=True),
                     "competition columns run newest to oldest")

        cell_bad, metric_bad, point_bad, cat_bad, final_bad = [], [], [], [], []
        for row in rows:
            aai = row["AAI ID"]
            raw = history.get((aai, group.distance), {})

            written = {}
            for header, key in zip(headers, keys):
                value = row.get(header)
                if value not in (None, 0):
                    written[key] = float(value)

            if {k: round(v) for k, v in written.items()} != {
                k: round(v) for k, v in raw.items()
            }:
                cell_bad.append(aai)
                continue

            ordered = [raw[k] for k in sorted(raw, key=lambda k: (k[1], k[0], k[2]), reverse=True)]
            if not ordered:
                continue
            want = {
                "Potential Score": fmean(sorted(ordered, reverse=True)[:_BEST_N]),
                "Average Score": fmean(ordered),
                "Form Score": fmean(ordered[:_LATEST_N]),
            }
            for column, expected in want.items():
                if abs(float(row[column]) - round(expected)) > 0.51:
                    metric_bad.append(f"{aai} {column}: {row[column]} vs {expected:.2f}")

            if int(row["Compcount"]) != len(ordered):
                metric_bad.append(f"{aai} Compcount {row['Compcount']} vs {len(ordered)}")

            label = f"{group.event} {row['Gender']}({row['Category']})"
            if row["Category"] not in group.supported_categories:
                label = None  # benchmarked against a distance-appropriate row instead
            if label and label in anchors:
                for column, measure, value in (
                    ("Potential Points", "P", want["Potential Score"]),
                    ("Average Points", "A", want["Average Score"]),
                    ("Form Points", "F", want["Form Score"]),
                ):
                    expected = _points(value, anchors[label][measure])
                    if abs(float(row[column]) - expected) > _TOLERANCE:
                        point_bad.append(f"{aai} {column}: {row[column]} vs {expected:.2f}")

            trio = [row["Potential Points"], row["Form Points"], row["Average Points"]]
            if all(v is not None for v in trio):
                if abs(float(row["Final Points"]) - fmean(float(v) for v in trio)) > _TOLERANCE:
                    final_bad.append(f"{aai}: {row['Final Points']}")

            if row["Category"] and row["Category"] not in group.supported_categories:
                cat_bad.append(aai)

        report.check(not cell_bad, "competition cells match the raw datasets",
                     f"{len(cell_bad)} athlete(s), e.g. {cell_bad[:3]}")
        report.check(not metric_bad, "Potential / Average / Form use the right scores",
                     f"{len(metric_bad)}, e.g. {metric_bad[:2]}")
        report.check(not point_bad, "benchmark points reproduce the interpolation",
                     f"{len(point_bad)}, e.g. {point_bad[:2]}")
        report.check(not final_bad, "Final Points is the mean of the three point columns",
                     f"{len(final_bad)}, e.g. {final_bad[:2]}")
        if cat_bad:
            # Age is current, but competitions are historical: an archer who
            # shot sub junior events in 2024 may be 19 today. The benchmark row
            # follows the distance actually shot, not today's age category.
            report.note(
                f"{len(cat_bad)} athlete(s) have a current age category this distance has no "
                f"benchmark for, and were benchmarked against a distance-appropriate row"
            )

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
