"""Collecting the benchmark dataset, one category at a time.

The selection rule is "the last N valid competitions", and validity is decided
per category rather than per competition, because a single stage can run a
standard 720 round for recurve and a shorter one for compound. So the walk is
driven by category: for each source, take candidates newest first, read them,
and stop once N have proved usable. A rejected competition does not consume the
quota, which is what "continue selecting previous stages until a total of N
valid competitions have been collected" asks for.

Every competition read - accepted or rejected - is recorded in
:attr:`PipelineResult.decisions`, so the selection can be audited afterwards
without re-running it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Iterator

from benchmarks.discovery import CompetitionCatalogue
from benchmarks.extraction import CategoryExtraction, ScoreRecord, extract_category
from benchmarks.rules import CATEGORY_ROW_ORDER, CompetitionSource, sources_for_level
from scrapers.worldarchery.api import WorldArcheryApi
from scrapers.worldarchery.categories import ELIGIBLE_CODES
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["BenchmarkPipeline", "PipelineResult", "SelectionDecision"]


@dataclass(frozen=True, slots=True)
class SelectionDecision:
    """Why one competition was taken or skipped for one category."""

    category_code: str
    source_key: str
    competition_id: int
    competition_name: str
    competition_date: str
    accepted: bool
    reason: str
    evidence: str
    ranks_found: tuple[int, ...] = ()
    ranks_missing: tuple[int, ...] = ()

    def as_row(self) -> dict[str, Any]:
        return {
            "Category Code": self.category_code,
            "Source": self.source_key,
            "Competition ID": self.competition_id,
            "Competition Name": self.competition_name,
            "Competition Date": self.competition_date,
            "Accepted": "yes" if self.accepted else "no",
            "Reason": self.reason,
            "Evidence": self.evidence,
            "Ranks Found": ", ".join(str(r) for r in self.ranks_found),
            "Ranks Missing": ", ".join(str(r) for r in self.ranks_missing),
        }


@dataclass(slots=True)
class PipelineResult:
    """Everything one collection run produced."""

    records: list[ScoreRecord] = field(default_factory=list)
    decisions: list[SelectionDecision] = field(default_factory=list)
    shortfalls: list[str] = field(default_factory=list)
    failures: list[tuple[str, str]] = field(default_factory=list)
    duration_seconds: float = 0.0

    @property
    def competitions_used(self) -> int:
        return len({(d.category_code, d.competition_id) for d in self.decisions if d.accepted})


class BenchmarkPipeline:
    """Walks the rules and returns the raw benchmark dataset."""

    def __init__(
        self,
        *,
        api: WorldArcheryApi | None = None,
        catalogue: CompetitionCatalogue | None = None,
        progress: bool = True,
    ) -> None:
        self._api = api or WorldArcheryApi()
        self._catalogue = catalogue or CompetitionCatalogue(self._api)
        self._progress = progress
        #: (competition id, category code) -> extraction, so a competition read
        #: once is never fetched again within a run.
        self._cache: dict[tuple[int, str], CategoryExtraction] = {}

    @property
    def catalogue(self) -> CompetitionCatalogue:
        return self._catalogue

    # -- run ---------------------------------------------------------------

    def run(self, *, categories: tuple[str, ...] = CATEGORY_ROW_ORDER) -> PipelineResult:
        """Collect scores for every category named, in workbook row order."""
        result = PipelineResult()
        started = time.monotonic()

        for code in categories:
            category = ELIGIBLE_CODES[code]
            self._say(f"\n{code}  ({category.event_level} {category.event_name} {category.gender})")
            for source in sources_for_level(category.event_level):
                self._collect(source, code, result)

        result.duration_seconds = time.monotonic() - started
        return result

    def _collect(self, source: CompetitionSource, code: str, result: PipelineResult) -> None:
        """Take the last ``source.count`` valid competitions for one category."""
        taken = 0
        for competition in self._catalogue.candidates(source, code):
            if taken >= source.count:
                break
            try:
                extraction = self._read(competition, code, source.key)
            except Exception as exc:  # noqa: BLE001 - one bad competition must not stop the run
                result.failures.append((f"{competition.name} / {code}", str(exc)))
                logger.exception("Failed reading %s / %s", competition.id, code)
                self._say(f"    ERROR  {competition.name[:44]}: {exc}")
                continue

            accepted = extraction.usable
            reason = (
                extraction.check.reason
                if not extraction.check
                else ("no wanted ranks published" if not extraction.records else "ok")
            )
            result.decisions.append(
                SelectionDecision(
                    category_code=code,
                    source_key=source.key,
                    competition_id=competition.id,
                    competition_name=competition.name,
                    competition_date=competition.start,
                    accepted=accepted,
                    reason=reason,
                    evidence=extraction.check.evidence,
                    ranks_found=tuple(r.rank for r in extraction.records),
                    ranks_missing=extraction.missing_ranks,
                )
            )

            if not accepted:
                self._say(f"    skip   {competition.start}  {competition.name[:44]} - {reason}")
                continue

            taken += 1
            result.records.extend(extraction.records)
            found = ",".join(str(r.rank) for r in extraction.records)
            self._say(
                f"    take {taken:2d}/{source.count}  {competition.start}  "
                f"{competition.name[:44]}  ranks {found}"
            )

        if taken < source.count:
            message = (
                f"{code} / {source.key}: only {taken} valid competition(s) available, "
                f"{source.count} requested"
            )
            result.shortfalls.append(message)
            logger.warning(message)
            self._say(f"    NOTE   {message}")

    def _read(self, competition: Any, code: str, source_key: str) -> CategoryExtraction:
        """Read one competition/category, through the per-run cache."""
        key = (competition.id, code)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        extraction = extract_category(self._api, competition, ELIGIBLE_CODES[code], source_key)
        self._cache[key] = extraction
        return extraction

    def _say(self, message: str) -> None:
        if self._progress:
            print(message, flush=True)


def iter_records(result: PipelineResult) -> Iterator[dict[str, Any]]:
    """Raw dataset rows, in a stable order."""
    for record in sorted(
        result.records,
        key=lambda r: (r.category_code, r.rank, r.competition_date, r.competition_id),
    ):
        yield record.as_row()
