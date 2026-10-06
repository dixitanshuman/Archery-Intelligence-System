"""What an archer's header needs beyond their results.

World lines use the Consistency (A) anchors: the mean score that qualified 1st,
3rd, 8th and 32nd at world events (spec: "Reference lines").
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable

from database.connection import fetch_all, fetch_one
from webapp_publisher.categories import DEFAULT_BENCHMARK
from webapp_publisher.names import tidy_name

LINE_LABELS = {100: "World #1", 90: "#3", 75: "#8", 50: "#32"}

PEOPLE_SQL = """
    select aai_id, display_name, state_association, gender, date_of_birth
    from athletes where aai_id = any(%s)
"""
WORLD_RANKS_SQL = """
    select aai_id, category, rank, points, issued_on
    from wa_world_rankings where aai_id is not null
"""
ANCHORS_SQL = """
    select c.label, a.category_code, a.anchor, a.score
    from benchmark_anchors a join benchmark_categories c using (category_code)
    where a.measure = 'A'
"""
AS_OF_SQL = """
    select (select max(extracted_at) from source_documents) as national_as_of,
           (select max(start_date) from wa_competitions)      as world_as_of
"""


@dataclass(frozen=True, slots=True)
class Person:
    aai_id: str
    name: str
    state: str | None
    gender: str | None
    date_of_birth: date | None
    provisional: bool


@dataclass(frozen=True, slots=True)
class WorldLines:
    by_code: dict[str, list[dict]]
    code_by_label: dict[str, str]

    def for_category(self, key: str, benchmark_label: str | None) -> list[dict]:
        code = self.code_by_label.get(benchmark_label or "") or DEFAULT_BENCHMARK.get(key)
        return list(self.by_code.get(code, [])) if code else []


def world_lines(rows: Iterable[dict]) -> WorldLines:
    by_code: dict[str, list[tuple[int, float]]] = {}
    code_by_label: dict[str, str] = {}
    for row in rows:
        code_by_label[row["label"]] = row["category_code"]
        by_code.setdefault(row["category_code"], []).append((int(row["anchor"]), float(row["score"])))
    return WorldLines(
        by_code={code: [{"label": LINE_LABELS[a], "score": round(s, 1)}
                        for a, s in sorted(pairs, reverse=True) if a in LINE_LABELS]
                 for code, pairs in by_code.items()},
        code_by_label=code_by_label)


def load_people(ids: Iterable[str]) -> dict[str, Person]:
    rows = fetch_all(PEOPLE_SQL, (sorted(ids),))
    return {r["aai_id"]: Person(aai_id=r["aai_id"], name=tidy_name(r["display_name"]),
                                state=r["state_association"], gender=r["gender"],
                                date_of_birth=r["date_of_birth"],
                                provisional=r["aai_id"].startswith("PROV-"))
            for r in rows}


def load_world_ranks() -> dict[str, dict]:
    """AAI id -> the archer's best current world rank."""
    out: dict[str, dict] = {}
    for r in fetch_all(WORLD_RANKS_SQL):
        current = out.get(r["aai_id"])
        if current is None or r["rank"] < current["rank"]:
            out[r["aai_id"]] = {"category": r["category"], "rank": r["rank"],
                                "points": float(r["points"]), "issued_on": r["issued_on"].isoformat()}
    return out


def load_world_lines() -> WorldLines:
    return world_lines(fetch_all(ANCHORS_SQL))


def load_vbf_ids() -> frozenset[str]:
    """The squad, from the same workbook as Rita Reporter, by AAI id."""
    from rita_reporter.selection import vbf_roster
    roster, _source = vbf_roster()
    return frozenset(roster.ids)


def load_as_of() -> dict:
    return dict(fetch_one(AS_OF_SQL) or {})
