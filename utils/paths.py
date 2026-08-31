"""Filesystem helpers.

Two Windows-specific hazards are handled here, both of which are live in this
project rather than theoretical:

1. **MAX_PATH (260 characters).** Source filenames in this corpus run to 200+
   characters. Combined with the project directory, several absolute paths
   already exceed 260, and Python's ordinary file APIs report those files as
   *non-existent* - ``Path.exists()`` returns False and ``open()`` raises
   ``FileNotFoundError``. Files would be silently skipped. :func:`long_path`
   applies the Win32 extended-length prefix (``\\\\?\\``) which lifts the limit.
   Call it at every filesystem boundary.

2. **Deriving output names from input names.** Source stems are far too long to
   reuse verbatim for output files, and contain characters that are illegal in
   filenames or Excel sheet names. :func:`safe_stem` produces a bounded, legal,
   collision-resistant stem.
"""

from __future__ import annotations

import os
import re
import unicodedata
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Iterator

__all__ = [
    "long_path",
    "strip_long_path",
    "ensure_dir",
    "safe_stem",
    "unique_path",
    "atomic_replace",
    "path_exists",
    "file_size",
]

_IS_WINDOWS = os.name == "nt"
_EXTENDED_PREFIX = "\\\\?\\"
_UNC_PREFIX = "\\\\?\\UNC\\"

#: Characters Windows forbids in a filename, plus control characters.
_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WHITESPACE = re.compile(r"\s+")

#: Reserved device names on Windows; a file may not be called any of these.
_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def long_path(path: str | os.PathLike[str]) -> Path:
    """Return *path* in a form safe for filesystem calls of any length.

    On Windows the returned path carries the extended-length prefix, which
    bypasses the 260-character MAX_PATH limit. On other platforms the path is
    returned normalised and unchanged.

    The result is always absolute, because the extended-length prefix requires
    a fully-qualified, already-normalised path (no ``.`` or ``..`` segments).

    >>> long_path("relative.txt").is_absolute()
    True
    """
    if not _IS_WINDOWS:
        return Path(os.path.abspath(os.fspath(path)))

    raw = os.fspath(path)
    if raw.startswith(_EXTENDED_PREFIX):
        return Path(raw)

    # abspath (not resolve) - pure normalisation plus cwd join. resolve() walks
    # the filesystem and is itself subject to the limit we are working around.
    absolute = os.path.abspath(raw).replace("/", "\\")

    if absolute.startswith("\\\\"):  # UNC share: \\server\share\...
        return Path(_UNC_PREFIX + absolute.lstrip("\\"))
    return Path(_EXTENDED_PREFIX + absolute)


def strip_long_path(path: str | os.PathLike[str]) -> Path:
    """Inverse of :func:`long_path`, for display and logging.

    Extended-length prefixes are an implementation detail; never show them to
    a user or write them into a spreadsheet cell.
    """
    raw = os.fspath(path)
    if raw.startswith(_UNC_PREFIX):
        return Path("\\\\" + raw[len(_UNC_PREFIX) :])
    if raw.startswith(_EXTENDED_PREFIX):
        return Path(raw[len(_EXTENDED_PREFIX) :])
    return Path(raw)


def path_exists(path: str | os.PathLike[str]) -> bool:
    """Length-safe replacement for ``Path.exists()``."""
    try:
        return long_path(path).exists()
    except OSError:
        return False


def file_size(path: str | os.PathLike[str]) -> int:
    """Length-safe file size in bytes."""
    return long_path(path).stat().st_size


def ensure_dir(path: str | os.PathLike[str]) -> Path:
    """Create *path* (and parents) if absent and return the original path."""
    long_path(path).mkdir(parents=True, exist_ok=True)
    return Path(os.fspath(path))


def safe_stem(name: str, max_length: int = 90, *, disambiguator: str | None = None) -> str:
    """Derive a legal, bounded filename stem from an arbitrary document name.

    The stem keeps as much of the original name as possible so a human can still
    recognise the file, but guarantees the result is legal on Windows, POSIX and
    as an Excel sheet name component.

    When the name has to be truncated - or when *disambiguator* is supplied - a
    short hash is appended so two different long names cannot collapse onto the
    same output file.

    Args:
        name: Original filename or stem. Any extension is ignored.
        max_length: Maximum length of the returned stem, hash included.
        disambiguator: Extra string mixed into the hash, typically the source
            content hash, to separate same-named documents with different
            content.

    Returns:
        A non-empty stem of at most *max_length* characters.
    """
    if max_length < 16:
        raise ValueError("max_length must be at least 16 to leave room for a hash")

    stem = Path(name).stem or name

    # Normalise unicode so visually identical names produce identical stems,
    # and replace the dashes/quotes common in these documents with ASCII.
    stem = unicodedata.normalize("NFKC", stem)
    stem = stem.translate(str.maketrans({"–": "-", "—": "-", "’": "'", "“": '"', "”": '"'}))

    stem = _ILLEGAL_CHARS.sub(" ", stem)
    stem = _WHITESPACE.sub(" ", stem).strip(" .")

    if not stem:
        stem = "document"

    needs_hash = disambiguator is not None or len(stem) > max_length
    if needs_hash:
        seed = f"{name}\x00{disambiguator or ''}"
        suffix = "_" + sha256(seed.encode("utf-8")).hexdigest()[:8]
        stem = stem[: max_length - len(suffix)].rstrip(" .-_") + suffix

    if stem.upper().split(".")[0] in _RESERVED_NAMES:
        stem = f"_{stem}"

    return stem


def unique_path(path: Path) -> Path:
    """Return *path*, or the first ``name (n).ext`` variant that is free.

    Used when moving originals into ``Complete`` and when writing individual
    workbooks, so an existing file is never silently overwritten.
    """
    if not path_exists(path):
        return path

    parent, stem, suffix = path.parent, path.stem, path.suffix
    for counter in range(1, 1000):
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not path_exists(candidate):
            return candidate
    raise FileExistsError(f"Could not find a free filename near {path}")


@contextmanager
def atomic_replace(target: Path, suffix: str = ".tmp") -> Iterator[Path]:
    """Yield a temporary path whose contents replace *target* on clean exit.

    Guarantees a reader never observes a half-written workbook: the write goes
    to a sibling temporary file which is then atomically renamed over *target*.
    If the body raises, *target* is left untouched and the temporary is removed.

    >>> with atomic_replace(Path("out.xlsx")) as tmp:   # doctest: +SKIP
    ...     workbook.save(tmp)
    """
    target = Path(os.fspath(target))
    ensure_dir(target.parent)
    tmp = target.with_name(f".{target.name}{suffix}")

    try:
        yield tmp
        os.replace(long_path(tmp), long_path(target))
    except BaseException:
        try:
            long_path(tmp).unlink(missing_ok=True)
        except OSError:
            pass  # Best effort; the original target is still intact.
        raise
