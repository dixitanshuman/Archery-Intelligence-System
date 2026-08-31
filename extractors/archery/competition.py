"""What kind of competition a document describes.

One row per document, written to ``Results/Master_Competitions.xlsx``. It exists
so an analysis can select on the *kind* of event before it starts averaging: a
national ranking tournament, a national championship and a selection trial are
not the same test of an archer, and a rating that mixes them without saying so
is comparing performances that were never comparable.

The type is read from the competition's own title, by an ordered table of
rules. Order is the whole design: the first rule that matches wins, so the
specific forms are listed before the general ones - "**Final** NTPC National
Ranking …" is the ranking final rather than an ordinary ranking tournament, and
would be read as the latter if the general rule came first.

A series is only its own type where it is a different test of an archer. A
Khelo India national ranking tournament is not: it runs the same sixteen-archer
draw and counts towards the same standing, so it is classified ``NRT`` like any
other. The Khelo India *Games* are a separate competition and keep their own
type.

The rules are a table rather than a chain of conditions so that a competition
series this corpus has not seen yet is one line to add, and so that the reason
a document was classified the way it was is visible at a glance.

Anything unmatched is ``Other``, never a guess. That is a visible, filterable
value; a wrong type would quietly put a selection trial into a run of ranking
tournaments.
"""

from __future__ import annotations

import re
from typing import Final, Sequence

from core.models import ExtractedRecord, FieldSource, FieldValue
from extractors.archery.document_header import DocumentHeader

__all__ = [
    "COMPETITION_RECORD_TYPE",
    "COMPETITION_COLUMNS",
    "COMPETITION_TYPES",
    "EXPECTED_DRAW",
    "TYPE_OTHER",
    "classify_competition",
    "build_competition_record",
]

COMPETITION_RECORD_TYPE: Final[str] = "Competition"

TYPE_OTHER: Final[str] = "Other"

#: Title patterns and the competition type each names, most specific first.
#: Editable: a new series needs one line, above the general rule it would
#: otherwise fall into.
COMPETITION_TYPES: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (
        re.compile(r"khelo\s*india.*(youth|university|para)\s*games", re.I),
        "Khelo India Games",
    ),
    # A Khelo India *national ranking* tournament is an ordinary ranking
    # tournament - same sixteen-archer draw, same standing - so it is
    # deliberately not given a type of its own and falls through to the rules
    # below. Only the Khelo India *Games*, matched above, are a separate
    # competition.
    #
    # The two ranking finals are different events under one name, so they are
    # different types. The women's final takes sixteen archers into its
    # brackets and ranks every one of them, exactly as an ordinary ranking
    # tournament does; the open final takes eight and runs them as a selection
    # trial does. Half the draw, and a different test of an archer.
    (
        re.compile(r"\bfinal\b.*national\s*ranking.*\bwomen'?s?\b", re.I),
        "Final Women NRT",
    ),
    (re.compile(r"\bfinal\b.*national\s*ranking", re.I), "Final NRT"),
    (re.compile(r"national\s*ranking", re.I), "NRT"),
    (re.compile(r"\bnational\s*games\b", re.I), "National Games"),
    (re.compile(r"national.*championship", re.I), "National Championship"),
    (
        re.compile(r"selection\s*trials?|assessment\s*tra[iy]l", re.I),
        "Selection Trial",
    ),
    (re.compile(r"\bchampionship\b", re.I), "Championship"),
    (re.compile(r"\btournament\b", re.I), "Tournament"),
)

#: How many archers each series takes into its elimination draw. Stated by the
#: operator rather than inferred, and used only to *check* what was read: a
#: ranking tournament whose category comes back as an eight-archer draw has
#: had half its bracket missed, and that is invisible in the rows themselves.
#: A series not listed here is not checked - an absent expectation is better
#: than a wrong one.
EXPECTED_DRAW: Final[dict[str, int]] = {
    "NRT": 16,
    "Final Women NRT": 16,
    "Final NRT": 8,
    "Selection Trial": 8,
}

COMPETITION_COLUMNS: Final[tuple[str, ...]] = (
    "Comp_Name",
    "Comp_Date",
    "Venue",
    "Comp Type",
    "Events",
    "Event Levels",
    "Event Distances",
    "Categories",
    "Qualification Rows",
    "Elimination Matches",
    "Draw Sizes",
    "Draw Check",
    "Bracket Pages",
    "Pages",
)


def classify_competition(name: str) -> str:
    """The kind of competition *name* describes.

    >>> classify_competition("4th NTPC National Ranking Archery Tournament")
    'NRT'
    >>> classify_competition("FINAL NTPC NATIONAL RANKING ARCHERY TOURNAMENT")
    'Final NRT'
    >>> classify_competition("Final NTPC Khelo India National Ranking for Women")
    'Final Women NRT'
    >>> classify_competition("1st NTPC Khelo India National Ranking for Women")
    'NRT'
    >>> classify_competition("44th NTPC Junior National Archery Championship")
    'National Championship'
    >>> classify_competition("Selection Trial for the World Cup Stage - 4")
    'Selection Trial'
    >>> classify_competition("A gathering of archers")
    'Other'
    """
    title = " ".join(str(name or "").split())
    for pattern, kind in COMPETITION_TYPES:
        if pattern.search(title):
            return kind
    return TYPE_OTHER


def _draw_check(kind: str, draw_sizes: Sequence[int]) -> str:
    """Whether the draws read match the size this series is known to run.

    A ranking tournament takes sixteen archers into its brackets; a category
    that comes back as an eight-archer draw has had half of its bracket
    missed, and nothing in the rows themselves would say so. Reported, never
    acted on - a genuine smaller draw (a category with too few entrants) is
    perfectly possible and is for a person to judge.
    """
    expected = EXPECTED_DRAW.get(kind)
    if expected is None:
        return ""
    if not draw_sizes:
        return "no draw size could be read"
    unexpected = sorted({size for size in draw_sizes if size != expected})
    if not unexpected:
        return "as expected"
    return f"expected {expected}, read {', '.join(str(s) for s in unexpected)}"


def _distinct(values: Sequence[str]) -> str:
    """The distinct values, in a stable order, as one cell."""
    seen: dict[str, None] = {}
    for value in values:
        text = str(value or "").strip()
        if text:
            seen.setdefault(text, None)
    return ", ".join(sorted(seen))


def build_competition_record(
    header: DocumentHeader,
    *,
    qualification: Sequence[ExtractedRecord] = (),
    eliminations: Sequence[ExtractedRecord] = (),
    draw_sizes: Sequence[int] = (),
    bracket_pages: int = 0,
    page_count: int = 0,
    index: int = 0,
) -> ExtractedRecord:
    """Summarise one document as a single competition row.

    Everything here is counted from what was actually extracted rather than
    declared, so the row doubles as a receipt: a competition showing twelve
    categories and no elimination matches is a document whose brackets were not
    read, and that is visible without opening anything else.
    """
    categories = {
        (
            str(record.value("Event Name") or ""),
            str(record.value("Gender") or ""),
            str(record.value("Event Level") or ""),
        )
        for record in qualification
    } | {
        (
            str(record.value("Event Name") or ""),
            str(record.value("Gender") or ""),
            str(record.value("Event Level") or ""),
        )
        for record in eliminations
    }
    categories.discard(("", "", ""))

    kind = classify_competition(header.comp_name)
    values: dict[str, object] = {
        "Comp_Name": header.comp_name,
        "Comp_Date": header.comp_date,
        "Venue": header.venue,
        "Comp Type": kind,
        "Events": _distinct([name for name, _, _ in categories]),
        "Event Levels": _distinct([level for _, _, level in categories]),
        "Event Distances": _distinct(
            [str(r.value("Event Distance") or "") for r in (*qualification, *eliminations)]
        ),
        "Categories": len(categories),
        "Qualification Rows": len(qualification),
        "Elimination Matches": len(eliminations),
        "Draw Sizes": ", ".join(str(size) for size in sorted(set(draw_sizes))),
        "Draw Check": _draw_check(kind, draw_sizes),
        "Bracket Pages": bracket_pages,
        "Pages": page_count,
    }

    record = ExtractedRecord(record_type=COMPETITION_RECORD_TYPE, index=index)
    for column in COMPETITION_COLUMNS:
        record.set(
            column,
            FieldValue(
                value=values[column],
                confidence=1.0,
                reasoning="summarised from what was extracted from this document",
                source=FieldSource(strategy="competition-summary"),
            ),
        )
    return record
