"""Small, dependency-free utilities shared across the framework."""

from __future__ import annotations

import re
import time
import unicodedata
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from types import TracebackType
from typing import Any, Iterable, Iterator, Sequence, TypeVar

from utils.paths import long_path

__all__ = [
    "utc_now",
    "utc_now_iso",
    "sha256_file",
    "sha256_text",
    "normalise_whitespace",
    "coerce_display",
    "truncate",
    "chunked",
    "Timer",
]

T = TypeVar("T")

_WHITESPACE = re.compile(r"\s+")
_READ_CHUNK = 1024 * 1024


def utc_now() -> datetime:
    """Timezone-aware current time. Never use naive datetimes."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Current time as an ISO-8601 string with second precision."""
    return utc_now().isoformat(timespec="seconds")


def sha256_file(path: str | Path) -> str:
    """Content hash of a file, streamed so large PDFs do not load into memory.

    The hash is the framework's identity for a document: it drives duplicate
    detection, ledger idempotency and clarification-answer keying. Identity is
    deliberately content-based rather than name-based, because this corpus
    contains the same event saved under two different filenames.
    """
    digest = sha256()
    with open(long_path(path), "rb") as handle:
        while chunk := handle.read(_READ_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(*parts: str) -> str:
    """Stable hash of one or more strings, NUL-separated to avoid collisions."""
    return sha256("\x00".join(parts).encode("utf-8")).hexdigest()


def normalise_whitespace(text: str) -> str:
    """Collapse runs of whitespace and strip. Unicode-normalised to NFKC."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text)).strip()


def coerce_display(value: Any) -> Any:
    """Convert *value* into something openpyxl can write into a cell.

    openpyxl accepts str/int/float/bool/datetime/None and raises on anything
    else. Rather than let an exotic value abort a whole workbook write, unknown
    types are stringified.
    """
    if value is None or isinstance(value, (str, int, float, bool, datetime)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (list, tuple, set, frozenset)):
        return "; ".join(str(item) for item in value)
    return str(value)


def truncate(text: str, limit: int, ellipsis: str = "...") -> str:
    """Shorten *text* to *limit* characters, marking that it was cut."""
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    if limit <= len(ellipsis):
        return text[:limit]
    return text[: limit - len(ellipsis)] + ellipsis


def chunked(items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    """Yield consecutive slices of *items* of at most *size* elements."""
    if size <= 0:
        raise ValueError("size must be positive")
    for start in range(0, len(items), size):
        yield items[start : start + size]


class Timer:
    """Context manager measuring wall-clock duration in seconds.

    >>> with Timer() as t:  # doctest: +SKIP
    ...     do_work()
    >>> t.seconds  # doctest: +SKIP
    1.234
    """

    __slots__ = ("_start", "seconds")

    def __init__(self) -> None:
        self._start = 0.0
        self.seconds = 0.0

    def __enter__(self) -> "Timer":
        self._start = time.perf_counter()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.seconds = time.perf_counter() - self._start


def first_not_none(values: Iterable[T | None], default: T | None = None) -> T | None:
    """Return the first non-``None`` element of *values*, else *default*."""
    for value in values:
        if value is not None:
            return value
    return default
