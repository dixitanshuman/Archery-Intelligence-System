"""What the database looked like before and after, and whether that is right.

A refresh that exits zero has not necessarily worked. It has certainly not
worked if the national tables did not grow when a new competition was added, and
it has actively gone wrong if the international tables moved at all.

That second check is not hypothetical. A routine `build_database.py --refresh`
once deleted the entire international archive - 1.06 million elimination arrows,
2.1 million qualification arrows and every international result - because
`reset_database.py` truncates with ``cascade`` and `wa_athletes.athlete_id` was
a foreign key into `athletes`. The load afterwards reported success, because it
had never been asked to load them. Migrations `0014` and `0015` removed that
path; this is the assertion that it stays removed.

Nothing here writes. Every function reads counts and reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from database.connection import connect

__all__ = ["Snapshot", "take_snapshot", "compare", "Verdict"]

#: The national tables a new competition should move.
NATIONAL = (
    "competitions", "events", "athletes", "qualification_results",
    "elimination_matches", "final_ranks", "round_robin_matches",
    "round_robin_standings", "trial_standings",
)

#: The international tables a national refresh must not touch. Any change here
#: is a failure however healthy the rest of the run looks.
INTERNATIONAL = (
    "wa_competitions", "wa_events", "wa_athletes", "wa_qualification",
    "wa_elimination_matches", "wa_final_ranks", "wa_match_arrows",
    "wa_qualification_arrows",
)


@dataclass(slots=True)
class Snapshot:
    national: dict[str, int] = field(default_factory=dict)
    international: dict[str, int] = field(default_factory=dict)
    links: int = 0
    issues: dict[str, int] = field(default_factory=dict)
    ok: bool = True
    error: str = ""

    def total_national(self) -> int:
        return sum(self.national.values())


@dataclass(slots=True)
class Verdict:
    """Whether the refresh did what it should and nothing it should not."""

    passed: bool
    national_delta: dict[str, int] = field(default_factory=dict)
    international_delta: dict[str, int] = field(default_factory=dict)
    links_delta: int = 0
    new_issues: dict[str, int] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def take_snapshot() -> Snapshot:
    """Row counts on both sides, plus the roster links and open issues."""
    snapshot = Snapshot()
    try:
        with connect(readonly=True) as conn, conn.cursor() as cur:
            for table in NATIONAL:
                cur.execute(f"select count(*) as n from {table}")
                snapshot.national[table] = int(cur.fetchone()["n"])
            for table in INTERNATIONAL:
                cur.execute(f"select count(*) as n from {table}")
                snapshot.international[table] = int(cur.fetchone()["n"])
            cur.execute("select count(*) as n from wa_athletes "
                        "where aai_id is not null")
            snapshot.links = int(cur.fetchone()["n"])
            cur.execute("select code, count(*) as n from data_quality_issues "
                        "where resolved_at is null group by 1")
            snapshot.issues = {str(r["code"]): int(r["n"]) for r in cur.fetchall()}
    except Exception as exc:                            # noqa: BLE001
        snapshot.ok = False
        snapshot.error = str(exc)[:300]
    return snapshot


def compare(before: Snapshot, after: Snapshot, *,
            expect_growth: bool) -> Verdict:
    """Did the refresh do what it should, and nothing it should not?

    *expect_growth* says whether a new competition was added this run. When it
    was and nothing grew, the workbook was not actually updated and the run has
    silently done nothing - which must not be reported as success, and must not
    move a file into Complete.
    """
    verdict = Verdict(passed=True)

    if not (before.ok and after.ok):
        verdict.passed = False
        verdict.failures.append(
            f"could not read the database: {before.error or after.error}")
        return verdict

    # Compared over the tables both snapshots actually hold. Indexing blindly
    # raises KeyError on a partial snapshot, which turns a reporting step into
    # the thing that crashes the run - and it would do so *after* the refresh,
    # with the file not yet promoted and no verdict to explain why.
    def _delta(left: dict[str, int], right: dict[str, int],
               names: tuple[str, ...]) -> dict[str, int]:
        return {
            table: right[table] - left[table]
            for table in names
            if table in left and table in right and right[table] != left[table]
        }

    verdict.national_delta = _delta(before.national, after.national, NATIONAL)
    verdict.international_delta = _delta(before.international,
                                        after.international, INTERNATIONAL)

    missing = [t for t in NATIONAL + INTERNATIONAL
               if (t in before.national) != (t in after.national)
               or (t in before.international) != (t in after.international)]
    if missing:
        verdict.notes.append(
            "table(s) present in only one snapshot: " + ", ".join(missing))
    verdict.links_delta = after.links - before.links

    # The one that has actually gone wrong before.
    if verdict.international_delta:
        verdict.passed = False
        moved = ", ".join(f"{t} {d:+,}"
                          for t, d in verdict.international_delta.items())
        verdict.failures.append(
            f"the international archive changed during a national refresh: "
            f"{moved}. Migrations 0014/0015 exist to prevent exactly this.")
    if verdict.links_delta < 0:
        verdict.passed = False
        verdict.failures.append(
            f"{-verdict.links_delta} roster link(s) on wa_athletes were lost")

    if expect_growth and not verdict.national_delta:
        verdict.passed = False
        verdict.failures.append(
            "a document was extracted but no national table changed - the "
            "workbook was not updated, so nothing was really added")

    # Losing national rows is not automatically wrong: a corrected duplicate or
    # a dropped bad row is a real outcome. It is worth saying out loud, though.
    shrunk = {t: d for t, d in verdict.national_delta.items() if d < 0}
    if shrunk:
        verdict.notes.append(
            "national rows removed: "
            + ", ".join(f"{t} {d:+,}" for t, d in shrunk.items())
            + " - expected if a correction merged or dropped rows")

    verdict.new_issues = {
        code: count - before.issues.get(code, 0)
        for code, count in after.issues.items()
        if count > before.issues.get(code, 0)
    }
    if verdict.new_issues:
        verdict.notes.append(
            "new data-quality issues: "
            + ", ".join(f"{c} +{n}" for c, n in verdict.new_issues.items())
            + " - recorded, not fatal; query data_quality_issues")

    return verdict
