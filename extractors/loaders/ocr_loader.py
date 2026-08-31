"""OCR loader for scanned PDFs.

Some documents in this corpus are page images with no text layer at all - one is
56 pages of which only 2 carry text. The ordinary loader correctly refuses them
("needs an OCR loader"); this is that loader.

It is used as a *fallback*, not a replacement: the pipeline tries the normal
loader first and only reaches here when the document proves unreadable. OCR is
far slower and less accurate than a real text layer, so it is never used on a
document that has one.

Two deliberate choices:

**Rendering uses pypdfium2**, which ships as a wheel, so no Poppler or
ImageMagick install is required.

**Recognition returns boxes, not just text.** The row parser works from word
geometry - it segments columns by horizontal gaps - so an OCR engine that only
returned strings would be useless to it. Each recognised text box becomes a
:class:`Word` with its coordinates mapped back into PDF points, which lets the
same parsing code run unchanged over a scanned page.
"""

from __future__ import annotations

import warnings
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from config import ExtractionConfig
from core.errors import DocumentLoadError, UnreadableDocumentError
from extractors.loaders.base import (
    LOADERS,
    DocumentLoader,
    LoadedDocument,
    PageContent,
    Word,
)
from utils.helpers import sha256_file
from utils.logger import get_logger
from utils.paths import long_path, path_exists

logger = get_logger(__name__)

__all__ = ["OcrPdfLoader", "OCR_LOADER_NAME"]

OCR_LOADER_NAME = "pdf-ocr"

#: Rendering resolution. 200 dpi is a good balance for these documents: high
#: enough for three-digit scores, low enough to keep a 56-page file tractable.
DEFAULT_DPI = 200

#: PDF user space is 72 units per inch.
_PDF_UNITS_PER_INCH = 72.0

#: Recognitions below this confidence are dropped as noise.
_MIN_TEXT_CONFIDENCE = 0.5


@lru_cache(maxsize=1)
def _engine() -> Any:
    """Build the OCR engine once and reuse it.

    Model loading costs seconds, which would otherwise be paid per page.
    """
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise DocumentLoadError(
            "OCR support needs rapidocr-onnxruntime. Install it with "
            "'pip install rapidocr-onnxruntime', or disable OCR by setting "
            "ExtractionConfig.enable_ocr to False."
        ) from exc
    return RapidOCR()


class OcrPdfLoader(DocumentLoader):
    """Read a scanned PDF by rendering each page and recognising its text."""

    name = OCR_LOADER_NAME

    def __init__(self, dpi: int = DEFAULT_DPI) -> None:
        # A fallback only. The resolution actually used comes from the
        # ExtractionConfig handed to load(), because the loader is registered
        # once as a singleton and a document that needs a different resolution
        # cannot be given its own instance.
        self._dpi = dpi

    def _resolution(self, config: ExtractionConfig) -> int:
        """The DPI to render at: the caller's setting, or this loader's default.

        ``ExtractionConfig.ocr_dpi`` existed and was documented from the start
        but nothing ever read it - the registered loader used its own constant,
        so raising the setting had no effect. One scanned competition in this
        corpus needs a higher resolution than the rest, and this is what lets it
        have one without changing the default for the 41 documents that never
        reach the OCR path at all.
        """
        return getattr(config, "ocr_dpi", None) or self._dpi

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({".pdf"})

    def load(self, path: Path, config: ExtractionConfig) -> LoadedDocument:
        """Render and recognise every page of *path*.

        Raises:
            DocumentLoadError: The PDF could not be rendered.
            UnreadableDocumentError: OCR produced nothing usable.
        """
        try:
            import pypdfium2
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise DocumentLoadError(
                "OCR support needs pypdfium2 to render pages. Install it with "
                "'pip install pypdfium2'."
            ) from exc

        if not path_exists(path):
            raise DocumentLoadError(f"File does not exist: {path.name}")

        engine = _engine()
        dpi = self._resolution(config)
        scale = dpi / _PDF_UNITS_PER_INCH

        logger.info(
            "Running OCR on %s at %d dpi - this is slower than a text layer",
            path.name,
            dpi,
            extra={"event": "ocr.start", "dpi": dpi},
        )

        pages: list[PageContent] = []
        words_by_page: dict[int, tuple[Word, ...]] = {}

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                pdf = pypdfium2.PdfDocument(long_path(path))
                try:
                    if len(pdf) > config.max_pages:
                        raise DocumentLoadError(
                            f"PDF has {len(pdf)} pages, above the "
                            f"{config.max_pages} limit"
                        )
                    for index in range(len(pdf)):
                        page_words, text = self._read_page(
                            pdf, engine, index, scale
                        )
                        number = index + 1
                        words_by_page[number] = page_words
                        pages.append(PageContent(number=number, text=text))
                finally:
                    pdf.close()
        except DocumentLoadError:
            raise
        except Exception as exc:
            raise DocumentLoadError(f"Could not OCR the PDF: {exc}") from exc

        document = LoadedDocument(
            path=path,
            display_name=path.name,
            media_type="application/pdf",
            pages=pages,
            sha256=sha256_file(path),
            metadata={"loader": self.name, "ocr_dpi": dpi},
        )
        document._word_supplier = lambda n: words_by_page.get(n, ())

        if document.char_count < config.min_text_chars:
            raise UnreadableDocumentError(
                f"OCR recognised only {document.char_count} characters across "
                f"{document.page_count} pages - the scan may be too poor to read"
            )

        logger.info(
            "OCR complete for %s: %d characters across %d pages",
            path.name,
            document.char_count,
            document.page_count,
            extra={"event": "ocr.done", "chars": document.char_count},
        )
        return document

    # -- internals ---------------------------------------------------------

    def _read_page(
        self, pdf: Any, engine: Any, index: int, scale: float
    ) -> tuple[tuple[Word, ...], str]:
        """Render one page and recognise its contents."""
        page = pdf[index]
        try:
            bitmap = page.render(scale=scale)
            image = bitmap.to_pil()
        finally:
            page.close()

        try:
            detections, _ = engine(image)
        except Exception as exc:
            logger.warning("OCR failed on page %d: %s", index + 1, exc)
            return (), ""

        return self._to_words(detections or (), index + 1, scale)

    @staticmethod
    def _to_words(
        detections: Sequence[Any], page_number: int, scale: float
    ) -> tuple[tuple[Word, ...], str]:
        """Convert OCR detections into positioned words in PDF coordinates.

        Each detection is one recognised text box. Its corners are averaged into
        an axis-aligned box and divided by the render scale, putting it back in
        the same coordinate space the text-layer loader produces - so the row
        parser cannot tell the difference.
        """
        words: list[Word] = []
        for detection in detections:
            try:
                box, text, confidence = detection[0], detection[1], detection[2]
            except (TypeError, IndexError):
                continue
            if not text or float(confidence) < _MIN_TEXT_CONFIDENCE:
                continue

            xs = [float(point[0]) / scale for point in box]
            ys = [float(point[1]) / scale for point in box]

            # A recognised box often spans several columns. Splitting it on
            # whitespace and apportioning the width keeps individual scores
            # separable, which is what the column-gap segmentation needs.
            tokens = str(text).split()
            if not tokens:
                continue

            left, right = min(xs), max(xs)
            top, bottom = min(ys), max(ys)
            total = sum(len(token) for token in tokens)
            cursor = left
            span = right - left

            for token in tokens:
                width = span * (len(token) / total) if total else 0.0
                words.append(
                    Word(
                        text=token,
                        x0=cursor,
                        x1=cursor + width,
                        top=top,
                        bottom=bottom,
                        page=page_number,
                    )
                )
                cursor += width

        words.sort(key=lambda w: (w.top, w.x0))
        return tuple(words), _as_lines(words)

def _as_lines(words: Sequence[Word], tolerance: float = 4.0) -> str:
    """Render recognised words as newline-separated visual lines.

    The line breaks matter as much as the words. Callers treat page text as a
    text layer and reason line by line - the page pre-filter, for instance,
    skips any line naming several athletes, since that is a four-across entry
    list. Joining a whole page into one string made every page look like one
    such line, so every page of a scanned document was skipped and nothing was
    ever extracted from it.
    """
    lines: list[list[Word]] = []
    anchor = None

    for word in words:
        if anchor is None or abs(word.top - anchor) > tolerance:
            lines.append([word])
            anchor = word.top
        else:
            lines[-1].append(word)

    return "\n".join(
        " ".join(w.text for w in sorted(line, key=lambda w: w.x0)) for line in lines
    )


LOADERS.register(OcrPdfLoader.name, OcrPdfLoader())
