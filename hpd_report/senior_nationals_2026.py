"""The NTPC Senior Nationals, Shillong 2026 pack.

Six documents describe this championship: the Sports Manager's tour report, the
Performance Manager's observations, a coach's competition report, the sport
psychologist's post-tournament feedback, the physiotherapy record, and the
generated squad analysis. Five narratives and one data part, in that order.

The ordering is by function rather than by date: management first (the Sports
Manager, then the Performance Manager), then coaching, then the support
services, then the data. A reader who stops after Part B has the whole
championship; a reader who goes on gets progressively closer to the individual
arrow.

Two things separate this pack from the Jaipur one. The first is that the data
part had to be rebuilt before it could be bound in: the result sheet prints the
one recurve woman in the squad a letter short and with no registration number,
so the 9 December report analysed twelve of the thirteen archers who travelled
and recorded the thirteenth as absent. She was identified from the document's
own team sheet, the workbooks were refreshed and the report regenerated on 14
December, and she is in it - with a top-sixteen finish that no report in this
pack had attributed to her.

The second is that the disagreements here are about ranks rather than scores.
Four of the psychology report's placings sit exactly one ahead of the printed
result sheet. Both figures stand as written, and the note on the contents page
says which is which.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from hpd_report.profile import CoverFigure, DriveSource, Insight, Tournament
from hpd_report.senior_nationals_2026_content import (
    PART_A, PART_B, PART_C, PART_D, PART_E, PART_F,
)

__all__ = ["TOURNAMENT"]

_ROOT: Final[Path] = Path(__file__).resolve().parent.parent

_COMPETITION: Final[str] = (
    "33rd NTPC Senior Indian Round, 22nd NTPC Senior Compound and 46th NTPC "
    "Senior Recurve (M&amp;W) National Archery Championship"
)

_FOLDER: Final[str] = (
    "https://drive.google.com/drive/folders/1xkINx4nnAbZbPzKE4BL4Obce0apIpIoi"
)


TOURNAMENT: Final[Tournament] = Tournament(
    slug="senior-nationals-2026",
    competition=_COMPETITION,
    short_name="Senior Nationals, Shillong 2026",
    venue=("Parade Ground cum Centre of Excellence for Archery, "
           "Mawdiangdiang, New Shillong, Meghalaya"),
    dates="11 to 18 November 2026",

    squad_dir=(
        _ROOT / "Results" / "Squad Reports"
        / "33rd NTPC Senior Indian Round 22nd NTPC Senior Compound and 46th NTPC  2026-11-11"
    ),
    out_dir=(_ROOT / "Results" / "HPD Reports"
             / "Senior Nationals Shillong 2026"),
    out_pdf_name=("Senior Nationals Shillong 2026 - "
                  "Combined Report for HPD.pdf"),

    cover_title="Tour and Squad<br/>Performance Report",
    byline_name="Anshuman Dixit",
    byline_role="Sports Data Scientist &mdash; Archery",
    cover_figures=(
        CoverFigure("13", "archers"),
        CoverFigure("0", "medals"),
        CoverFigure("9/13", "at world top-32"),
        CoverFigure("5 of 13", "into the last 16"),
        CoverFigure("58.9", "mean rating"),
    ),
    cover_foot=(
        "six reports in one document, {total} pages. "
        "Parts A to E are the tour, management, coaching and support-service "
        "reports, reproduced unedited and credited to their authors. Part F is "
        "the generated squad performance analysis, appended as produced."
    ),

    contents_lead=(
        "This document carries the six reports written after the NTPC Senior "
        "National Archery Championships at Shillong. They were written "
        "separately, by the Sports Manager, the Performance Manager, a coach, "
        "the sport psychologist, the physiotherapist and the analyst. "
        "Thirteen archers travelled, nine of their thirteen entries were shot "
        "at world top-32 qualification standard, and the squad came home "
        "without an individual medal. Five of the six reports describe the "
        "same gap between the ranking round and the bracket, and they describe "
        "it from five directions."
    ),
    document_notes=(
        "Parts A to E are set in the organisation's report style so the six "
        "documents read as one. No wording, figure or judgement has been "
        "changed, added or removed; the structure, headings and tables are "
        "presentation only, and each part opens with a block naming its "
        "author and source file. Two mechanical corrections were made: "
        "hyphens and line breaks left by the original page layout are "
        "removed, and tables flattened by text extraction are set back into "
        "their author's columns. Part D is the exception and says so where it "
        "begins: its three-column athlete table cannot set at this width, so "
        "each archer has a heading and her observations follow as bullets.",
        "Part F is the report Rita Reporter generated on 14 December 2026, "
        "cover and audit trail included, re-printed from that file so it sets "
        "at the same size as the other parts, checked against it character "
        "for character. Page numbers are stamped by this compilation, not by "
        "the original documents.",
        "<strong>The thirteenth archer.</strong> The result sheet enters "
        "Tamnna Deshwal as &ldquo;TAMNNA DESHWA&rdquo; with no registration "
        "number, so the squad report of 9 December matched twelve of the "
        "thirteen who travelled and listed her absent. The team sheet names her state, the roster holds one archer "
        "of that name in it, and on that evidence the entry was identified "
        "and Part F regenerated: she qualified 12th of 107 and reached the "
        "round of sixteen. Part F's figures therefore differ from the 9 December file, both for that "
        "reason and because the generator has since moved to its current "
        "rating model and age bands.",
        "<strong>Where the reports disagree.</strong> Part D gives Paras 7th "
        "where the printed result sheet gives 6th, which Part F analyses. "
        "Four more of Part D's placings sit one ahead of the printed "
        "sheet &mdash; Dnyanesh 16th against 15th, Mahesh 18th against 17th, "
        "Amit 19th against 18th, Saloni 681 and 40th against 680 and 41st "
        "&mdash; and Part C gives Amit 19th as well. Part B names Paras the "
        "next best performer after Ujwal, where Part F puts Dnyanesh 11th and "
        "Paras 15th; Part B reads the recurve ranking scores "
        "as depressed by the conditions, where Part F records mean wind of "
        "5 km/h over shooting hours and calls them calm. Every statement "
        "stands as its author wrote it. The team and mixed-team results "
        "several parts describe are outside Part F's scope.",
    ),

    summary_heading="What the reports agree on",
    summary_lead=(
        "Thirteen archers competed, nine recurve and four compound. Nine of "
        "the thirteen entries met the world top-32 qualification standard for "
        "their category, five of the thirteen reached a round of sixteen, one "
        "reached a quarter-final and none won an individual medal. The squad "
        "won thirteen of its twenty-five matches, and twelve of those "
        "twenty-five were decided by two points or fewer."
    ),
    insights=(
        Insight(
            tone="negative",
            observation="The ranking round was the strong part of the "
                        "championship and the bracket was not.",
            evidence="Nine of thirteen entries were shot at or above the world "
                     "top-32 standard and seven improved on their one-year "
                     "average, yet six of the thirteen lost their first "
                     "match and a seventh never reached one. Mahesh qualified "
                     "17th and finished 50th; Juyel qualified 27th and "
                     "finished 56th; Mahek qualified 17th of 108 and finished "
                     "41st; Akshita qualified 23rd and finished 49th.",
            reason="Part F, sections 3, 5 and 7, from the project's extraction "
                   "of the official result sheets and brackets. B.3 and C.2 "
                   "describe the same failure to carry ranking form into the "
                   "eliminations.",
        ),
        Insight(
            tone="positive",
            observation="The squad's best result came from its weakest "
                        "qualification form, and it came from matches it was "
                        "losing.",
            evidence="Ujwal Bharat Olekar qualified 45th on 647 "
                     "&mdash; 11.6 points below his one-year average and 18.8 "
                     "below his own peak &mdash; then "
                     "won 6&ndash;5 in a shoot-off, 6&ndash;4 and 6&ndash;5 in "
                     "a second shoot-off to reach the quarter-final and finish "
                     "6th. He moved 39 places on his seeding, the largest "
                     "movement in the squad.",
            reason="Part F, sections 5 and 7. B.3 records the same thing from "
                   "the ground: &ldquo;on multiple occasions, he recovered "
                   "from difficult positions to secure victories&rdquo;.",
        ),
        Insight(
            tone="watch",
            observation="This championship was decided in single points, and "
                        "the squad broke even on them.",
            evidence="Twelve of the squad's twenty-five matches were decided "
                     "by two points or fewer and five went to a single "
                     "deciding arrow; the squad won thirteen of twenty-five "
                     "overall. Muskan lost the round of sixteen 144&ndash;145, "
                     "Mahesh lost his first match 5&ndash;6 in a shoot-off, "
                     "and Vickey missed the bracket altogether by one point "
                     "&mdash; 639 against a cut of 640.",
            reason="Part F, sections 5 and 6. The margins are the result "
                   "sheets'; the reading of them is this compilation's.",
        ),
        Insight(
            tone="watch",
            observation="One athlete's travel tolerance is recorded in four "
                        "separate reports, and it ends in the one entry that "
                        "did not reach the bracket.",
            evidence="A.3 and A.5 record separate accommodation arranged for "
                     "Vickey Ruhal on the physiotherapist's advice, and a "
                     "flight rebooked six days early after his exit. B.2 adds "
                     "a prior history of altitude-related nausea that had not "
                     "been disclosed before travel. E.1 records the medication "
                     "given. Part D notes that his accommodation reduced his "
                     "travel. Part F rates his 639 at 36.1, the squad's "
                     "lowest, 19.7 points below his one-year average.",
            reason="Four authors, independently, on the same athlete. No "
                   "causal claim is made here: Part F attributes no score to "
                   "conditions or to travel.",
        ),
        Insight(
            tone="watch",
            observation="Two VBF archers met in the bracket, so one squad "
                        "win was another squad member's exit.",
            evidence="Dnyanesh Balaji Cherale beat Amit Kumar 6&ndash;0 in the "
                     "round of thirty-two, having won his first match "
                     "7&ndash;1; Amit had won his own first match 7&ndash;1 as "
                     "well. Dnyanesh went on to lose the round of sixteen "
                     "4&ndash;6 and finished 11th, the squad's second-best "
                     "placing; Amit finished 24th.",
            reason="Part F, section 5. Part D records the 0&ndash;6 and names "
                   "the opponent; C.1 records the same match without naming "
                   "him. The squad's win rate counts this match once as a win "
                   "and once as a loss.",
        ),
        Insight(
            tone="positive",
            observation="The qualification form behind those exits is at "
                        "world standard, and two archers shot close to their "
                        "own best.",
            evidence="9 of 13 rated entries met or exceeded the world top-32 "
                     "qualification standard for their category. Muskan "
                     "Kirar's 697 was her highest score in twelve months and "
                     "placed her 9th of 108; Paras Hooda's 672 placed him 6th "
                     "of 145 and is 6 points off his two-year best; Amit "
                     "Kumar's 664 is 14.8 points above his one-year average "
                     "and 4 off his best on record.",
            reason="Part F, sections 2 and 4, from the national and "
                   "international qualification datasets and the Phase 1 world "
                   "benchmarks.",
        ),
    ),
    callout=(
        "<strong>The recommendation the reports converge on</strong> is "
        "elimination-round readiness rather than scoring volume. C.1 asks that "
        "an archer be trained &ldquo;to be strong and consistent in "
        "elimination matches&rdquo;; Part D asks for a more deliberate reset "
        "and preparation period before entering the next match for Paras, and "
        "for work on how Juyel responds after conceding early points and how "
        "effectively he resets between sets; B.5 records that &ldquo;the "
        "ability to deliver peak performances during key competitions remains "
        "an area requiring attention&rdquo;. Part F puts a number on it: "
        "thirteen matches won from twenty-five, twelve of them decided by two "
        "points or fewer. The second convergence is on one athlete: B.4 asks "
        "for a discussion with Mahesh Kumawat about competition habits, "
        "preparation standards and professional expectations, and C.3, written "
        "by a different author, independently asks that he be counselled and "
        "given a target. B.4 asks for conversations with Vishnu and Juyel on "
        "the same grounds."
    ),

    parts=(PART_A, PART_B, PART_C, PART_D, PART_E, PART_F),

    readme_heading=("NTPC Senior Nationals, Shillong 2026 - report pack "
                    "for the HPD"),
    readme_body_note=(
        "Parts A to E are reproduced unedited - set in the house style, not "
        "rewritten.\nPart F is the squad report Rita Reporter generated on 14 "
        "December 2026,\nre-printed so that it sets at the same size as the "
        "other parts, with its text\nchecked character for character against "
        "the generated original.\n\nPart F was regenerated for this pack. The "
        "result sheet prints Tamnna Deshwal\na letter short and with no "
        "registration number, so the 9 December report\nanalysed twelve of the "
        "thirteen archers who travelled and listed her as absent.\nShe was "
        "identified from the document's own team sheet, the workbooks were\n"
        "refreshed and the report rebuilt; she qualified 12th and reached the "
        "round of\nsixteen.\n\nWhere two reports give different figures - "
        "Paras's rank, four placings that sit one "
        "apart, who finished next best after Ujwal,\nand whether the "
        "conditions depressed the recurve ranking round - both stand as\n"
        "written and the disagreement is recorded on the contents page, "
        "checked against\nthe official result sheets."
    ),
    drive_folder=_FOLDER,
    drive_sources=(
        DriveSource("A", "VBF_Tour_Report_Senior_Nationals_Shillong_Nov2026_.pdf",
                    "https://drive.google.com/file/d/1J0-jsAWBdACJsye3sDVpekYfjYU6vVKo/view"),
        DriveSource("B", "2026 Junior National Archery Championships Report.docx",
                    "https://drive.google.com/file/d/14x3s3CsmV8EHyW3JxtXS6lBgqdChLGb3/view"),
        DriveSource("C", "Competition Report Senior National Archery Championship-2026.docx",
                    "https://drive.google.com/file/d/12jcVTbcSyzZ8p8hdG6kOKDY1ogXOYEfK/view"),
        DriveSource("D", "Archery Senior Nationals 2026 - Data team.pdf",
                    "https://drive.google.com/file/d/149-S_5plcKPp4midOZLeq1q1ROqyFeFH/view"),
        DriveSource("E", "Sr. National Archery Championship - Shillong Report.docx",
                    "https://drive.google.com/file/d/1EK8YoujA18TPbByipvsE4rhVNJ5L13Na/view"),
    ),
    athlete_reports_note=(
        "the individual athlete reports behind Part F.\n  Not bound into the "
        "main document, but they are the evidence for it and are\n  here if "
        "the HPD asks."
    ),

    pdf_subject=("Tour report, management and coaching reports, sport "
                 "psychology and physiotherapy reports, and squad performance "
                 "analysis, Shillong, 11-18 November 2026"),
    pdf_keywords=("VBF, archery, NTPC Senior National Archery Championships "
                  "2026, Shillong, HPD"),
)
