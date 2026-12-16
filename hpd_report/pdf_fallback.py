"""The handful of PDF operations the pack builder needs, without MuPDF.

``build_hpd_report.py`` was written against PyMuPDF, which is a Python wrapper
around a native library. On this machine that library no longer loads: the
import fails with *"DLL load failed while importing _mupdf: An Application
Control policy has blocked this file"*, which is a Windows policy decision and
not something a project should try to work around. Reinstalling does not help,
because every PyMuPDF wheel ships the same unsigned binary.

So the builder asks for PyMuPDF and falls back to this module, which does the
same five things on `pypdf` - pure Python, nothing to load:

===========================  ====================================
``fitz.open(path)``          read a PDF, or open an empty one
``doc.page_count``           how many pages
``page.get_text()``          the page's text, for the probes
``doc.insert_pdf(other)``    concatenate
``page.insert_text(...)``    stamp the running footer
``doc.set_toc`` / metadata   bookmarks and document properties
===========================  ====================================

It deliberately implements no more than that, and the names match PyMuPDF's so
that the builder reads the same whichever one it got. If the native library
starts loading again the fallback simply stops being used.

**The footer is the only part that is not a thin wrapper.** pypdf has no
drawing API, so each stamped page gets a one-page overlay built here by hand:
a content stream of ``BT ... Tj ... ET`` in Helvetica, which is one of the
fourteen fonts every PDF reader carries, so nothing is embedded. Right-aligning
the page number needs the font's own character widths, and the label is only
ever digits, spaces and the word "of", so the width table below covers exactly
the characters that can appear in one and falls back to the digit width for
anything else.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Final, Iterator, Sequence

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject,
)

__all__ = ["Document", "open", "get_text_length"]


#: Helvetica advance widths, in 1/1000 em, for the characters a running footer
#: label can hold. The label is f"{page} of {total}".
_WIDTHS: Final[dict[str, int]] = {
    " ": 278, "0": 556, "1": 556, "2": 556, "3": 556, "4": 556,
    "5": 556, "6": 556, "7": 556, "8": 556, "9": 556, "o": 556, "f": 278,
}
_DEFAULT_WIDTH: Final[int] = 556


def get_text_length(text: str, *, fontname: str = "helv",
                    fontsize: float = 11.0) -> float:
    """The width of *text* set in Helvetica at *fontsize*, in points."""
    del fontname  # Helvetica is the only font this module sets.
    thousandths = sum(_WIDTHS.get(ch, _DEFAULT_WIDTH) for ch in text)
    return thousandths * fontsize / 1000.0


def _raw(data: bytes) -> DecodedStreamObject:
    """A content stream holding *data* and nothing else."""
    stream = DecodedStreamObject()
    stream.set_data(data)
    return stream


def _escape(text: str) -> bytes:
    """*text* as a PDF literal string, in WinAnsi."""
    encoded = text.encode("cp1252", errors="replace")
    for char, replacement in ((b"\\", b"\\\\"), (b"(", b"\\("), (b")", b"\\)")):
        encoded = encoded.replace(char, replacement)
    return encoded


class _Rect:
    """Just the two numbers the builder reads off a page rectangle."""

    __slots__ = ("width", "height")

    def __init__(self, width: float, height: float) -> None:
        self.width = width
        self.height = height


class Page:
    """One page of a :class:`Document`."""

    __slots__ = ("_page", "_stamps", "_writer")

    def __init__(self, page: Any, writer: PdfWriter) -> None:
        self._page = page
        self._writer = writer
        self._stamps: list[tuple[tuple[float, float], str, float,
                                 tuple[float, float, float]]] = []

    @property
    def rect(self) -> _Rect:
        box = self._page.mediabox
        return _Rect(float(box.width), float(box.height))

    def get_text(self) -> str:
        try:
            return self._page.extract_text() or ""
        except Exception:                     # a page pypdf cannot read
            return ""

    def insert_text(self, point: Sequence[float], text: str, *,
                    fontname: str = "helv", fontsize: float = 11.0,
                    color: tuple[float, float, float] = (0, 0, 0)) -> None:
        """Queue *text* at *point*, with PyMuPDF's top-left origin.

        Queued rather than drawn, so that a page stamped twice costs one
        overlay rather than two.
        """
        del fontname
        self._stamps.append(((float(point[0]), float(point[1])), text,
                             fontsize, color))

    def _apply(self) -> None:
        """Draw everything queued, as a single overlay."""
        if not self._stamps:
            return
        height = self.rect.height
        parts = [b"q"]
        for (x, y), text, size, (red, green, blue) in self._stamps:
            parts.append(
                b"BT /F1 %s Tf %s %s %s rg %s %s Td (%s) Tj ET" % (
                    b"%.2f" % size,
                    b"%.4f" % red, b"%.4f" % green, b"%.4f" % blue,
                    b"%.2f" % x,
                    b"%.2f" % (height - y),   # PDF counts up from the foot
                    _escape(text),
                )
            )
        parts.append(b"Q")

        stream = DecodedStreamObject()
        stream.set_data(b"\n".join(parts))
        # Registered with the writer so that it is written as an indirect
        # object: a content stream held directly on the page cannot be cloned,
        # and the finished file would not survive being read back.
        stream_ref = self._writer._add_object(stream)

        font = DictionaryObject()
        font[NameObject("/Type")] = NameObject("/Font")
        font[NameObject("/Subtype")] = NameObject("/Type1")
        font[NameObject("/BaseFont")] = NameObject("/Helvetica")
        font[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
        fonts = DictionaryObject()
        fonts[NameObject("/F1")] = font
        resources = DictionaryObject()
        resources[NameObject("/Font")] = fonts

        page = self._page
        existing = page.get(NameObject("/Contents"))
        contents = ArrayObject()
        # The page's own stream is wrapped in q ... Q first. A browser's print
        # output sets a scale and a translation and does not restore them, and
        # an overlay appended after it would inherit both - the footer came out
        # a third of its size in the top margin. Saving the graphics state
        # before that stream and restoring it afterwards puts the overlay back
        # on the page's own coordinates.
        contents.append(self._writer._add_object(_raw(b"q")))
        if isinstance(existing, ArrayObject):
            contents.extend(existing)
        elif existing is not None:
            contents.append(existing)
        contents.append(self._writer._add_object(_raw(b"Q")))
        contents.append(stream_ref)
        page[NameObject("/Contents")] = contents

        # The overlay's font must be reachable from the page's own resources.
        page_resources = page.get(NameObject("/Resources"))
        if page_resources is None:
            page[NameObject("/Resources")] = resources
        else:
            page_fonts = page_resources.get(NameObject("/Font"))
            if page_fonts is None:
                page_resources[NameObject("/Font")] = fonts
            else:
                page_fonts[NameObject("/F1_hpd")] = font
                # Use the name that is actually free on this page.
                data = stream.get_data().replace(b"/F1 ", b"/F1_hpd ")
                stream.set_data(data)
        self._stamps.clear()


class Document:
    """A PDF being read, or one being assembled."""

    def __init__(self, path: Path | str | None = None) -> None:
        self._writer = PdfWriter()
        self._pages: list[Page] = []
        self._toc: list[list] = []
        self._metadata: dict[str, str] = {}
        if path is not None:
            self._writer.append(PdfReader(str(path)))
            self._pages = [Page(p, self._writer) for p in self._writer.pages]

    # -- reading ---------------------------------------------------------- #

    @property
    def page_count(self) -> int:
        return len(self._writer.pages)

    def __iter__(self) -> Iterator[Page]:
        self._sync()
        return iter(self._pages)

    def __enter__(self) -> "Document":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._pages.clear()

    # -- assembling ------------------------------------------------------- #

    def _sync(self) -> None:
        """Keep the page wrappers in step with the writer's pages."""
        if len(self._pages) != len(self._writer.pages):
            known = {id(p._page): p for p in self._pages}
            self._pages = [known.get(id(page), Page(page, self._writer))
                           for page in self._writer.pages]

    def insert_pdf(self, other: "Document") -> None:
        for page in other._writer.pages:
            self._writer.add_page(page)
        self._sync()

    def set_toc(self, entries: Sequence[Sequence[Any]]) -> None:
        """PyMuPDF's ``[level, title, page]`` rows, one flat level deep."""
        self._toc = [list(row) for row in entries]

    def set_metadata(self, values: dict[str, str]) -> None:
        self._metadata = dict(values)

    def save(self, target: Path | str, **_: object) -> None:
        self._sync()
        for page in self._pages:
            page._apply()
        for row in self._toc:
            _, title, page_number = row[0], row[1], row[2]
            self._writer.add_outline_item(title, max(int(page_number) - 1, 0))
        if self._metadata:
            self._writer.add_metadata({
                f"/{key.capitalize()}": value
                for key, value in self._metadata.items()
            })
        self._writer.compress_identical_objects()
        with io.open(str(target), "wb") as handle:
            self._writer.write(handle)


def open(path: Path | str | None = None) -> Document:   # noqa: A001
    """PyMuPDF's ``fitz.open`` - a file, or an empty document with no path."""
    return Document(path)
