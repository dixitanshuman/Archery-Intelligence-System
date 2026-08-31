"""Opening a document and confirming it actually yielded usable content.

This is the "did we really read it?" policy, kept in one place because more than
one caller needs it and each would otherwise reimplement it slightly differently.

The policy has two halves and both are load-time concerns rather than pipeline
concerns, which is why they live beside the loaders:

*Empty output is never success.* A scanned PDF loads without raising and returns
zero words. Left unchecked it would sail through extraction as a successful
extraction of nothing. :func:`check_readable` refuses it instead, on a character
count **and** on the fraction of pages carrying text - the second because a
mostly-scanned document in this corpus clears the character minimum on the
strength of one readable cover page while the 54 pages holding the actual data
are images.

*OCR is a fallback, never the first choice.* A document with a real text layer
must never reach the OCR loader: OCR is slow and less accurate, and choosing it
when pdfplumber would have worked silently degrades every value extracted.
:func:`read_document` therefore only falls back once the text-layer attempt has
been rejected.

:class:`processors.file_processor.FileProcessor` and the competition report
generator both call :func:`read_document`, so a change to the readability rule
applies to both rather than to whichever one was remembered.
"""

from __future__ import annotations

from pathlib import Path

from config import ExtractionConfig
from core.errors import UnreadableDocumentError
from extractors.loaders.base import LOADERS, LoadedDocument, get_loader_for
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["read_document", "check_readable"]


def check_readable(
    document: LoadedDocument, config: ExtractionConfig, *, ocr: bool = False
) -> None:
    """Raise unless *document* yielded content worth extracting from.

    *ocr* only changes the wording of the error, so the message says whether it
    was the text layer or the recogniser that came up short.

    Raises:
        UnreadableDocumentError: The document opened but holds no usable text.
    """
    page_count, char_count = document.page_count, document.char_count
    source = "OCR recognised" if ocr else "text layer holds"

    if char_count < config.min_text_chars:
        document.close()
        raise UnreadableDocumentError(
            f"{source} only {char_count} characters across {page_count} page(s), "
            f"below the {config.min_text_chars}-character minimum - the document "
            "appears to be scanned images or otherwise unreadable, and needs an "
            "OCR loader"
        )

    # Character count alone is not sufficient. A mostly-scanned document can
    # clear it on the strength of one readable cover page while the pages that
    # hold the actual data are images.
    if config.min_text_page_ratio > 0.0 and page_count:
        with_text = sum(1 for page in document.iter_pages() if page.text.strip())
        ratio = with_text / page_count
        if ratio < config.min_text_page_ratio:
            document.close()
            raise UnreadableDocumentError(
                f"only {with_text} of {page_count} pages contain text "
                f"({ratio:.0%}, below the required "
                f"{config.min_text_page_ratio:.0%}) - most of this document is "
                "images and needs an OCR loader"
            )


def read_document(path: Path, config: ExtractionConfig) -> LoadedDocument:
    """Open *path*, falling back to OCR when it has no usable text layer.

    Returns:
        A loaded document that has already passed :func:`check_readable`.

    Raises:
        UnsupportedDocumentError: No registered loader handles the extension.
        UnreadableDocumentError: Neither the text layer nor OCR yielded content,
            or OCR is disabled and the text layer was rejected.
    """
    loader = get_loader_for(path)

    try:
        document = loader.load(path, config)
        check_readable(document, config)
    except UnreadableDocumentError:
        if not config.enable_ocr:
            raise
        # No usable text layer. Fall back rather than giving up: this is the one
        # path on which a scanned document can be read at all.
        document = _read_with_ocr(path, config)

    return document


def _read_with_ocr(path: Path, config: ExtractionConfig) -> LoadedDocument:
    """Re-read a scanned document through the OCR loader."""
    from extractors.loaders.ocr_loader import OCR_LOADER_NAME

    ocr = LOADERS.maybe_get(OCR_LOADER_NAME)
    if ocr is None or not ocr.can_handle(path):
        # Nothing to fall back to for this format; the original verdict stands.
        raise UnreadableDocumentError(
            f"{path.name} has no usable text and no OCR loader handles "
            f"{path.suffix or 'this format'}"
        )

    logger.info(
        "%s has no text layer; retrying with OCR",
        path.name,
        extra={"event": "load.ocr_fallback"},
    )
    document = ocr.load(path, config)
    check_readable(document, config, ocr=True)
    return document
