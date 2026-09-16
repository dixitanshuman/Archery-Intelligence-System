"""World Witcher's command line: arguments, what it prints, how it exits."""

from __future__ import annotations

from datetime import date

import pytest

from database.world_rankings import NEW, UNCHANGED
from world_witcher.__main__ import main
from world_witcher.runner import REFUSED, ListOutcome, RunReport, StatusLine

ISSUE = date(2026, 9, 14)


class StubWitcher:
    def __init__(self, report: RunReport | None = None,
                 lines: list[StatusLine] | None = None) -> None:
        self.report = report or RunReport(lists=[ListOutcome("RM", UNCHANGED, ISSUE, 1352)])
        self.lines = lines or []
        self.runs: list[dict] = []
        self.statuses = 0

    def run(self, *, dry_run=False, local_only=False):
        self.runs.append({"dry_run": dry_run, "local_only": local_only})
        self.report.dry_run = dry_run
        return self.report

    def status(self):
        self.statuses += 1
        return self.lines


def test_a_clean_run_exits_zero(capsys) -> None:
    witcher = StubWitcher()
    assert main([], witcher=witcher) == 0
    out = capsys.readouterr().out
    assert "Recurve Men" in out and "2026-09-14" in out and "1,352" in out
    assert "SUCCESS" in out
    assert witcher.runs == [{"dry_run": False, "local_only": False}]


def test_a_refused_list_exits_one_and_says_why(capsys) -> None:
    report = RunReport(lists=[ListOutcome("CW", REFUSED, ISSUE, 12, "taken for a truncated response")])
    assert main([], witcher=StubWitcher(report)) == 1
    out = capsys.readouterr().out
    assert "truncated" in out and "ATTENTION NEEDED" in out


def test_dry_run_and_local_only_reach_the_run() -> None:
    witcher = StubWitcher()
    main(["--dry-run"], witcher=witcher)
    main(["--local-only"], witcher=witcher)
    assert witcher.runs == [{"dry_run": True, "local_only": False},
                            {"dry_run": False, "local_only": True}]


def test_a_dry_run_says_nothing_was_stored(capsys) -> None:
    report = RunReport(lists=[ListOutcome("RM", NEW, ISSUE, 1352)])
    main(["--dry-run"], witcher=StubWitcher(report))
    assert "nothing stored" in capsys.readouterr().out


def test_status_flags_a_newer_published_issue(capsys) -> None:
    lines = [StatusLine("RM", date(2026, 9, 7), 1350, ISSUE),
             StatusLine("RW", ISSUE, 884, ISSUE)]
    witcher = StubWitcher(lines=lines)
    assert main(["--status"], witcher=witcher) == 0
    out = capsys.readouterr().out
    assert witcher.statuses == 1 and witcher.runs == []
    rm, rw = [line for line in out.splitlines() if "Recurve" in line]
    assert "newer issue available" in rm
    assert "newer issue available" not in rw


def test_status_and_dry_run_cannot_be_combined() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--status", "--dry-run"], witcher=StubWitcher())
    assert exit_info.value.code == 2
