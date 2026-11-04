"""The 3rd NRT, Katra 2026 pack - the first of these, built 5 October 2026.

Everything here was module-level constant in ``build_hpd_report.py`` until the
second tournament needed the same machinery. The wording is unchanged, so this
pack still rebuilds exactly as it was sent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from hpd_report.content import PART_A, PART_B, PART_C
from hpd_report.profile import CoverFigure, DriveSource, Insight, Tournament

__all__ = ["TOURNAMENT"]

_ROOT: Final[Path] = Path(__file__).resolve().parent.parent

_COMPETITION: Final[str] = "3rd NTPC National Ranking Archery Tournament"


TOURNAMENT: Final[Tournament] = Tournament(
    slug="katra-2026",
    competition=_COMPETITION,
    short_name="3rd NRT Katra 2026",
    venue=("Shri Mata Vaishno Devi Shrine Board Sports Stadium, "
           "Katra, Jammu &amp; Kashmir"),
    dates="12 to 21 September 2026",

    squad_dir=(_ROOT / "Results" / "Squad Reports"
               / "3rd NTPC National Ranking Archery Tournament 2026-09-12"),
    out_dir=_ROOT / "Results" / "HPD Reports" / "3rd NRT Katra 2026",
    out_pdf_name="3rd NRT Katra 2026 - Combined Report for HPD.pdf",

    cover_title="Tour and Squad<br/>Performance Report",
    byline_name="Anshuman Dixit",
    byline_role="Data Scientist",
    cover_figures=(
        CoverFigure("19", "archers"),
        CoverFigure("13", "top 16"),
        CoverFigure("3", "podiums"),
        CoverFigure("23%", "conversion"),
        CoverFigure("57.3", "mean rating"),
    ),
    cover_foot=(
        "three reports in one document, {total} pages. "
        "Parts A and B are the tour and coaching reports, reproduced unedited "
        "and credited to their authors. Part C is the generated squad "
        "performance analysis, appended as produced."
    ),

    contents_lead=(
        f"This document carries the three reports written after the "
        f"{_COMPETITION} at Katra. They were written separately, by the Sports "
        "Manager, a coach and the analyst, and they reach the same finding "
        "from three directions."
    ),
    document_notes=(
        "Parts A and B have been set in the organisation's report style so "
        "that the three documents read as one. No wording has been changed, "
        "added or removed in either; the structure, headings and tables are "
        "presentation only, and each part opens with a block naming its author "
        "and the original file.",
        "Part C is the report <code>build_competition_report.py</code> "
        "generated on 23 September 2026, cover and audit trail included, "
        "re-printed from that same file so that it sets at the same size as "
        "the other parts. Its text is checked character for character against "
        "the generated report. Page numbers are stamped by this compilation "
        "and are not part of the original documents.",
    ),

    summary_heading="What the three reports agree on",
    summary_lead=(
        "Thirteen of nineteen archers reached the Top 16 of their category; "
        "three finished on the podium. Qualification form is competitive at "
        "national ranking level and the contingent is not converting it in "
        "head-to-head matches. Each report reaches that from its own evidence."
    ),
    insights=(
        Insight(
            tone="negative",
            observation="Conversion, not qualification, is the gap.",
            evidence="Part A records 13 Top 16 places against 3 podiums, a "
                     "23 per cent conversion, with three of the losing margins "
                     "at a single point.",
            reason="Section A.6, from the tournament result sheet.",
        ),
        Insight(
            tone="watch",
            observation="Shooting form deteriorates as a competition progresses.",
            evidence="Coach Jongwoo Park names inconsistent rhythm and a loss "
                     "of simple repeatable execution under pressure, with "
                     "Paras Hooda first in qualification and 1&ndash;3 in the "
                     "match rounds &mdash; a pattern recurring across "
                     "tournaments.",
            reason="Section A.4, from coaching observation on the field.",
        ),
        Insight(
            tone="watch",
            observation="Pre-competition routine is incomplete at Sub-Junior level.",
            evidence="Coach Kokkula Sandeep reports warm-up procedure and "
                     "mental preparation being skipped, with archers entering "
                     "competition before completing any pre-competition ritual.",
            reason="Section B.1, from the Sub-Junior batch.",
        ),
        Insight(
            tone="positive",
            observation="The qualification form behind those placings is real.",
            evidence="11 of 19 rated entries met or exceeded the world top-32 "
                     "qualification standard for their category; 6 entries "
                     "show a sustained upward trajectory across their whole "
                     "record rather than one good day.",
            reason="Part C, from the national and international qualification "
                   "datasets and the Phase 1 world benchmarks.",
        ),
    ),
    callout=(
        "<strong>The recommendation the three reports converge on</strong> is "
        "at A.6: a structured match-play programme before the 4th NRAT, "
        "covering competition simulation under scoring pressure, shot-timing "
        "discipline, psychological support, an individual case review for "
        "Paras Hooda, and recording match-round win-loss ratios so that "
        "conversion is measured rather than observed after the event."
    ),

    parts=(PART_A, PART_B, PART_C),

    readme_heading="3rd NRT, Katra 2026 - report pack for the HPD",
    readme_body_note=(
        "Parts A and B are reproduced unedited - set in the house style, not "
        "rewritten.\nPart C is the report `build_competition_report.py` "
        "generated on 23 September\n2026, re-printed so that it sets at the "
        "same size as the other parts, with its\ntext checked character for "
        "character against the generated original."
    ),
    drive_folder=(
        "https://drive.google.com/drive/folders/1eT0nUzYEJLcyMQMsl4DrYuxyBaMfkwKv"
    ),
    drive_sources=(
        DriveSource("A", "3rd_NRAT_Katra_2026_Tour_Report_Mayank&Jongwoo.pdf",
                    "https://drive.google.com/file/d/1tMN5875pnpmQ66q0eqycwCPljcLmHqkw/view"),
        DriveSource("B", "Competition Report.docx",
                    "https://drive.google.com/file/d/1zEtiryLa-p63dWn94AWd7SqMsHZM_bkU/view"),
    ),
    athlete_reports_note=(
        "the 19 individual athlete reports behind Part C.\n  Deliberately not "
        "bound into the main document, which would take it past 250\n  pages, "
        "but they are the evidence for it and are here if the HPD asks."
    ),

    pdf_subject=("Tour report, coaching reports and squad performance "
                 "analysis, Katra, 12-21 September 2026"),
    pdf_keywords="VBF, archery, 3rd NRAT, Katra, HPD",
)
