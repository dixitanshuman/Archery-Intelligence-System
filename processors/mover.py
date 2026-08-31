"""Moving source documents once they have been processed successfully.

Deliberately narrow: this module moves a file and nothing else. It never
decides *whether* a file should move - that judgement belongs to the pipeline,
which moves a document only on an unambiguous success.

Failure to move is reported, never swallowed. A document whose data was written
but which stayed in ``Incomplete`` would be reprocessed on the next run and
duplicated in the master workbook; the ledger's content hashes are the backstop
against exactly that, but the move failure still needs to be visible.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from core.errors import FileMoveError
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path, path_exists, unique_path

logger = get_logger(__name__)

__all__ = ["FileMover"]


class FileMover:
    """Moves processed documents into the destination directory."""

    def __init__(self, destination: Path, *, dry_run: bool = False) -> None:
        self._destination = destination
        self._dry_run = dry_run

    @property
    def destination(self) -> Path:
        return self._destination

    def move(self, source: Path) -> Path:
        """Move *source* into the destination directory.

        An existing file of the same name is never overwritten; the incoming
        file is given a ``(1)`` suffix instead. Two documents in this corpus
        genuinely share a name pattern, and losing one to a silent overwrite
        would be unrecoverable.

        Args:
            source: File to move.

        Returns:
            The final path. In dry-run mode this is where the file *would* have
            gone; nothing is touched.

        Raises:
            FileMoveError: If the source is missing or the move fails.
        """
        if not path_exists(source):
            raise FileMoveError(f"Cannot move {source.name}: it no longer exists")

        ensure_dir(self._destination)
        target = unique_path(self._destination / source.name)

        if self._dry_run:
            logger.info(
                "[dry-run] would move %s -> %s", source.name, target.name,
                extra={"event": "move.skipped_dry_run", "target": str(target)},
            )
            return target

        self._move_with_retry(source, target)

        if target.name != source.name:
            logger.warning(
                "%s already existed in %s; moved as %s",
                source.name,
                self._destination.name,
                target.name,
                extra={"event": "move.renamed_on_collision"},
            )

        logger.debug("Moved %s -> %s", source.name, self._destination.name)
        return target

    def _move_with_retry(
        self, source: Path, target: Path, attempts: int = 4, delay: float = 0.5
    ) -> None:
        """Move the file, retrying briefly while it is locked.

        Windows refuses to move a file another process has open, and the usual
        culprits are transient or benign: the PDF is open in a viewer, an
        antivirus scanner is mid-read, or a second run of this pipeline is
        reading the same document. A few short retries clear the transient
        cases; a persistent lock gets an error that says what to check, rather
        than a bare "WinError 32".
        """
        last: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                # shutil.move handles the cross-volume case; the long-path
                # wrappers keep it working past the Windows MAX_PATH limit.
                shutil.move(str(long_path(source)), str(long_path(target)))
                return
            except PermissionError as exc:
                last = exc
                if attempt < attempts:
                    logger.debug(
                        "%s is locked (attempt %d/%d); retrying",
                        source.name,
                        attempt,
                        attempts,
                    )
                    time.sleep(delay)
            except Exception as exc:
                raise FileMoveError(f"Could not move {source.name}: {exc}") from exc

        raise FileMoveError(
            f"Could not move {source.name}: the file is still open in another "
            "program after several attempts. Close it in any PDF viewer, and "
            "check that another run of this pipeline is not reading it, then "
            f"run again. ({last})"
        )
