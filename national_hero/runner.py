"""Take national result PDFs from Drive all the way to a verified database.

Orchestration. Every step is something the project already does, called in the
one order that works:

    Drive listing / download / promote   sync_drive.py
    extraction to the masters            processors.pipeline.Pipeline
    round robin + trial standings        national_hero.stages.EXTRACTION
    the correction chain                 national_hero.stages.CORRECTIONS
    refresh                              build_database.py --refresh
    verification                         national_hero.checks

**Where this differs from `sync_drive.py`, and why it exists.** That script
promotes a Drive file as soon as extraction succeeds. Extraction is not the end
of the job: the round robin and trial standings are separate sweeps, the
correction scripts have to be re-run because re-extracting a workbook discards
their work, and none of it is in Postgres until a refresh. A file promoted after
extraction alone is filed as done while its results may not be in the database
at all.

So the definition of done used here is the whole chain - extracted, corrected,
refreshed and verified - and **a Drive file moves only when all of it succeeded**.
A run that extracts cleanly but fails its refresh leaves every file in the
incoming folder, where it is visible and will be retried.

**The masters are the system of record.** Nothing here writes to Postgres
directly; the workbooks are updated by the existing extractors and Postgres is
rebuilt from them. That is the project's architecture and this does not bypass
it.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from config import Settings
from core.models import ProcessingOutcome
from national_hero.checks import Snapshot, Verdict, compare, take_snapshot
from national_hero.stages import (
    CORRECTIONS, EXTRACTION, REFRESH, Stage, StageResult, run_stage,
)
from processors.pipeline import Pipeline
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["NationalHero", "HeroReport", "FileOutcome"]

#: Pipeline outcomes that mean the document is dealt with. DUPLICATE counts:
#: its content is already in the master, which is precisely why it should stop
#: sitting in the incoming folder.
DONE = {ProcessingOutcome.SUCCESS, ProcessingOutcome.DUPLICATE}


@dataclass(slots=True)
class FileOutcome:
    """What happened to one document."""

    name: str
    extracted: bool = False
    outcome: str = "not reached"
    promoted: bool = False
    reason: str = ""


@dataclass(slots=True)
class HeroReport:
    """What one run found and did."""

    account: str = ""
    folder: str = ""
    found: int = 0
    downloaded: list[str] = field(default_factory=list)
    files: list[FileOutcome] = field(default_factory=list)
    stages: list[StageResult] = field(default_factory=list)
    questions_answered: int = 0
    questions_pending: int = 0
    asked: bool = False
    before: Snapshot | None = None
    after: Snapshot | None = None
    verdict: Verdict | None = None
    promoted: int = 0
    duration_seconds: float = 0.0
    dry_run: bool = False
    aborted: str = ""

    @property
    def extracted(self) -> list[FileOutcome]:
        return [f for f in self.files if f.extracted]

    @property
    def succeeded(self) -> bool:
        if self.aborted:
            return False
        if self.verdict is not None and not self.verdict.passed:
            return False
        return all(s.ok for s in self.stages)


class NationalHero:
    """Drive to verified database, one run."""

    def __init__(self, settings: Settings, *, run_id: str = "",
                 use_database: bool = True, interactive: bool = True,
                 stream=None):
        """*use_database* off skips the refresh and both snapshots.

        The same reason International Superstar has it: a test that drives this
        end to end would otherwise refresh the real database and compare the
        real archive.

        *interactive* asks about anything the extractor is unsure of - an
        athlete it cannot place, a score it cannot read - rather than deferring
        the document. The pipeline already re-runs extraction with the answer,
        so a question answered here completes the document in the same run
        instead of leaving it for `answer_clarifications.py` and a second pass.

        Only ever on with a terminal attached. `InteractiveConsoleProvider`
        calls `input()`, and a prompt reading EOF in a piped run would take the
        whole batch down at the first uncertain field.
        """
        self._settings = settings
        self._run_id = run_id
        self._use_database = use_database
        stream = stream if stream is not None else sys.stdin
        self._interactive = interactive and bool(
            getattr(stream, "isatty", lambda: False)())

    # -- the chain ---------------------------------------------------------

    def extract(self, report: HeroReport) -> set[str]:
        """The ordinary pipeline, so a Drive document is treated like any other.

        Returns the names that finished cleanly. A document that failed or asked
        a clarification question is not among them and will not be promoted.
        """
        settings = self._settings
        if self._interactive and not settings.extraction.interactive:
            # ExtractionConfig is frozen, so this is a copy rather than a
            # mutation - which also means the caller's settings are untouched.
            settings = replace(
                settings,
                extraction=replace(settings.extraction, interactive=True))

        pipeline = Pipeline(settings, run_id=self._run_id)
        answers_before = len(pipeline.clarification_store.answers())
        summary = pipeline.run(only=[], limit=None, random_sample=False)
        report.questions_answered = max(
            0, len(pipeline.clarification_store.answers()) - answers_before)
        report.questions_pending = pipeline.clarification_store.pending_count()
        report.asked = self._interactive
        finished: set[str] = set()
        for entry in summary.reports:
            done = entry.outcome in DONE
            if done:
                finished.add(entry.source_name)
            existing = next((f for f in report.files
                             if f.name == entry.source_name), None)
            if existing is None:
                existing = FileOutcome(name=entry.source_name)
                report.files.append(existing)
            existing.extracted = done
            existing.outcome = entry.outcome.value
            if not done:
                existing.reason = (
                    "a question was left unanswered; it is recorded in "
                    "clarification_answers.json and the file will be retried"
                    if entry.outcome is ProcessingOutcome.NEEDS_CLARIFICATION
                    else f"extraction returned {entry.outcome.value}; "
                         "run main.py --status to see why")
        return finished

    def post_extraction(self, report: HeroReport) -> bool:
        """The sweeps and the corrections, in order. Stops at the first failure.

        Stopping matters. The corrections depend on each other, and a chain
        broken half way leaves the masters in a state no later stage expects -
        better to stop, report, and leave every Drive file where it is.
        """
        for stage in EXTRACTION + CORRECTIONS:
            result = run_stage(stage, cwd=Path.cwd())
            report.stages.append(result)
            if not result.ok and not stage.optional:
                logger.error("Stage %s failed: %s", stage.name,
                             result.output[-400:])
                return False
        return True

    def refresh(self, report: HeroReport) -> bool:
        result = run_stage(REFRESH, cwd=Path.cwd())
        report.stages.append(result)
        return result.ok

    # -- the run -----------------------------------------------------------

    def run(self, drive_files, drive=None, folder_id: str = "", *,
            dry_run: bool = False, promote: bool = True) -> HeroReport:
        """Process everything waiting, then promote only what fully succeeded.

        *drive_files* are the pending documents; *drive* and *folder_id* are
        used only to promote them at the end, and may be omitted when there is
        nothing to promote to.
        """
        started = time.monotonic()
        report = HeroReport(dry_run=dry_run, folder=folder_id)
        report.found = len(drive_files)
        for item in drive_files:
            report.files.append(FileOutcome(name=item.name))

        if dry_run:
            report.duration_seconds = time.monotonic() - started
            return report

        if self._use_database:
            report.before = take_snapshot()
            if not report.before.ok:
                report.aborted = (
                    f"could not read the database before starting: "
                    f"{report.before.error}")
                report.duration_seconds = time.monotonic() - started
                return report

        finished = self.extract(report)

        # Everything downstream rewrites whole workbooks and rebuilds the
        # database, so it runs whether or not this particular batch extracted
        # cleanly - a correction script skipped is correction work lost.
        if not self.post_extraction(report):
            report.aborted = "the extraction or correction chain failed"
            report.duration_seconds = time.monotonic() - started
            return report

        if self._use_database:
            if not self.refresh(report):
                report.aborted = "the database refresh failed"
                report.duration_seconds = time.monotonic() - started
                return report

            report.after = take_snapshot()
            report.verdict = compare(report.before, report.after,
                                     expect_growth=bool(finished))
            if not report.verdict.passed:
                report.aborted = "the database did not verify after the refresh"
                report.duration_seconds = time.monotonic() - started
                return report

        # Only now is a document actually done.
        if promote and drive is not None and finished:
            report.promoted = self._promote(drive, folder_id, drive_files,
                                            finished, report)
        for entry in report.files:
            if entry.extracted and not entry.promoted and not promote:
                entry.reason = "left in Drive at your request"
            elif entry.extracted and not entry.promoted:
                entry.reason = entry.reason or "could not be moved in Drive"

        report.duration_seconds = time.monotonic() - started
        return report

    @staticmethod
    def _promote(drive, folder_id: str, drive_files, finished: set[str],
                 report: HeroReport) -> int:
        """Move the finished documents into Complete, verifying each landed."""
        from sync_drive import _COMPLETE_NAME

        movable = [f for f in drive_files if f.name in finished]
        if not movable:
            return 0
        complete_id = drive.ensure_folder(_COMPLETE_NAME, folder_id)

        # A name already in Complete is not overwritten - Drive re-parents
        # rather than replacing, so both copies survive. Worth saying, because
        # it usually means the same document was uploaded twice.
        already = {f.name for f in drive.list_folder(complete_id)
                   if not f.is_folder}

        moved = 0
        for item in movable:
            entry = next((f for f in report.files if f.name == item.name), None)
            try:
                drive.move(item.id, complete_id)
                moved += 1
                if entry:
                    entry.promoted = True
                    if item.name in already:
                        entry.reason = ("a file of this name was already in "
                                        "Complete; both are kept")
            except Exception as exc:                    # noqa: BLE001
                logger.warning("Could not move %s: %s", item.name, exc)
                if entry:
                    entry.reason = f"move failed: {str(exc)[:120]}"

        # Confirm they landed, rather than trusting the calls. A file reported
        # as filed away and still sitting in the incoming folder is the one
        # failure that would go unnoticed until somebody looked.
        try:
            landed = {f.name for f in drive.list_folder(complete_id)
                      if not f.is_folder}
            for item in movable:
                entry = next((f for f in report.files
                              if f.name == item.name), None)
                if entry and entry.promoted and item.name not in landed:
                    entry.promoted = False
                    entry.reason = "reported moved but is not in Complete"
                    moved -= 1
        except Exception as exc:                        # noqa: BLE001
            logger.warning("Could not verify Complete: %s", exc)
        return moved
