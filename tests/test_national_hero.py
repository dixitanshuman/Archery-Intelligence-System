"""Tests for National Hero - Drive to a verified national database.

Nothing here touches Google Drive or Postgres. The Drive is a stub that records
what was asked of it; the database is switched off with ``use_database=False``,
and the stage chain is replaced with recorders.

What is pinned is the part that makes an ingestion agent safe to trust: **a file
moves to Complete only when the whole chain succeeded**. Extraction finishing is
not success - the results are not in the database until the refresh, and the
refresh is not proof until the counts are checked.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from national_hero.checks import Snapshot, compare
from national_hero.runner import NationalHero
from national_hero.stages import CORRECTIONS, EXTRACTION, REFRESH, StageResult


@dataclass
class FakeDriveFile:
    id: str
    name: str
    mime_type: str = "application/pdf"
    size: int = 1024
    modified: str | None = None

    @property
    def is_folder(self) -> bool:
        return self.mime_type == "application/vnd.google-apps.folder"


class FakeDrive:
    """A Drive that remembers what it was told to do."""

    def __init__(self, complete: list[str] | None = None, *, fail_move=()):
        self.moved: list[str] = []
        self.complete = list(complete or [])
        self.fail_move = set(fail_move)
        self._files: dict[str, FakeDriveFile] = {}

    def ensure_folder(self, name, parent_id=None):
        return "complete-folder"

    def list_folder(self, folder_id, page_size=200):
        if folder_id == "complete-folder":
            return [FakeDriveFile(f"c-{n}", n) for n in self.complete]
        return []

    def move(self, file_id, to_folder_id):
        item = self._files.get(file_id)
        name = item.name if item else file_id
        if name in self.fail_move:
            raise RuntimeError("Drive said no")
        self.moved.append(name)
        self.complete.append(name)

    def register(self, files):
        for f in files:
            self._files[f.id] = f
        return files


@dataclass
class FakeOutcome:
    value: str


@dataclass
class FakeReport:
    source_name: str
    outcome: object


@dataclass
class FakeSummary:
    reports: list = field(default_factory=list)
    succeeded: int = 0
    total: int = 0
    duration_seconds: float = 0.0


def _hero(monkeypatch, *, extracted: dict[str, bool],
          stages_ok: bool = True, refresh_ok: bool = True,
          use_database: bool = False):
    """A NationalHero whose extraction and stages are recorded, not run."""
    from core.models import ProcessingOutcome
    import national_hero.runner as runner

    hero = NationalHero(settings=None, run_id="test", use_database=use_database)
    ran: list[str] = []

    def fake_extract(report):
        finished = set()
        for name, ok in extracted.items():
            outcome = (ProcessingOutcome.SUCCESS if ok
                       else ProcessingOutcome.EXTRACTION_FAILED)
            entry = next((f for f in report.files if f.name == name), None)
            if entry is None:
                entry = runner.FileOutcome(name=name)
                report.files.append(entry)
            entry.extracted = ok
            entry.outcome = outcome.value
            if ok:
                finished.add(name)
            else:
                # Mirrors what the real `extract` records, so the assertion
                # that a failure explains itself is about the runner rather
                # than about this stub.
                entry.reason = (f"extraction returned {outcome.value}; "
                                "run main.py --status to see why")
        return finished

    def fake_stage(stage, cwd=None, timeout=3600):
        ran.append(stage.name)
        ok = refresh_ok if stage is REFRESH else stages_ok
        return StageResult(stage.name, ok=ok,
                           returncode=0 if ok else 1,
                           output="" if ok else "stage failed")

    monkeypatch.setattr(hero, "extract", fake_extract)
    monkeypatch.setattr(runner, "run_stage", fake_stage)
    return hero, ran


# ---------------------------------------------------------------------------
# 1. Nothing waiting
# ---------------------------------------------------------------------------


class TestEmptyFolder:
    def test_no_files_means_no_work(self, monkeypatch):
        hero, ran = _hero(monkeypatch, extracted={})
        drive = FakeDrive()

        report = hero.run([], drive=drive, folder_id="f")

        assert report.found == 0
        assert drive.moved == []
        assert report.promoted == 0

    def test_a_dry_run_does_nothing_at_all(self, monkeypatch):
        hero, ran = _hero(monkeypatch, extracted={"A.pdf": True})
        drive = FakeDrive()
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f", dry_run=True)

        assert report.dry_run
        assert ran == [], "a dry run must not run a single stage"
        assert drive.moved == []
        assert report.promoted == 0


# ---------------------------------------------------------------------------
# 2. One good file, all the way through
# ---------------------------------------------------------------------------


class TestOneFile:
    def test_the_whole_chain_runs_in_order(self, monkeypatch):
        hero, ran = _hero(monkeypatch, extracted={"A.pdf": True})
        drive = FakeDrive()
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        expected = [s.name for s in EXTRACTION + CORRECTIONS]
        assert ran == expected, "the correction order must not change"
        assert report.files[0].extracted
        assert report.files[0].promoted
        assert drive.moved == ["A.pdf"]

    def test_it_reaches_complete_and_is_verified_there(self, monkeypatch):
        hero, _ = _hero(monkeypatch, extracted={"A.pdf": True})
        drive = FakeDrive()
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        assert "A.pdf" in drive.complete
        assert report.promoted == 1


# ---------------------------------------------------------------------------
# 3. Several files, handled independently
# ---------------------------------------------------------------------------


class TestSeveralFiles:
    def test_one_bad_file_does_not_hold_back_the_others(self, monkeypatch):
        hero, _ = _hero(monkeypatch, extracted={
            "A.pdf": True, "B.pdf": False, "C.pdf": True, "D.pdf": True})
        drive = FakeDrive()
        files = drive.register([FakeDriveFile(str(n), f"{c}.pdf")
                                for n, c in enumerate("ABCD", start=1)])

        report = hero.run(files, drive=drive, folder_id="f")

        assert sorted(drive.moved) == ["A.pdf", "C.pdf", "D.pdf"]
        failed = next(f for f in report.files if f.name == "B.pdf")
        assert not failed.extracted and not failed.promoted
        assert failed.reason, "a failure must say why"


# ---------------------------------------------------------------------------
# 4-5. Failure keeps the file where it can be retried
# ---------------------------------------------------------------------------


class TestFailureKeepsTheFile:
    def test_a_broken_correction_chain_promotes_nothing(self, monkeypatch):
        hero, _ = _hero(monkeypatch, extracted={"A.pdf": True}, stages_ok=False)
        drive = FakeDrive()
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        assert drive.moved == []
        assert report.aborted
        assert not report.succeeded

    def test_a_failed_refresh_promotes_nothing(self, monkeypatch):
        """Extraction succeeded, but the results are not in the database."""
        hero, _ = _hero(monkeypatch, extracted={"A.pdf": True},
                        refresh_ok=False, use_database=True)
        monkeypatch.setattr("national_hero.runner.take_snapshot",
                            lambda: Snapshot(national={"events": 1},
                                             international={"wa_events": 1}))
        drive = FakeDrive()
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        assert drive.moved == [], "extraction alone is not success"
        assert "refresh" in report.aborted
        assert not report.succeeded

    def test_a_move_that_fails_is_not_counted_as_promoted(self, monkeypatch):
        hero, _ = _hero(monkeypatch, extracted={"A.pdf": True})
        drive = FakeDrive(fail_move={"A.pdf"})
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        assert report.promoted == 0
        assert not report.files[0].promoted
        assert "move failed" in report.files[0].reason


# ---------------------------------------------------------------------------
# 6-7. Duplicates
# ---------------------------------------------------------------------------


class TestDuplicates:
    def test_an_already_processed_document_is_still_filed_away(self, monkeypatch):
        """DUPLICATE means the content is already in the master.

        That is a reason to move it out of the incoming folder, not to leave it
        there being re-examined forever.
        """
        from core.models import ProcessingOutcome
        import national_hero.runner as runner

        assert ProcessingOutcome.DUPLICATE in runner.DONE

    def test_a_name_already_in_complete_is_not_overwritten(self, monkeypatch):
        hero, _ = _hero(monkeypatch, extracted={"A.pdf": True})
        drive = FakeDrive(complete=["A.pdf"])          # an earlier upload
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        assert drive.complete.count("A.pdf") == 2, "both copies survive"
        assert "already in Complete" in report.files[0].reason


# ---------------------------------------------------------------------------
# 8. The international archive
# ---------------------------------------------------------------------------


class TestInternationalSafety:
    """A national refresh once deleted the entire international archive."""

    def test_an_international_change_fails_the_run(self):
        before = Snapshot(national={"events": 280},
                          international={"wa_match_arrows": 1_060_002})
        after = Snapshot(national={"events": 282},
                         international={"wa_match_arrows": 0})

        verdict = compare(before, after, expect_growth=True)

        assert not verdict.passed
        assert any("international archive changed" in f
                   for f in verdict.failures)

    def test_an_unchanged_international_archive_passes(self):
        before = Snapshot(national={"events": 280},
                          international={"wa_match_arrows": 1_060_002})
        after = Snapshot(national={"events": 282},
                         international={"wa_match_arrows": 1_060_002})

        verdict = compare(before, after, expect_growth=True)

        assert verdict.passed
        assert verdict.national_delta == {"events": 2}
        assert verdict.international_delta == {}

    def test_lost_roster_links_fail_the_run(self):
        before = Snapshot(national={"events": 1}, international={"wa_events": 1},
                          links=212)
        after = Snapshot(national={"events": 2}, international={"wa_events": 1},
                         links=0)

        verdict = compare(before, after, expect_growth=True)

        assert not verdict.passed
        assert any("roster link" in f for f in verdict.failures)

    def test_extraction_that_changed_nothing_is_a_failure(self):
        """A workbook that was not really updated must not look like success."""
        same = {"events": 282}
        verdict = compare(Snapshot(national=same, international={}),
                          Snapshot(national=dict(same), international={}),
                          expect_growth=True)

        assert not verdict.passed
        assert any("no national table changed" in f for f in verdict.failures)

    def test_no_growth_expected_means_no_growth_required(self):
        """A run with nothing new should not demand the counts move."""
        same = {"events": 282}
        verdict = compare(Snapshot(national=same, international={}),
                          Snapshot(national=dict(same), international={}),
                          expect_growth=False)

        assert verdict.passed


# ---------------------------------------------------------------------------
# The chain itself
# ---------------------------------------------------------------------------


class TestChainDefinition:
    def test_the_correction_order_is_the_documented_one(self):
        assert [s.name for s in CORRECTIONS] == [
            # Before normalisation, which resolves a short id by its digits
            # and would turn a truncated number into a different archer's.
            "fix truncated ids",
            "normalise ids", "fill round robin ids", "fix arrow averages",
            "fill missing athlete ids", "fix misprinted ids",
            # Before both derivations, which never overwrite a recorded place:
            # a mislabelled bracket must not take a slot the page prints.
            "printed placings",
            "derive medals",
            # The placings come after the medals and read the same brackets:
            # they fill 4th to 16th and leave every recorded position alone,
            # including the three the medals stage has just derived.
            "derive placings",
            # Last, and for selection trials only: a trial is decided on the
            # sum of its three events, and that table is a different ordering
            # from the bracket the two stages above read. It replaces what
            # they wrote for those competitions, so it cannot run before them.
            "trial final ranks",
        ]

    def test_medals_are_derived_after_every_identifier_is_settled(self):
        """They are read by matching archers, so nothing may renumber after."""
        names = [s.name for s in CORRECTIONS]
        assert names.index("derive medals") > names.index("fix misprinted ids")

    def test_printed_placings_land_before_anything_derives_a_place(self):
        """Both derivations leave a recorded place alone, so order decides who
        wins a slot. At 1st NTPC Jaipur an absent archer shifted every
        placement round by one; run first, the bracket would have taken the
        places the page prints and the printed answer would be refused."""
        names = [s.name for s in CORRECTIONS]
        assert names.index("printed placings") > names.index("fix misprinted ids")
        assert names.index("printed placings") < names.index("derive medals")
        assert names.index("printed placings") < names.index("derive placings")

    def test_medals_are_derived_before_the_refresh(self):
        """It writes to the master, and Postgres is rebuilt from the master.

        The one rebuild that left it out finished with 259/261/258 medals where
        there should have been 269 of each - and every other check passed.
        """
        assert "derive_medals.py" in " ".join(
            " ".join(s.command) for s in CORRECTIONS)
        assert "derive_medals.py" not in " ".join(REFRESH.command)

    def test_the_sweeps_come_before_the_corrections(self):
        """Both read Results/Complete, and re-extracting discards corrections."""
        assert [s.name for s in EXTRACTION] == ["round robin", "trial standings"]

    def test_the_refresh_is_refresh_not_load(self):
        """A plain --load can add and correct but never delete."""
        assert "--refresh" in REFRESH.command
        assert "--load" not in REFRESH.command

    def test_no_stage_resets_the_database(self):
        for stage in EXTRACTION + CORRECTIONS + (REFRESH,):
            joined = " ".join(stage.command)
            assert "reset_database" not in joined
            assert "--drop" not in joined


class _Tty:
    def isatty(self):
        return True


class _NotATty:
    def isatty(self):
        return False


class TestClarification:
    """An uncertain athlete or score becomes a question, then the run continues.

    The project already had all of this: `InteractiveConsoleProvider` asks,
    answers are durable and keyed by content hash, and `FileProcessor` re-runs
    extraction with the answer. What was missing was National Hero turning it
    on, so a document that could have been settled in seconds was deferred to a
    second pass instead.
    """

    def test_interactive_is_on_by_default_with_a_terminal(self):
        hero = NationalHero(settings=None, use_database=False, stream=_Tty())
        assert hero._interactive

    def test_never_interactive_without_a_terminal(self):
        """`input()` reading EOF would take the whole batch down."""
        hero = NationalHero(settings=None, use_database=False, stream=_NotATty())
        assert not hero._interactive

    def test_it_can_be_refused_outright(self):
        hero = NationalHero(settings=None, use_database=False,
                            interactive=False, stream=_Tty())
        assert not hero._interactive

    def test_the_settings_copy_does_not_mutate_the_caller(self):
        """ExtractionConfig is frozen; the run must not rewrite shared config."""
        from dataclasses import replace as dc_replace

        from config import ExtractionConfig

        original = ExtractionConfig()
        assert not original.interactive
        copy = dc_replace(original, interactive=True)
        assert copy.interactive and not original.interactive

    def test_an_unanswered_question_explains_itself_and_is_retryable(
            self, monkeypatch):
        from core.models import ProcessingOutcome
        import national_hero.runner as runner

        hero = NationalHero(settings=None, use_database=False, stream=_NotATty())

        def fake_extract(report):
            entry = runner.FileOutcome(name="A.pdf")
            entry.extracted = False
            entry.outcome = ProcessingOutcome.NEEDS_CLARIFICATION.value
            entry.reason = ("a question was left unanswered; it is recorded in "
                            "clarification_answers.json and the file will be "
                            "retried")
            report.files = [entry]
            return set()

        monkeypatch.setattr(hero, "extract", fake_extract)
        monkeypatch.setattr(runner, "run_stage",
                            lambda stage, cwd=None, timeout=3600:
                            StageResult(stage.name, ok=True))
        drive = FakeDrive()
        files = drive.register([FakeDriveFile("1", "A.pdf")])

        report = hero.run(files, drive=drive, folder_id="f")

        assert drive.moved == [], "an unanswered document must not be filed away"
        assert "clarification_answers.json" in report.files[0].reason

    def test_the_existing_provider_defers_on_an_empty_answer(self, monkeypatch):
        """Pressing Enter must never fabricate a value for a required field."""
        from core.models import ClarificationRequest
        from processors.clarification import InteractiveConsoleProvider

        monkeypatch.setattr("builtins.input", lambda *_: "")
        request = ClarificationRequest(
            question="Which gender is this event?", field_name="gender",
            options=("Male", "Female"), source_file="A.pdf",
            source_sha256="abc")

        assert InteractiveConsoleProvider().ask(request) is None
