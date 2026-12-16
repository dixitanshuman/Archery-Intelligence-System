"""One tournament's description of its own combined report.

The first of these packs was built for the 3rd NRT at Katra with the
competition name, the venue, the cover figures and the summary written into
``build_hpd_report.py`` as module constants. That was right for one tournament
and wrong for the second: the next pack would have meant either editing those
constants in place, losing the ability to rebuild the first, or copying eight
hundred lines of rendering to change a dozen strings in them.

So the rendering stays in the builder and everything that differs between
tournaments comes from a :class:`Tournament` described here. Adding a pack is
writing one profile; the builder is not touched.

What a profile does *not* hold is the narrative text. That lives beside it in a
module of its own, because it is long, it is somebody else's words, and it is
the part a reader may want to check against the original.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

__all__ = [
    "CoverFigure", "DriveSource", "Insight", "Part", "Tournament",
]


class Part:
    """One numbered part of the combined report.

    ``body`` is empty for the generated analysis, which is not authored here:
    it is appended as the PDF the generator produced, cover and all.
    """

    __slots__ = ("letter", "title", "short_title", "author", "body")

    def __init__(self, letter: str, title: str, short_title: str,
                 author: str, body: str = "") -> None:
        self.letter = letter
        self.title = title
        self.short_title = short_title
        self.author = author
        self.body = body


@dataclass(frozen=True)
class CoverFigure:
    """One figure in the row across the foot of the cover."""

    value: str
    label: str


@dataclass(frozen=True)
class Insight:
    """A finding in the summary section, set in the report's insight style.

    ``tone`` is the generated report's own vocabulary - ``positive``,
    ``negative`` or ``watch`` - so the summary reads in the same visual
    language as Part C rather than inventing a second one.
    """

    tone: str
    observation: str
    evidence: str
    reason: str


@dataclass(frozen=True)
class DriveSource:
    """Where one part's original is held, named in the folder's README."""

    letter: str
    filename: str
    url: str


@dataclass(frozen=True)
class Tournament:
    """Everything the builder needs that is particular to one tournament."""

    #: ``--tournament`` on the command line.
    slug: str

    #: The competition as it should be printed. HTML entities are allowed;
    #: they are turned back into characters for PDF metadata and bookmarks.
    competition: str
    #: Short enough for a running footer and a folder name.
    short_name: str
    venue: str
    dates: str

    #: Where the generated squad report is. Its HTML is the source of the
    #: stylesheet and the logos, and its PDF is the data part.
    squad_dir: Path
    #: Where the pack is written.
    out_dir: Path
    out_pdf_name: str

    #: The cover.
    cover_title: str
    byline_name: str
    byline_role: str
    cover_figures: tuple[CoverFigure, ...]
    cover_foot: str

    #: The contents page and the summary that follows it.
    contents_lead: str
    document_notes: tuple[str, ...]
    summary_heading: str
    summary_lead: str
    insights: tuple[Insight, ...]
    callout: str

    #: The parts, narrative first. Exactly one must have an empty ``body``:
    #: the generated analysis, which is appended rather than rendered.
    parts: tuple[Part, ...]

    #: The README written beside the PDF.
    readme_heading: str
    readme_body_note: str
    drive_folder: str
    drive_sources: tuple[DriveSource, ...]
    athlete_reports_note: str

    #: PDF metadata.
    pdf_subject: str
    pdf_keywords: str

    #: Rows for the README's part table are derived from ``parts``.
    source_report_copies: tuple[tuple[str, str], ...] = field(default=())

    # ---------------------------------------------------------------- #

    @property
    def squad_html(self) -> Path:
        return self.squad_dir / "1 Overall Report.html"

    @property
    def squad_pdf(self) -> Path:
        return self.squad_dir / "1 Overall Report.pdf"

    @property
    def out_pdf(self) -> Path:
        return self.out_dir / self.out_pdf_name

    @property
    def narrative_parts(self) -> tuple[Part, ...]:
        """The parts this builder renders from marked-up text."""
        return tuple(p for p in self.parts if p.body)

    @property
    def data_part(self) -> Part:
        """The generated analysis, appended as produced.

        Raises:
            ValueError: The profile does not describe exactly one part without
                a body, so it is not clear which part is the generated one.
        """
        appended = [p for p in self.parts if not p.body]
        if len(appended) != 1:
            raise ValueError(
                f"{self.slug}: expected exactly one part with no body - the "
                f"generated analysis - but found {len(appended)}."
            )
        return appended[0]


#: Registered profiles, keyed by slug. Imported lazily by the builder so that a
#: syntax error in one tournament's content does not stop another being built.
PROFILES: Final[dict[str, str]] = {
    "katra-2026": "hpd_report.katra_2026",
    "junior-nationals-2026": "hpd_report.junior_nationals_2026",
    "senior-nationals-2026": "hpd_report.senior_nationals_2026",
}
