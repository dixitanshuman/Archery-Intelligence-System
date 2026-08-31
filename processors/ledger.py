"""The processing ledger: what has already been done, keyed by content.

The ledger is an append-only JSON Lines file recording every document the
framework has processed. It provides three things the pipeline needs:

**Idempotency.** Re-running over a directory does not reprocess work already
completed, so a run interrupted at document 40 of 53 resumes cheaply.

**Duplicate detection.** Identity is the SHA-256 of the file's *contents*, not
its name. This corpus contains the same event saved twice under different
filenames; name-based identity would append both to the master workbook and
quietly double-count them.

**An audit trail.** Every entry records the outcome, row count and run id, so
"why is this document not in the master workbook?" is answerable without
re-running anything.

Append-only JSONL is chosen over a database on purpose: it survives partial
writes, is trivially greppable, and needs no schema migration when a field is
added.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterator

from core.models import ProcessingOutcome
from utils.helpers import utc_now_iso
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path, path_exists

logger = get_logger(__name__)

__all__ = ["LedgerEntry", "ProcessingLedger"]


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    """One document's processing history."""

    sha256: str
    source_name: str
    outcome: str
    processed_at: str = field(default_factory=utc_now_iso)
    run_id: str = ""
    record_count: int = 0
    individual_excel: str | None = None
    moved_to: str | None = None
    message: str = ""
    #: Whether this attempt read the document's elimination brackets. Absent on
    #: entries written before the elimination phase existed, which is exactly
    #: what makes them re-openable for brackets alone.
    eliminations_read: bool = False
    elimination_count: int = 0

    @property
    def succeeded(self) -> bool:
        return self.outcome == ProcessingOutcome.SUCCESS.value


class ProcessingLedger:
    """Append-only record of processed documents.

    The whole ledger is read into memory once at construction. At the scale this
    framework targets, that is a few megabytes; if it ever stops being, replace
    the backing store while keeping this interface.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._entries: list[LedgerEntry] = []
        self._successful_hashes: set[str] = set()
        self._seen_hashes: set[str] = set()
        self._load()

    @property
    def path(self) -> Path:
        return self._path

    def _load(self) -> None:
        """Read existing entries, tolerating a truncated final line.

        A run killed mid-write can leave a partial last line. Losing one entry
        is recoverable; refusing to start is not.
        """
        if not path_exists(self._path):
            return

        try:
            with open(long_path(self._path), "r", encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = LedgerEntry(**json.loads(line))
                    except (json.JSONDecodeError, TypeError) as exc:
                        logger.warning(
                            "Skipping unreadable ledger line %d: %s", line_number, exc
                        )
                        continue
                    self._register(entry)
        except OSError as exc:
            logger.warning("Could not read ledger %s: %s", self._path.name, exc)

        logger.debug("Ledger loaded: %d entries", len(self._entries))

    def _register(self, entry: LedgerEntry) -> None:
        self._entries.append(entry)
        self._seen_hashes.add(entry.sha256)
        if entry.succeeded:
            self._successful_hashes.add(entry.sha256)

    def record(self, entry: LedgerEntry) -> None:
        """Append *entry* to the ledger, in memory and on disk.

        A failure to persist is logged but never raised: the ledger is an aid,
        and losing one line must not cost a successfully processed document.
        """
        self._register(entry)
        try:
            ensure_dir(self._path.parent)
            with open(long_path(self._path), "a", encoding="utf-8") as handle:
                handle.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.warning("Could not write to ledger: %s", exc)

    def has_succeeded(self, sha256: str) -> bool:
        """True when a document with this content was processed successfully."""
        return sha256 in self._successful_hashes

    def has_seen(self, sha256: str) -> bool:
        """True when this content has been attempted before, success or not."""
        return sha256 in self._seen_hashes

    def outputs_written(self, sha256: str) -> bool:
        """True when a previous attempt already wrote this document's workbooks.

        Distinguishes "not processed" from "processed but the source could not
        be moved". Its rows are already in the master workbook, so extracting it
        again would duplicate them.
        """
        return any(
            entry.sha256 == sha256 and entry.individual_excel for entry in self._entries
        )

    def eliminations_read(self, sha256: str) -> bool:
        """True when some attempt on this content already read its brackets.

        Documents processed before the elimination phase existed answer False,
        which is what lets a re-run top them up with their match-play data
        without re-appending qualification rows that are already in the master
        - and, since the flag is per content hash, without doing it twice.
        """
        return any(
            entry.sha256 == sha256 and entry.eliminations_read for entry in self._entries
        )

    def entries_for(self, sha256: str) -> list[LedgerEntry]:
        """Every attempt recorded against this content hash."""
        return [entry for entry in self._entries if entry.sha256 == sha256]

    def successful_hashes(self) -> frozenset[str]:
        """Hashes of all successfully processed documents.

        Handed to document-scope validators so a rule can reason about what has
        already been ingested.
        """
        return frozenset(self._successful_hashes)

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[LedgerEntry]:
        return iter(self._entries)
