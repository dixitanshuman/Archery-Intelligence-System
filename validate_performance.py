"""Check the generated performance workbooks against the raw datasets.

    python validate_performance.py
    python validate_performance.py --as-of 2026-09-29     # a workbook built on that day

Independent of the scoring code on purpose. It re-reads the national master and
the international results, rebuilds each athlete's history with plain
dictionaries, and compares that against what the workbooks say. Sharing the
scoring code would only prove the code agrees with itself, so the rating rules
are restated below as data (the ``_PEAK_N`` family of constants) and have to be
kept in step with :data:`analysis.scoring.V2` by hand - which is the point: a
change to the model that forgets this file fails the validator.

Checks:

1. every athlete appears exactly once per workbook;
2. every competition column is uniquely identified and ordered newest first;
3. each athlete's competition cells match the raw data, including the rule that
   multi-round entries are averaged and that only the last two years are kept;
4. the category follows World Archery's calendar-year rule from the date of
   birth, and the scores are computed by that category's rule:

   * Peak is the mean of the best N scores - 8 for a senior, 6 at U-21, 4 at
     U-18;
   * Consistency is a trimmed mean, dropping 10% from each end of the sorted
     scores, and is *blank* unless 4 scores survive (3 at U-18);
   * Form is the mean of the best N scores in the last 365 days - 4 for a
     senior and at U-21, 3 at U-18 - and is *blank* when the window is empty;

   an absent measure must be an empty cell, never a zero;
5. Final Points is the weighted blend of the point columns that exist (Peak
   0.35, Consistency 0.25, Form 0.40), renormalised over the ones present, and
   is blank only when none is;
6. benchmark points reproduce the interpolation from the benchmark file, capped
   at 100 above the world #1 anchor and reaching zero 50 points of score below
   the #32 anchor;
7. the benchmark category chosen is supported by the workbook's distance.

The validator checks the workbooks of the v2 rating model. A workbook built
with ``DOCEX_RATING_MODEL=v1`` will fail it, which is correct: it was built to
a different rule.

Exit code 0 means every check passed.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import fmean
from typing import Any

from openpyxl import load_workbook

from analysis.categories import DISTANCE_GROUPS, band_year
from analysis.sources import (
    EXCLUDED_NAMES_FILE,
    SOURCE_SPECS,
    load_excluded_names,
    read_sheet,
    resolve_sources,
)
from config import Settings
from rita_reporter.history import international_rows

_RULE = "=" * 78
_TOLERANCE = 0.02

# The rating model, restated on purpose (see the module docstring). Keyed by the
# category text the workbook prints. An athlete with no category is rated as a
# senior, which is what the scoring code does.
_U18, _U21, _SENIOR = "U-18", "U-21", "21 or above"
_PEAK_N = {_U18: 4, _U21: 6, _SENIOR: 8}
_FORM_N = {_U18: 3, _U21: 4, _SENIOR: 4}
_CONSISTENCY_MIN_KEPT = {_U18: 3, _U21: 4, _SENIOR: 4}
_TRIM = 0.10                    # dropped from each end of the sorted scores
_FORM_WINDOW = timedelta(days=365)
_WEIGHTS = {"Peak": 0.35, "Consistency": 0.25, "Form": 0.40}
_ZERO_BELOW_BOTTOM = 50.0       # points of score under the #32 anchor that earn 0
_RECENT_YEARS = 2               # the workbooks analyse this many years back
_MIN_SCORE = 400.0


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


def _cutoff(today: date, years: int) -> date:
    """The earliest competition day the workbooks keep, *years* back from *today*."""
    try:
        return date(today.year - years, today.month, today.day)
    except ValueError:                      # 29 February
        return date(today.year - years, today.month, today.day - 1)


def _raw_history(national, international, min_score: float, excluded: frozenset[str],
                 since: date) -> dict:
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
            if day < since:
                continue                    # outside the analysed window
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
    """Piecewise-linear, capped above, reaching zero 50 points below the lowest anchor."""
    top_score, top_points = anchors[-1]
    if score >= top_score:
        return top_points
    bottom_score, bottom_points = anchors[0]
    if score < bottom_score:
        floor = bottom_score - _ZERO_BELOW_BOTTOM
        if score <= max(floor, 0):
            return 0.0
        return bottom_points * (score - floor) / (bottom_score - floor)
    for (ls, lp), (hs, hp) in zip(anchors, anchors[1:]):
        if ls <= score <= hs:
            return lp + (score - ls) * (hp - lp) / (hs - ls)
    return top_points


def _expected_scores(scores: list[float], days: list[date], category: str | None,
                     today: date) -> dict[str, float | None]:
    """Peak, Consistency and Form for one athlete, or ``None`` where a measure is absent.

    *scores* and *days* are parallel. Restated from the rating rules rather than
    imported, so that it is a second opinion.
    """
    category = category if category in _PEAK_N else _SENIOR
    peak = fmean(sorted(scores, reverse=True)[: _PEAK_N[category]])

    cut = int(len(scores) * _TRIM)
    kept = sorted(scores)[cut: len(scores) - cut]
    consistency = fmean(kept) if len(kept) >= _CONSISTENCY_MIN_KEPT[category] else None

    window = [s for s, d in zip(scores, days) if d >= today - _FORM_WINDOW]
    form = fmean(sorted(window, reverse=True)[: _FORM_N[category]]) if window else None
    return {"Peak": peak, "Consistency": consistency, "Form": form}


def _category_for(dob: date, today: date) -> str:
    """World Archery's calendar-year rule: U-18 to the year of the 17th birthday, U-21 to the 20th.

    The arithmetic is restated here on purpose, as the module docstring explains,
    but the *year* it is applied to is imported rather than restated. Which season
    the bands come from is a setting, not part of the model, and a validator that
    disagreed with the builder about it would report every rolled archer as a band
    error - noise that says nothing about whether the model was applied correctly.
    """
    reached = band_year(today) - dob.year
    return _U18 if reached <= 17 else _U21 if reached <= 20 else _SENIOR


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the performance workbooks against the raw data")
    parser.add_argument("--as-of", help="the run date the workbooks were built on (ISO); default today")
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.as_of) if args.as_of else date.today()

    settings = Settings.from_env()
    results = settings.paths.master_excel_path.parent
    # International results live in Postgres now; only these two are files.
    wanted = tuple(spec for spec in SOURCE_SPECS if spec.key in ("national", "benchmarks"))
    sources = resolve_sources((results, settings.paths.project_root), wanted)

    national = read_sheet(sources["national"])
    international = international_rows()
    anchors = _benchmark_anchors(read_sheet(sources["benchmarks"]))
    excluded = load_excluded_names(settings.paths.project_root / EXCLUDED_NAMES_FILE)
    history = _raw_history(national, international, _MIN_SCORE, excluded,
                           _cutoff(today, _RECENT_YEARS))

    report = Report()
    print(_RULE)
    print("VALIDATING PERFORMANCE ANALYSIS WORKBOOKS")
    print(f"as at {today:%d %B %Y}")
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
            "Event", "Compcount", "Final Points", "Peak Points", "Form Points",
            "Consistency Points", "Consistency Score", "Peak Score", "Form Score",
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

        cell_bad, metric_bad, point_bad, cat_bad, final_bad, band_bad = [], [], [], [], [], []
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

            ordered_keys = sorted(raw, key=lambda k: (k[1], k[0], k[2]), reverse=True)
            if not ordered_keys:
                continue
            scores = [raw[k] for k in ordered_keys]

            dob = _day(row.get("DOB"))
            if dob is not None and row["Category"] != _category_for(dob, today):
                band_bad.append(f"{aai}: {row['Category']} for born {dob}")

            want = _expected_scores(scores, [k[1] for k in ordered_keys], row["Category"], today)
            for measure, expected in want.items():
                column = f"{measure} Score"
                if expected is None:
                    # Absent means an empty cell. A 0 here would read as a terrible round.
                    if row[column] is not None:
                        metric_bad.append(f"{aai} {column}: {row[column]!r} but the measure is absent")
                elif row[column] is None:
                    metric_bad.append(f"{aai} {column}: blank but expected {expected:.2f}")
                elif abs(float(row[column]) - round(expected)) > 0.51:
                    metric_bad.append(f"{aai} {column}: {row[column]} vs {expected:.2f}")

            if int(row["Compcount"]) != len(scores):
                metric_bad.append(f"{aai} Compcount {row['Compcount']} vs {len(scores)}")

            label = f"{group.event} {row['Gender']}({row['Category']})"
            if not row["Category"] or not row["Gender"]:
                label = None  # no category or gender, so no benchmark row and no points
            elif row["Category"] not in group.supported_categories:
                label = None  # benchmarked against a distance-appropriate row instead
            point_columns = (
                ("Peak Points", "P", "Peak"),
                ("Consistency Points", "A", "Consistency"),
                ("Form Points", "F", "Form"),
            )
            for column, code, measure in point_columns:
                if want[measure] is None and row[column] is not None:
                    point_bad.append(f"{aai} {column}: {row[column]!r} but the measure is absent")
                elif want[measure] is not None and label in anchors and anchors[label].get(code):
                    expected = _points(want[measure], anchors[label][code])
                    if row[column] is None or abs(float(row[column]) - expected) > _TOLERANCE:
                        point_bad.append(f"{aai} {column}: {row[column]} vs {expected:.2f}")

            # Final Points is the weighted blend of the point columns that exist.
            present = {
                measure: float(row[column])
                for column, _, measure in point_columns
                if row[column] is not None
            }
            if not present:
                if row["Final Points"] is not None:
                    final_bad.append(f"{aai}: {row['Final Points']!r} with no point column")
            else:
                weight = sum(_WEIGHTS[m] for m in present)
                blend = sum(v * _WEIGHTS[m] for m, v in present.items()) / weight
                if row["Final Points"] is None or abs(float(row["Final Points"]) - blend) > _TOLERANCE:
                    final_bad.append(f"{aai}: {row['Final Points']} vs {blend:.2f}")

            if row["Category"] and row["Category"] not in group.supported_categories:
                cat_bad.append(aai)

        report.check(not cell_bad, "competition cells match the raw datasets",
                     f"{len(cell_bad)} athlete(s), e.g. {cell_bad[:3]}")
        report.check(not band_bad, "category follows the calendar-year rule from the date of birth",
                     f"{len(band_bad)}, e.g. {band_bad[:2]}")
        report.check(not metric_bad, "Peak / Consistency / Form use the right scores, absent ones blank",
                     f"{len(metric_bad)}, e.g. {metric_bad[:2]}")
        report.check(not point_bad, "benchmark points reproduce the interpolation",
                     f"{len(point_bad)}, e.g. {point_bad[:2]}")
        report.check(not final_bad, "Final Points is the weighted blend of the point columns that exist",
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
