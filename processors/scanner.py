"""Discovering the files waiting to be processed.

Small, but not trivial on Windows: the check that a discovered entry is a real
file must go through the long-path wrappers. ``Path.glob`` happily *lists* a
file whose absolute path exceeds 260 characters, but ``Path.is_file()`` on that
same entry returns ``False``. A scanner written the obvious way silently drops
those documents - they are never processed and never reported as skipped, which
is the worst possible failure mode. Several documents in this corpus are past
that limit today.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from config import ExtractionConfig
from utils.logger import get_logger
from utils.paths import long_path

logger = get_logger(__name__)

__all__ = ["scan_directory"]

#: Prefixes marking files that are not real input: Office lock files, partial
#: downloads, and the framework's own temporaries.
_IGNORED_PREFIXES = ("~$", ".", "_tmp")


def scan_directory(
    directory: Path,
    config: ExtractionConfig,
    *,
    recursive: bool = False,
    sort: bool = True,
) -> list[Path]:
    """Return every processable file in *directory*.

    Args:
        directory: Directory to scan.
        config: Supplies the supported extension set.
        recursive: Include subdirectories.
        sort: Return a stable, reproducible order.

    Returns:
        Matching file paths. An unreadable or missing directory yields an empty
        list with a warning rather than raising - an empty inbox is not an
        error, and neither is one that has not been created yet.
    """
    if not long_path(directory).exists():
        logger.warning("Input directory does not exist: %s", directory)
        return []

    files = list(_iter_files(directory, config, recursive))
    return sorted(files, key=lambda p: p.name.casefold()) if sort else files


def _iter_files(
    directory: Path, config: ExtractionConfig, recursive: bool
) -> Iterator[Path]:
    """Yield candidate files, reporting anything deliberately skipped."""
    pattern = "**/*" if recursive else "*"
    skipped_extensions: dict[str, int] = {}

    try:
        entries = sorted(directory.glob(pattern), key=lambda p: p.name.casefold())
    except OSError as exc:
        logger.error("Could not scan %s: %s", directory, exc)
        return

    for entry in entries:
        # Length-safe: the plain is_file() lies about very long paths.
        if not long_path(entry).is_file():
            continue

        if entry.name.startswith(_IGNORED_PREFIXES):
            logger.debug("Ignoring %s", entry.name)
            continue

        suffix = entry.suffix.lower()
        if suffix not in config.supported_extensions:
            skipped_extensions[suffix or "<none>"] = (
                skipped_extensions.get(suffix or "<none>", 0) + 1
            )
            continue

        yield entry

    if skipped_extensions:
        logger.info(
            "Skipped %d file(s) with unsupported extensions: %s",
            sum(skipped_extensions.values()),
            ", ".join(f"{ext} x{n}" for ext, n in sorted(skipped_extensions.items())),
            extra={"event": "scan.unsupported_skipped", "extensions": skipped_extensions},
        )
