"""The 46th NTPC Junior Nationals, Jaipur 2026 pack.

Seven documents describe this championship where Katra had three: a tour
report, a Performance Manager's observations, two coaches' competition reports,
a sports science heart-rate study, a physiotherapy record, and the generated
squad analysis. Six narratives and one data part, in that order.

The ordering is by function rather than by date: management first (the Sports
Manager, then the Performance Manager he handed over to), then coaching, then
the support services, then the data. A reader who stops after Part B has the
whole championship; a reader who goes on gets progressively closer to the
individual arrow.

Two of the six disagree with the others on a figure, and the disagreements are
recorded on the contents page rather than resolved inside anybody's report.
Both were checked against the project's own extraction of the official result
sheets before that note was written.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from hpd_report.junior_nationals_2026_content import (
    PART_A, PART_B, PART_C, PART_D, PART_E, PART_F, PART_G,
)
from hpd_report.profile import CoverFigure, DriveSource, Insight, Tournament

__all__ = ["TOURNAMENT"]

_ROOT: Final[Path] = Path(__file__).resolve().parent.parent

_COMPETITION: Final[str] = (
    "46th NTPC Junior National Archery Championship"
)

_FOLDER: Final[str] = (
    "https://drive.google.com/drive/folders/1BIapEu8Cg-Or1kcyisYylcvUVb3XBK2Q"
)


TOURNAMENT: Final[Tournament] = Tournament(
    slug="junior-nationals-2026",
    competition=_COMPETITION,
    short_name="46th Junior Nationals, Jaipur 2026",
    venue="Jagatpura Shooting Range, Jaipur, Rajasthan",
    dates="20 to 26 October 2026",

    squad_dir=(
        _ROOT / "Results" / "Squad Reports"
        / "46th NTPC Junior Recurve Compound Indian Round National Men Women Arch 2026-10-21"
    ),
    out_dir=(_ROOT / "Results" / "HPD Reports"
             / "46th Junior Nationals Jaipur 2026"),
    out_pdf_name=("46th Junior Nationals Jaipur 2026 - "
                  "Combined Report for HPD.pdf"),

    cover_title="Tour and Squad<br/>Performance Report",
    byline_name="Anshuman Dixit",
    byline_role="Sports Data Scientist &mdash; Archery",
    cover_figures=(
        CoverFigure("7", "archers"),
        CoverFigure("3", "medals"),
        CoverFigure("7/7", "at world top-32"),
        CoverFigure("1 of 7", "into R16"),
        CoverFigure("76.3", "mean rating"),
    ),
    cover_foot=(
        "seven reports in one document, {total} pages. "
        "Parts A to F are the tour, management, coaching and support-service "
        "reports, reproduced unedited and credited to their authors. Part G is "
        "the generated squad performance analysis, appended as produced."
    ),

    contents_lead=(
        f"This document carries the seven reports written after the "
        f"{_COMPETITION} at Jaipur. They were written separately, by the "
        "Sports Manager, the Performance Manager, two coaches, the sports "
        "scientist, the physiotherapist and the analyst. Six of the seven "
        "reach the same finding about this championship, and they reach it "
        "from six directions."
    ),
    document_notes=(
        "Parts A to F have been set in the organisation's report style so that "
        "the seven documents read as one. No wording, figure or judgement has "
        "been changed, added or removed in any of them; the structure, "
        "headings and tables are presentation only, and each part opens with a "
        "block naming its author and the original file. Two mechanical "
        "corrections were made: hyphens and line breaks introduced by the "
        "original page layout are removed, and tables flattened by text "
        "extraction are set back into the columns their author built.",
        "Part G is the report <code>build_competition_report.py</code> "
        "generated on 4 November 2026, cover and audit trail included, "
        "re-printed from that same file so that it sets at the same size as "
        "the other parts. Its text is checked character for character against "
        "the generated report. Page numbers are stamped by this compilation "
        "and are not part of the original documents.",
        "<strong>Where the reports disagree.</strong> Part E gives Varuni's "
        "qualification score as 687 (340 + 347); Parts A and C give 686, which "
        "is what the official result sheet records and what Part G analyses. "
        "Part A counts two medals and Part C counts three: both record the "
        "mixed-team gold and bronze, and Part C additionally counts Atharva "
        "Sharma's qualification-round silver. Neither is an individual "
        "elimination medal, and the result sheets confirm that no VBF archer "
        "reached an individual medal match. Both statements stand as their "
        "authors wrote them. The championship also included an Indian Round "
        "that this project does not extract; no VBF archer entered it, so "
        "nothing in Part G is affected.",
    ),

    summary_heading="What the reports agree on",
    summary_lead=(
        "Seven archers competed, six recurve and one compound. All seven met "
        "the world top-32 qualification standard for their category, four of "
        "the five recurve men qualified inside the top eleven of the field, "
        "and one of the seven reached a round of sixteen. Six reports describe "
        "that gap, from the result sheet down to the individual arrow and the "
        "heart rate behind it."
    ),
    insights=(
        Insight(
            tone="negative",
            observation="Qualification does not transfer, and it fails at the "
                        "same stage every time.",
            evidence="All six recurve archers reached the bracket and four won "
                     "a match; none reached the last sixteen. The four losses "
                     "were all at the round of thirty-two &mdash; 4&ndash;6, "
                     "4&ndash;6, 1&ndash;7 and 2&ndash;6 &mdash; against "
                     "qualification ranks of 2nd, 4th, 5th and 11th.",
            reason="Section A.3, from the tournament result sheet, and "
                   "independently in B.5. Verified against this project's "
                   "extraction of the official brackets.",
        ),
        Insight(
            tone="negative",
            observation="One coach's attendance is the only issue in this pack "
                        "raised twice, independently.",
            evidence="A.6 records Coach Deepak Malik absent from training on "
                     "21 October and arriving late on 22 October after "
                     "competition had started. B.3, written by the Performance "
                     "Manager covering a different part of the championship, "
                     "records the same absence and late arrival on at least "
                     "two competition days.",
            reason="Sections A.6 and B.3. The Sports Manager and the "
                   "Performance Manager were reporting separately and agree.",
        ),
        Insight(
            tone="watch",
            observation="The match-play gap has a measured physiological "
                        "signature, not only an observed one.",
            evidence="Varuni's 10/X rate in eliminations fell from 69% below "
                     "140 bpm to 43% at or above 150 bpm, and her match mean "
                     "rose 138 &rarr; 146 &rarr; 150 bpm as the opponent's "
                     "seed improved. In the end that decided Dnyanesh's loss "
                     "his release HR ran 141 &rarr; 153 &rarr; 158 bpm for "
                     "scores of 9, 9, 8.",
            reason="Sections E.3 and E.4, from arrow-by-arrow heart rate. It "
                   "is the same finding as A.3 and D.5, measured rather than "
                   "inferred.",
        ),
        Insight(
            tone="watch",
            observation="Two of the seven carried an illness through their "
                        "competition days, and five of the six reports do not "
                        "mention it.",
            evidence="Atharva Sharma was treated for fever and headache at "
                     "23:30 the night before qualification and again on the "
                     "ground the next morning. Varuni was treated for a sore "
                     "throat on 23 October and for vomiting and nausea on the "
                     "evening of 24 October, between her two competition days.",
            reason="Part F, the physiotherapy record. Recorded as context for "
                   "the performance discussion in Parts A to E, which does not "
                   "take it into account. Association only; no causal claim is "
                   "made here.",
        ),
        Insight(
            tone="positive",
            observation="The qualification form behind those exits is at world "
                        "standard.",
            evidence="7 of 7 rated entries met or exceeded the world top-32 "
                     "qualification standard for their category. Six of seven "
                     "improved on their one-year average, three show a "
                     "sustained upward trajectory across their whole record "
                     "rather than one good day, and Atharva Sharma's 673 "
                     "placed him 2nd in a field of 115.",
            reason="Part G, from the national and international qualification "
                   "datasets and the Phase 1 world benchmarks.",
        ),
        Insight(
            tone="positive",
            observation="The squad's one round-of-sixteen exit was a "
                        "three-point loss to the archer who won the event.",
            evidence="Varuni won 145&ndash;139 and 140&ndash;135 before losing "
                     "143&ndash;146 to Prithika Pradeep, the 2nd seed, who "
                     "went on to take the Compound Women gold.",
            reason="This project's extraction of the official brackets and "
                   "final ranks. None of the six narrative reports records who "
                   "the opponent went on to beat, and it changes how that exit "
                   "should be read.",
        ),
    ),
    callout=(
        "<strong>The recommendation the reports converge on</strong> is at A.4: "
        "make match-play a scored, standing fixture under the full set system "
        "with a knockout win rate logged per archer alongside the "
        "qualification average; train the situations that decide matches "
        "&mdash; starting from a deficit, closing from in front, a daily "
        "shoot-off and a cold first arrow; add real consequence and bracket "
        "simulation against the archer's own seed; and issue a written T-1 "
        "protocol before departure. C.6 asks for the same 1v1 exposure and "
        "pressure simulation, D.6 for round-robin matches against fellow "
        "archers, and E.5 for pressure-simulation match play with an "
        "arousal-regulation routine before each end. Four authors, "
        "independently, ask for the same programme."
    ),

    parts=(PART_A, PART_B, PART_C, PART_D, PART_E, PART_F, PART_G),

    readme_heading=("46th NTPC Junior Nationals, Jaipur 2026 - report pack "
                    "for the HPD"),
    readme_body_note=(
        "Parts A to F are reproduced unedited - set in the house style, not "
        "rewritten.\nPart G is the report `build_competition_report.py` "
        "generated on 4 November\n2026, re-printed so that it sets at the same "
        "size as the other parts, with its\ntext checked character for "
        "character against the generated original.\n\nWhere two reports give "
        "different figures - Varuni's qualification score, and\nwhether the "
        "medal count is two or three - both stand as written and the\n"
        "disagreement is recorded on the contents page, checked against the\n"
        "official result sheets."
    ),
    drive_folder=_FOLDER,
    drive_sources=(
        DriveSource("A", "VBF_Tour_Report_Junior_Nationals_Jaipur_2026.pdf",
                    "https://drive.google.com/file/d/1dgTIsqj0jhOuWzmYfY4sEkx9pB-dU0BE/view"),
        DriveSource("B", "2026 Junior National Archery Championships Report.docx",
                    "https://drive.google.com/file/d/1zH7NSPPxfiGxV8lJSspwsE5K37whpFzt/view"),
        DriveSource("C", "VBF_Junior_National_Archery_Report_Jaipur_2026 2.pdf",
                    "https://drive.google.com/file/d/12t-FcLwmB54zIL26AeuG5LF3fVABns-S/view"),
        DriveSource("D", "Competition Report 46th ntpc Junior National.docx",
                    "https://drive.google.com/file/d/1rt6qEdqT2T5U9mIMSDjs6iDxTMbfQqwp/view"),
        DriveSource("E", "Sports Science Report_HR_Dnyanesh & Varuni_Junior National 2026_v2.docx",
                    "https://drive.google.com/file/d/1KP9yPaEKZzu9FFM4I-dE2rMjOD1LSOKX/view"),
        DriveSource("F", "Sports Physiotherapist Report- Archery Junior Nationals.docx",
                    "https://drive.google.com/file/d/1qbC-5AJ7kpZGsE5uBo9kW5_mQAUg-g5U/view"),
    ),
    athlete_reports_note=(
        "the individual athlete reports behind Part G.\n  Not bound into the "
        "main document, but they are the evidence for it and are\n  here if "
        "the HPD asks."
    ),

    pdf_subject=("Tour report, management and coaching reports, sports science "
                 "and physiotherapy reports, and squad performance analysis, "
                 "Jaipur, 20-26 October 2026"),
    pdf_keywords=("VBF, archery, 46th NTPC Junior National Archery "
                  "Championship, Jaipur, HPD"),
)
