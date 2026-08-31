"""The Drive intake workflow, tested without touching Google.

The Drive client is replaced by a fake that records what was asked of it, so
these cover the decisions ``sync_drive`` makes - what to download, what to leave
alone, and what may be moved out of the incoming folder - rather than the API
calls underneath them.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

import sync_drive
from config import PathConfig, Settings
from integrations.google_drive import DriveFile


def pdf(name: str, size: int = 1000, file_id: str | None = None) -> DriveFile:
    return DriveFile(
        id=file_id or f"id-{name}",
        name=name,
        mime_type="application/pdf",
        size=size,
        modified=None,
    )


def folder(name: str) -> DriveFile:
    return DriveFile(
        id=f"folder-{name}",
        name=name,
        mime_type="application/vnd.google-apps.folder",
        size=None,
        modified=None,
    )


class FakeDrive:
    """Records every call, and writes a stub file where a download was asked for."""

    def __init__(self, items: list[DriveFile]) -> None:
        self._items = items
        self.downloaded: list[str] = []
        self.moved: list[tuple[str, str]] = []
        self.folders_made: list[str] = []

    def list_folder(self, folder_id: str, *, page_size: int = 200) -> list[DriveFile]:
        return list(self._items)

    def download(self, file_id: str, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"%PDF-1.4 stub")
        self.downloaded.append(file_id)
        return destination

    def ensure_folder(self, name: str, parent_id: str | None = None) -> str:
        self.folders_made.append(name)
        return f"folder-{name}"

    def move(self, file_id: str, to_folder_id: str) -> None:
        self.moved.append((file_id, to_folder_id))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    paths = PathConfig(
        project_root=tmp_path,
        incomplete_dir=tmp_path / "Incomplete",
        complete_dir=tmp_path / "Complete",
    )
    for directory in (paths.incomplete_dir, paths.complete_dir):
        directory.mkdir(parents=True, exist_ok=True)
    return replace(Settings(), paths=paths)


class TestWaiting:
    def test_takes_pdfs_only_and_sorts_them(self) -> None:
        drive = FakeDrive(
            [
                pdf("Beta.pdf"),
                folder("Complete"),
                pdf("alpha.pdf"),
                DriveFile("x", "notes.txt", "text/plain", 10, None),
            ]
        )
        names = [f.name for f in sync_drive.waiting(drive, "incoming")]
        assert names == ["alpha.pdf", "Beta.pdf"]

    def test_ignores_excel_lock_files(self) -> None:
        drive = FakeDrive([pdf("~$open.pdf"), pdf("real.pdf")])
        assert [f.name for f in sync_drive.waiting(drive, "incoming")] == ["real.pdf"]


class TestLocalCopy:
    def test_finds_a_document_already_processed(self, settings: Settings) -> None:
        (settings.paths.complete_dir / "done.pdf").write_bytes(b"x")
        assert sync_drive.local_copy(settings, "done.pdf") is not None

    def test_finds_one_still_waiting(self, settings: Settings) -> None:
        (settings.paths.incomplete_dir / "todo.pdf").write_bytes(b"x")
        assert sync_drive.local_copy(settings, "todo.pdf") is not None

    def test_absent_document_is_none(self, settings: Settings) -> None:
        assert sync_drive.local_copy(settings, "nowhere.pdf") is None


class TestFetch:
    def test_downloads_only_what_is_missing(self, settings: Settings) -> None:
        held = settings.paths.complete_dir / "held.pdf"
        held.write_bytes(b"12345")
        drive = FakeDrive([])
        files = [pdf("held.pdf", size=held.stat().st_size), pdf("new.pdf")]

        taken = sync_drive.fetch(drive, settings, files, dry_run=False)

        assert taken == ["new.pdf"]
        assert drive.downloaded == ["id-new.pdf"]

    def test_size_mismatch_is_downloaded_again(self, settings: Settings) -> None:
        """A file replaced in Drive must not be mistaken for the one on disk."""
        held = settings.paths.complete_dir / "held.pdf"
        held.write_bytes(b"12345")
        drive = FakeDrive([])

        taken = sync_drive.fetch(
            drive, settings, [pdf("held.pdf", size=999_999)], dry_run=False
        )

        assert taken == ["held.pdf"]
        assert drive.downloaded == ["id-held.pdf"]

    def test_dry_run_downloads_nothing(self, settings: Settings) -> None:
        drive = FakeDrive([])
        taken = sync_drive.fetch(drive, settings, [pdf("new.pdf")], dry_run=True)
        assert taken == ["new.pdf"]
        assert drive.downloaded == []


class TestPromote:
    def test_moves_only_finished_documents(self) -> None:
        drive = FakeDrive([])
        files = [pdf("ok.pdf"), pdf("failed.pdf")]

        moved = sync_drive.promote(
            drive, "incoming", files, {"ok.pdf"}, dry_run=False
        )

        assert moved == 1
        assert drive.moved == [("id-ok.pdf", "folder-Complete")]

    def test_nothing_finished_means_nothing_moves(self) -> None:
        drive = FakeDrive([])
        moved = sync_drive.promote(
            drive, "incoming", [pdf("failed.pdf")], set(), dry_run=False
        )
        assert moved == 0
        assert drive.moved == []
        # The Complete folder is not created speculatively either.
        assert drive.folders_made == []

    def test_dry_run_moves_nothing(self) -> None:
        drive = FakeDrive([])
        moved = sync_drive.promote(
            drive, "incoming", [pdf("ok.pdf")], {"ok.pdf"}, dry_run=True
        )
        assert moved == 1
        assert drive.moved == []

    def test_one_failed_move_does_not_stop_the_rest(self) -> None:
        class Stubborn(FakeDrive):
            def move(self, file_id: str, to_folder_id: str) -> None:
                if file_id == "id-bad.pdf":
                    raise RuntimeError("permission denied")
                super().move(file_id, to_folder_id)

        drive = Stubborn([])
        files = [pdf("bad.pdf"), pdf("good.pdf")]

        moved = sync_drive.promote(
            drive, "incoming", files, {"bad.pdf", "good.pdf"}, dry_run=False
        )

        assert moved == 1
        assert drive.moved == [("id-good.pdf", "folder-Complete")]


class TestBlankIdVeto:
    """The document's own brackets outrank any roster-narrowed guess.

    A roster narrowing once proposed AAI-016076 for an archer the Khelo India
    Youth Games brackets plainly identified as AAI-9196. The rule was applied
    before anyone checked, so the veto now runs before every fill.
    """

    def test_a_different_printed_id_vetoes_the_rule(self) -> None:
        from fill_blank_ids import contradicted

        assert contradicted({"AAI-9196"}, "AAI-016076") is True

    def test_agreement_is_not_a_veto(self) -> None:
        from fill_blank_ids import contradicted

        assert contradicted({"AAI-9196"}, "AAI-9196") is False

    def test_no_bracket_evidence_is_not_a_veto(self) -> None:
        """Most archers are never printed with an id; that must not block a fill."""
        from fill_blank_ids import contradicted

        assert contradicted(None, "AAI-1234") is False
        assert contradicted(set(), "AAI-1234") is False

    def test_one_of_several_printed_ids_is_accepted(self) -> None:
        from fill_blank_ids import contradicted

        assert contradicted({"AAI-1", "AAI-2"}, "AAI-2") is False
