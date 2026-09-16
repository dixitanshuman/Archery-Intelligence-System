"""One World Witcher run: fetch the four lists, check, compare, store, mirror.

Orchestration only. The request is :meth:`WorldArcheryApi.world_rankings`, the
checks and rows are :mod:`scrapers.worldarchery.world_rankings`, the storing is
:mod:`database.world_rankings`, and the mirror is Data Singh.

**Each list stands alone.** A list that cannot be fetched, fails a check or
cannot be stored is reported, and the others carry on; the view goes on
showing that list's previous issue.

**It writes one table.** ``wa_world_ranking_history`` and nothing else - no
``wa_athletes`` row, and never ``build_database.py --refresh``.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Protocol, Sequence

from data_singh.runner import CHECKSUM_ROW_LIMIT
from database.world_rankings import CORRECTED, NEW, UNCHANGED, compare
from scrapers.worldarchery.world_rankings import (
    CATEGORIES, RankingEntry, RankingRefused, check_length, parse_list,
)
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "FAILED", "REFUSED", "ListOutcome", "RunReport", "StatusLine",
    "WorldWitcher", "run_data_singh",
]

REFUSED = "refused"
FAILED = "failed"


class RankingSource(Protocol):
    def world_rankings(self, category: str, *,
                       limit: int | str = "ALL") -> list[dict]: ...


class RankingHolder(Protocol):
    def stored(self, category: str, issued_on: date) -> list[RankingEntry]: ...
    def newest(self, category: str) -> tuple[date, int] | None: ...
    def replace(self, entries: Sequence[RankingEntry]) -> None: ...
    def total_rows(self) -> int: ...


Mirror = Callable[[], tuple[bool, str]]


@dataclass(slots=True)
class ListOutcome:
    """What happened to one list in one run."""

    category: str
    outcome: str
    issued_on: date | None = None
    count: int = 0
    reason: str = ""


@dataclass(slots=True)
class RunReport:
    """What one run found and did."""

    dry_run: bool = False
    lists: list[ListOutcome] = field(default_factory=list)
    mirrored: bool = False
    mirror_error: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        """Whether any list was stored new or corrected (or would have been)."""
        return any(item.outcome in (NEW, CORRECTED) for item in self.lists)

    @property
    def ok(self) -> bool:
        """No list refused or failed, and the mirror, if run, succeeded."""
        return not self.mirror_error and all(
            item.outcome not in (REFUSED, FAILED) for item in self.lists)


@dataclass(slots=True)
class StatusLine:
    """One list: what is stored, and what World Archery publishes now."""

    category: str
    stored_issue: date | None
    stored_count: int
    published_issue: date | None
    error: str = ""


def run_data_singh() -> tuple[bool, str]:
    """Mirror to the cloud the way Analyzer's last stage does."""
    done = subprocess.run([sys.executable, "-m", "data_singh"], check=False)
    if done.returncode == 0:
        return True, ""
    return False, f"data_singh exited with {done.returncode}"


class WorldWitcher:
    """Fetches, checks and stores the world ranking lists."""

    def __init__(self, api: RankingSource, store: RankingHolder, *,
                 mirror: Mirror = run_data_singh,
                 categories: Sequence[str] = CATEGORIES) -> None:
        self._api = api
        self._store = store
        self._mirror = mirror
        self._categories = tuple(categories)

    def run(self, *, dry_run: bool = False, local_only: bool = False) -> RunReport:
        report = RunReport(dry_run=dry_run)
        for category in self._categories:
            report.lists.append(self._one(category, dry_run=dry_run))

        corrected = any(item.outcome == CORRECTED for item in report.lists)
        if corrected and not dry_run and self._store.total_rows() > CHECKSUM_ROW_LIMIT:
            report.warnings.append(
                "a stored issue was corrected, and the history table is past "
                f"Data Singh's {CHECKSUM_ROW_LIMIT:,}-row checksum limit, so a "
                "correction that keeps the row count may not reach Neon: "
                "run python -m data_singh --all")

        if report.changed and not dry_run and not local_only:
            report.mirrored, report.mirror_error = self._mirror()
        return report

    def _one(self, category: str, *, dry_run: bool) -> ListOutcome:
        try:
            items = self._api.world_rankings(category)
        except Exception as exc:  # noqa: BLE001 - one list's failure is its own
            logger.warning("World rankings %s could not be fetched: %s", category, exc)
            return ListOutcome(category, FAILED, reason=f"fetch: {exc}")

        try:
            entries = parse_list(category, items)
        except RankingRefused as exc:
            return ListOutcome(category, REFUSED, count=len(items), reason=str(exc))
        issued_on = entries[0].issued_on

        try:
            newest = self._store.newest(category)
            stored = self._store.stored(category, issued_on)
        except Exception as exc:  # noqa: BLE001
            logger.warning("World rankings %s could not be read back: %s", category, exc)
            return ListOutcome(category, FAILED, issued_on, len(entries), f"read: {exc}")

        try:
            check_length(len(entries), newest[1] if newest else None)
        except RankingRefused as exc:
            return ListOutcome(category, REFUSED, issued_on, len(entries), str(exc))

        outcome = compare(entries, stored)
        if outcome != UNCHANGED and not dry_run:
            try:
                self._store.replace(entries)
            except Exception as exc:  # noqa: BLE001
                logger.warning("World rankings %s could not be stored: %s", category, exc)
                return ListOutcome(category, FAILED, issued_on, len(entries), f"store: {exc}")
        return ListOutcome(category, outcome, issued_on, len(entries))

    def status(self) -> list[StatusLine]:
        """Stored and published issue per list; nothing is written."""
        lines: list[StatusLine] = []
        for category in self._categories:
            newest = self._store.newest(category)
            line = StatusLine(
                category=category,
                stored_issue=newest[0] if newest else None,
                stored_count=newest[1] if newest else 0,
                published_issue=None,
            )
            try:
                probe = self._api.world_rankings(category, limit=1)
                if probe:
                    line.published_issue = date.fromisoformat(
                        str(probe[0]["RnkDtIssued"])[:10])
            except Exception as exc:  # noqa: BLE001 - reported on its own line
                line.error = str(exc)
            lines.append(line)
        return lines
