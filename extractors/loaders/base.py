"""Document loading: turning bytes on disk into inspectable content.

Loading is separated from extraction on purpose. A loader answers "what does
this file contain?" (text, word geometry, tables) and knows nothing about
fields. An extractor answers "what do those contents mean?" and knows nothing
about file formats.

That split is what makes the format list open-ended: adding DOCX, XLSX or image
OCR means writing one loader and registering it. No extractor and no pipeline
code changes.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any, Callable, Iterator, Sequence

from config import ExtractionConfig
from core.errors import UnsupportedDocumentError
from core.registry import Registry

__all__ = [
    "Word",
    "Table",
    "PageContent",
    "LoadedDocument",
    "DocumentLoader",
    "LOADERS",
    "get_loader_for",
]


@dataclass(frozen=True, slots=True)
class Word:
    """A positioned word. Geometry is what makes column-aware parsing possible.

    This corpus needs it: several source tables render adjacent cells with no
    separating space (``AAI-010554Riya tewatia``), so splitting text on
    whitespace mis-parses them. Word x-coordinates recover the true columns.
    """

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    page: int


@dataclass(frozen=True, slots=True)
class Table:
    """A table as a grid of optional cell strings."""

    page: int
    rows: tuple[tuple[str | None, ...], ...]
    bbox: tuple[float, float, float, float] | None = None

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def column_count(self) -> int:
        return max((len(r) for r in self.rows), default=0)


@dataclass(slots=True)
class PageContent:
    """Text of a single page, plus its dimensions."""

    number: int  # 1-based
    text: str
    width: float = 0.0
    height: float = 0.0

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass(slots=True)
class LoadedDocument:
    """A document opened and ready to inspect.

    Page text is loaded eagerly (it is small and always needed). Word geometry
    and tables are loaded lazily per page and cached, because extracting them
    across all 2,000+ pages of a corpus when a schema touches only a handful of
    pages would be pure waste.

    Always use as a context manager so the underlying file handle is released::

        with loader.load(path) as document:
            ...
    """

    path: Path
    display_name: str
    media_type: str
    pages: list[PageContent] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    sha256: str = ""

    #: Suppliers injected by the loader. Formats without geometry simply leave
    #: these as the defaults and callers get empty sequences.
    _word_supplier: Callable[[int], Sequence[Word]] | None = None
    _table_supplier: Callable[[int], Sequence[Table]] | None = None
    _closer: Callable[[], None] | None = None

    _word_cache: dict[int, Sequence[Word]] = field(default_factory=dict, repr=False)
    _table_cache: dict[int, Sequence[Table]] = field(default_factory=dict, repr=False)
    _text_cache: str | None = field(default=None, repr=False)

    # -- content access ---------------------------------------------------

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def text(self) -> str:
        """Full document text, pages joined by form feeds."""
        if self._text_cache is None:
            self._text_cache = "\f".join(page.text for page in self.pages)
        return self._text_cache

    @property
    def char_count(self) -> int:
        """Total characters of extractable text across all pages."""
        return sum(page.char_count for page in self.pages)

    @property
    def has_text_layer(self) -> bool:
        """False for scanned/image-only documents that need OCR."""
        return self.char_count > 0

    def page(self, number: int) -> PageContent:
        """Return the 1-based page *number*."""
        if not 1 <= number <= self.page_count:
            raise IndexError(f"Page {number} out of range (1..{self.page_count})")
        return self.pages[number - 1]

    def words(self, page_number: int) -> Sequence[Word]:
        """Positioned words on a page. Empty when the format has no geometry."""
        if page_number not in self._word_cache:
            supplier = self._word_supplier
            self._word_cache[page_number] = supplier(page_number) if supplier else ()
        return self._word_cache[page_number]

    def tables(self, page_number: int) -> Sequence[Table]:
        """Tables detected on a page. Empty when unsupported."""
        if page_number not in self._table_cache:
            supplier = self._table_supplier
            self._table_cache[page_number] = supplier(page_number) if supplier else ()
        return self._table_cache[page_number]

    def iter_pages(self) -> Iterator[PageContent]:
        return iter(self.pages)

    # -- resource management ----------------------------------------------

    def close(self) -> None:
        """Release the underlying handle. Idempotent."""
        if self._closer is not None:
            self._closer()
            self._closer = None

    def __enter__(self) -> "LoadedDocument":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class DocumentLoader(ABC):
    """Opens one family of file formats.

    Implement :meth:`extensions` and :meth:`load`, then register the class in
    :data:`LOADERS`. Nothing else in the framework needs to change.
    """

    #: Short identifier used in logs and provenance.
    name: str = "loader"

    @property
    @abstractmethod
    def extensions(self) -> frozenset[str]:
        """Lowercase, dot-prefixed extensions this loader handles."""

    @abstractmethod
    def load(self, path: Path, config: ExtractionConfig) -> LoadedDocument:
        """Open *path* and return its contents.

        Raises:
            DocumentLoadError: The file could not be opened or parsed.
            UnreadableDocumentError: Opened, but has no usable content.
        """

    def can_handle(self, path: Path) -> bool:
        """True when this loader recognises *path* by extension."""
        return path.suffix.lower() in self.extensions

    def __repr__(self) -> str:
        return f"{type(self).__name__}(extensions={sorted(self.extensions)})"


#: Extension point. Register a loader instance per format.
LOADERS: Registry[DocumentLoader] = Registry("loader")


def get_loader_for(path: Path) -> DocumentLoader:
    """Return the registered loader that handles *path*.

    Raises:
        UnsupportedDocumentError: When no registered loader claims the file.
    """
    for _, loader in LOADERS:
        if loader.can_handle(path):
            return loader

    known = sorted({ext for _, ldr in LOADERS for ext in ldr.extensions})
    raise UnsupportedDocumentError(
        f"No loader registered for {path.suffix!r}. Supported: {known or '<none>'}"
    )
