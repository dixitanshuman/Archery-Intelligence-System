"""PDF loader built on pdfplumber.

Handles the practical hazards of this corpus:

* **Over-long paths.** Every filesystem call goes through
  :func:`utils.paths.long_path`, without which the longest filenames here are
  invisible to Python and would be silently skipped.
* **Image-only PDFs.** Some documents in this corpus have no text layer at all.
  This loader returns what it finds; the pipeline's central readability guard
  then rejects the document as "needs OCR" rather than letting it pass as a
  successful extraction of nothing.
* **Per-page failures.** A single malformed page must not lose the other 80, so
  page text extraction degrades to an empty page with a warning.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path
from typing import Any, Final, Sequence

from config import ExtractionConfig
from core.errors import DocumentLoadError
from extractors.loaders.base import (
    LOADERS,
    DocumentLoader,
    LoadedDocument,
    PageContent,
    Table,
    Word,
)
from utils.helpers import sha256_file
from utils.logger import get_logger
from utils.paths import file_size, long_path, path_exists

logger = get_logger(__name__)

__all__ = ["PdfLoader"]


#: A glyph the PDF's font gives no Unicode for. pdfminer writes it as
#: ``(cid:9)``, which is a tab in this corpus - the source spreadsheet padded a
#: name with one and the exported font carries no mapping for it. Left in, it
#: becomes part of the archer's name: ``Ishita(cid:9)`` matches no roster entry
#: and takes no AAI id, and shows in the output as a name nobody recognises.
_UNMAPPED_GLYPH: Final[re.Pattern[str]] = re.compile(r"\(cid:\d+\)")


def _drop_unmapped(text: str) -> str:
    """Remove unmapped-glyph markers from a word.

    >>> _drop_unmapped("Ishita(cid:9)")
    'Ishita'
    >>> _drop_unmapped("Deepika")
    'Deepika'
    """
    return _UNMAPPED_GLYPH.sub("", text).strip()


class PdfLoader(DocumentLoader):
    """Load PDFs, exposing page text plus word and table geometry."""

    name = "pdf"

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({".pdf"})

    def load(self, path: Path, config: ExtractionConfig) -> LoadedDocument:
        """Open *path* and read every page's text.

        Args:
            path: Source PDF.
            config: Supplies the size/page ceilings and the minimum character
                count below which a document counts as unreadable.

        Returns:
            A :class:`LoadedDocument` whose ``close()`` releases the PDF.

        Raises:
            DocumentLoadError: Missing, oversized, encrypted or corrupt.
            UnreadableDocumentError: No usable text layer (needs OCR).
        """
        try:
            import pdfplumber
        except ImportError as exc:  # pragma: no cover - environment issue
            raise DocumentLoadError(
                "pdfplumber is required to read PDFs. Install requirements.txt."
            ) from exc

        safe_path = long_path(path)

        if not path_exists(path):
            raise DocumentLoadError(f"File does not exist: {path.name}")

        size_mb = file_size(path) / (1024 * 1024)
        if size_mb > config.max_file_size_mb:
            raise DocumentLoadError(
                f"File is {size_mb:.1f} MB, above the "
                f"{config.max_file_size_mb:.0f} MB limit"
            )

        # The file object is opened here rather than letting pdfplumber open it
        # by path, so that closing is deterministic. Relying on ``pdf.close()``
        # alone leaves the OS handle open on Windows, and the pipeline then
        # cannot move the source file into Complete - it fails with "the process
        # cannot access the file because it is being used by another process".
        try:
            handle = open(safe_path, "rb")
        except OSError as exc:
            raise DocumentLoadError(f"Could not open PDF: {exc}") from exc

        try:
            # pdfminer is noisy about recoverable oddities in these files.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                pdf = pdfplumber.open(handle)
        except Exception as exc:
            handle.close()
            raise DocumentLoadError(f"Could not open PDF: {exc}") from exc

        try:
            # The "did this yield usable content?" check is enforced centrally
            # by the pipeline for every format, so it is not repeated here.
            return self._build(pdf, handle, path, config)
        except Exception:
            pdf.close()
            handle.close()
            raise

    # -- internals ---------------------------------------------------------

    def _build(
        self, pdf: Any, handle: Any, path: Path, config: ExtractionConfig
    ) -> LoadedDocument:
        """Read page text and wire up lazy geometry suppliers."""
        page_count = len(pdf.pages)
        if page_count > config.max_pages:
            raise DocumentLoadError(
                f"PDF has {page_count} pages, above the {config.max_pages} limit"
            )

        pages: list[PageContent] = []
        failed_pages: list[int] = []

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for index, page in enumerate(pdf.pages, start=1):
                try:
                    text = page.extract_text() or ""
                    pages.append(
                        PageContent(
                            number=index,
                            text=text,
                            width=float(page.width or 0.0),
                            height=float(page.height or 0.0),
                        )
                    )
                except Exception as exc:
                    # One unreadable page must not cost us the whole document.
                    failed_pages.append(index)
                    logger.debug("Page %d of %s failed: %s", index, path.name, exc)
                    pages.append(PageContent(number=index, text=""))

        if failed_pages:
            logger.warning(
                "%d of %d pages could not be read in %s",
                len(failed_pages),
                page_count,
                path.name,
                extra={"event": "pdf.page_failures", "pages": failed_pages},
            )

        document = LoadedDocument(
            path=path,
            display_name=path.name,
            media_type="application/pdf",
            pages=pages,
            sha256=sha256_file(path),
            metadata={
                "pdf_metadata": dict(pdf.metadata or {}),
                "failed_pages": failed_pages,
                "loader": self.name,
            },
        )
        document._word_supplier = lambda n: self._words(pdf, n)
        document._table_supplier = lambda n: self._tables(pdf, n)
        document._closer = lambda: _close_both(pdf, handle)
        return document

    @staticmethod
    def _words(pdf: Any, page_number: int) -> Sequence[Word]:
        """Positioned words on a page, or ``()`` if the page cannot be read."""
        try:
            page = pdf.pages[page_number - 1]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                page = _without_overprinting(page)
                raw = page.extract_words(use_text_flow=True, keep_blank_chars=False)
        except Exception:
            return ()

        return tuple(
            Word(
                text=_drop_unmapped(item["text"]),
                x0=float(item["x0"]),
                x1=float(item["x1"]),
                top=float(item["top"]),
                bottom=float(item["bottom"]),
                page=page_number,
            )
            for item in raw
        )

    @staticmethod
    def _tables(pdf: Any, page_number: int) -> Sequence[Table]:
        """Tables detected on a page, or ``()`` if none/unreadable."""
        try:
            page = pdf.pages[page_number - 1]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                found = page.find_tables()
                return tuple(
                    Table(
                        page=page_number,
                        rows=tuple(tuple(row) for row in table.extract()),
                        bbox=tuple(float(v) for v in table.bbox),  # type: ignore[arg-type]
                    )
                    for table in found
                )
        except Exception:
            return ()


def _close_both(pdf: Any, handle: Any) -> None:
    """Release the PDF object and the underlying file handle.

    Both are needed: closing only the pdfplumber object leaves the file locked
    on Windows, which blocks the move into Complete.
    """
    try:
        pdf.close()
    except Exception as exc:  # pragma: no cover - closing must never raise
        logger.debug("Ignoring error closing PDF: %s", exc)
    try:
        handle.close()
    except Exception as exc:  # pragma: no cover
        logger.debug("Ignoring error closing file handle: %s", exc)


LOADERS.register(PdfLoader.name, PdfLoader())


#: How far apart two glyphs may be and still be the same glyph drawn twice.
#: Overprinting for a bold effect offsets the second copy by a fraction of a
#: point; a genuine repeated letter in a word is a whole character-width away.
_OVERPRINT_TOLERANCE: Final[float] = 0.6


def _without_overprinting(page: Any) -> Any:
    """*page* with glyphs that are drawn twice at one position reduced to one.

    Several documents fake bold by drawing their text twice, a hair apart. The
    text layer hands back both copies and the word extractor interleaves them,
    so a heading arrives as ``CCOOMMPPOOUUNNDD WWOOMMEENN`` and an archer as
    ``MMaaddhhuravarshhiinii``. Nothing downstream can read that: the heading
    matches no category, so the bracket is filed under the previous one, and
    the archer matches no name, so the entry is dropped and their round stops
    pairing.

    Dropping the second copy is lossless by construction - two glyphs of the
    same character at the same coordinates are one character - and pdfplumber
    lets a page be filtered without re-parsing it. Pages that do not overprint
    are returned untouched, so this costs nothing on the rest of the corpus.
    """
    try:
        chars = page.chars
    except Exception:  # noqa: BLE001 - a page that cannot be inspected is left alone
        return page

    seen: set[tuple[str, int, int]] = set()
    duplicates = 0
    for char in chars:
        key = (
            char.get("text", ""),
            round(float(char.get("x0", 0.0)) / _OVERPRINT_TOLERANCE),
            round(float(char.get("top", 0.0)) / _OVERPRINT_TOLERANCE),
        )
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)

    if not duplicates:
        return page

    kept: set[tuple[str, int, int]] = set()

    def _first_copy(char: dict) -> bool:
        key = (
            char.get("text", ""),
            round(float(char.get("x0", 0.0)) / _OVERPRINT_TOLERANCE),
            round(float(char.get("top", 0.0)) / _OVERPRINT_TOLERANCE),
        )
        if key in kept:
            return False
        kept.add(key)
        return True

    logger.debug(
        "page %s: %d overprinted glyph(s) dropped", page.page_number, duplicates
    )
    return page.filter(_first_copy)
