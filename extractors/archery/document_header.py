"""Competition metadata from the first page: name, venue and date.

These three values are read once and stamped onto every extracted row.

The date needs real parsing rather than a regex lift. Real examples::

    21st to 25th September, 2025      -> 21-09-2025
    07th to 11th April, 2025          -> 07-04-2025
    25th January to 1st February, 2026 -> 25-01-2026   (month follows the day)
    10th & 11th February, 2026        -> 10-02-2026
    1st to 7th February 2025          -> 01-02-2025    (no comma)

Only the first date is wanted, so the parser takes the first day number and
pairs it with the *next* month name - which is what makes the January/February
case come out right rather than picking up the trailing month.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from extractors.loaders.base import LoadedDocument

__all__ = ["DocumentHeader", "HeaderIssue", "parse_document_header", "parse_first_date"]

_MONTHS = {
    "JANUARY": 1, "JAN": 1, "FEBRUARY": 2, "FEB": 2, "MARCH": 3, "MAR": 3,
    "APRIL": 4, "APR": 4, "MAY": 5, "JUNE": 6, "JUN": 6, "JULY": 7, "JUL": 7,
    "AUGUST": 8, "AUG": 8, "SEPTEMBER": 9, "SEP": 9, "SEPT": 9, "OCTOBER": 10,
    "OCT": 10, "NOVEMBER": 11, "NOV": 11, "DECEMBER": 12, "DEC": 12,
}

_MONTH_ALTERNATION = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DAY = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\b", re.IGNORECASE)
_MONTH = re.compile(rf"\b({_MONTH_ALTERNATION})\b", re.IGNORECASE)
_YEAR = re.compile(r"\b(19|20)(\d{2})\b")
_VENUE = re.compile(r"^\s*venue\s*[:\-]\s*(?P<value>.+?)\s*$", re.IGNORECASE)
_ORGANISER = re.compile(r"^\s*organi[sz]ed\s*by", re.IGNORECASE)

#: A title contains a run of real words, not just numbers and punctuation.
_LOOKS_LIKE_TITLE = re.compile(r"[A-Za-z]{3,}\s+\S*[A-Za-z]{3,}")


@dataclass(frozen=True, slots=True)
class DocumentHeader:
    """Competition metadata shared by every row of a document."""

    comp_name: str
    comp_date: str
    venue: str
    date_source: str


@dataclass(frozen=True, slots=True)
class HeaderIssue:
    """A header value that could not be determined."""

    field: str
    reason: str


def unglue(text: str) -> str:
    """Insert the spaces OCR left out.

    Recognition often runs a whole header line together -
    ``19thto26thFebruary,2025`` - which defeats every word-boundary test below.
    Spaces are restored after ordinal suffixes, before month names and at
    lower-to-upper case transitions, which is enough to make such a line read
    normally. Already-spaced text is unaffected beyond harmless doubling.
    """
    spaced = re.sub(r"(?i)\b(\d{1,2})(st|nd|rd|th)", r"\1\2 ", text)
    spaced = re.sub(rf"(?i)(?<=[A-Za-z0-9])({_MONTH_ALTERNATION})", r" \1", spaced)
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", spaced)
    # Also split an acronym from the word that follows it: NTPCNational.
    spaced = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", spaced)
    return re.sub(r"\s{2,}", " ", spaced).strip()


def parse_first_date(text: str) -> str | None:
    """Return the first date in *text* as ``DD-MM-YYYY``, or ``None``.

    >>> parse_first_date("21st to 25th September, 2025")
    '21-09-2025'
    >>> parse_first_date("25th January to 1st February, 2026")
    '25-01-2026'
    >>> parse_first_date("19thto26thFebruary,2025")
    '19-02-2025'
    """
    # Only repair genuinely run-together lines. Applying this to normally
    # spaced text would also "fix" a corrupt text layer - one file's page 1
    # reads "1st to 7th FFebruary,, 2025" with doubled glyphs, and making that
    # parse would take the header from a corrupt page instead of falling
    # through to the clean one further in.
    if text.count(" ") <= 1:
        text = unglue(text)
    year_match = _YEAR.search(text)
    if not year_match:
        return None
    year = int(year_match.group(0))

    day_match = _DAY.search(text)
    if not day_match:
        return None

    # Skip a leading number that is really the year (e.g. a line starting "2025").
    while day_match and day_match.start() == year_match.start():
        day_match = _DAY.search(text, day_match.end())
    if not day_match:
        return None

    day = int(day_match.group(1))
    if not 1 <= day <= 31:
        return None

    # The month that follows this day is the one it belongs to.
    month_match = _MONTH.search(text, day_match.end())
    if not month_match:
        month_match = _MONTH.search(text)
    if not month_match:
        return None

    month = _MONTHS[month_match.group(1).upper()]
    return f"{day:02d}-{month:02d}-{year}"


#: How many leading pages to try before giving up on finding a header block.
_HEADER_SEARCH_PAGES = 6


#: An ordinal suffix stranded on its own line by superscript formatting.
_STRANDED_ORDINAL = re.compile(r"^(st|nd|rd|th)$", re.IGNORECASE)


#: A letter or digit doubled inside a word, as a corrupt text layer produces.
_DOUBLED_GLYPH = re.compile(r"(?i)([a-z0-9])\1")

#: Enough doublings in one line to call it corrupt rather than coincidental.
_MAX_DOUBLED_GLYPHS = 3


def _is_corrupt(text: str) -> bool:
    """Whether a line shows the doubled-glyph damage some pages carry.

    One file's cover page decodes as "38th NNationaal Gamees - 20225" while the
    same header is clean further into the document. Detecting the damage lets
    the scan move on to a good page instead of taking the competition name,
    venue and date from a broken one. English doubles letters often enough that
    one or two mean nothing; three or more in a single header line do not occur
    by chance.
    """
    return len(_DOUBLED_GLYPH.findall(text)) >= _MAX_DOUBLED_GLYPHS


def _looks_like_venue(text: str) -> bool:
    """Whether a line inferred as the venue plausibly names a place.

    Only applied when the venue is inferred from position rather than stated
    after a "Venue :" label. A place name here is either multi-word or carries
    a comma ("Dehradun, Uttarakhand"); a lone word such as "Schedule" is a
    section heading on a cover page, and accepting it would take the whole
    header from that page instead of the real one further in.
    """
    stripped = text.strip()
    if not any(char.isalpha() for char in stripped):
        return False
    return "," in stripped or len(stripped.split()) >= 2


def _join_title(lines: list[str]) -> str:
    """Join the title lines, repairing superscript ordinals.

    A title set as "38<sup>th</sup> National Games" extracts as two lines, the
    bare "th" first. Joining naively gives "th 38 National Games"; the suffix is
    reattached to the number it belongs to instead.
    """
    repaired: list[str] = []
    pending: str | None = None

    for line in lines:
        if _STRANDED_ORDINAL.match(line.strip()):
            pending = line.strip()
            continue
        if pending and (match := re.match(r"^(\d+)(.*)$", line.strip(), re.DOTALL)):
            line = f"{match.group(1)}{pending}{match.group(2)}"
        pending = None
        repaired.append(line)

    if pending and not repaired:
        repaired.append(pending)
    return " ".join(repaired).strip()


def parse_document_header(
    document: LoadedDocument,
) -> tuple[DocumentHeader | None, list[HeaderIssue]]:
    """Read the competition name, venue and date.

    The header block repeats at the top of every content page, but the first
    page is not always a content page - several documents open with a schedule
    or a participation summary whose first line is a bare date. So the leading
    pages are tried in order and the first clean header wins, rather than
    page 1 being trusted blindly and yielding a competition named "30-04-2025".

    **A header whose venue was guessed from the line below the date loses to a
    later page.** That guess exists for documents ordering the block title /
    date / venue, and it is the weakest evidence in this function - on the 44th
    NTPC Junior National document it read a table caption, "Entry By Number", as
    the venue, and took a title missing the "(M & W)" that every other page
    carries. The document was then read under two different competition names
    and its qualification rows could never be joined to its brackets.

    The preference is deliberately narrow. A venue that is labelled, or that sits
    on the line above the date, is trusted and the first such page still wins -
    widening it further renamed seven other competitions, which would have split
    each of them from the rows already recorded under the old name.
    """
    if not document.page_count:
        return None, [HeaderIssue("Comp_Name", "the document has no pages")]

    first_issues: list[HeaderIssue] = []
    fallback: DocumentHeader | None = None
    for page_number in range(1, min(_HEADER_SEARCH_PAGES, document.page_count) + 1):
        header, issues, venue_labelled = _parse_page_header(document, page_number)
        if header is not None:
            if venue_labelled:
                return header, []
            if fallback is None:
                fallback = header
        elif not first_issues:
            first_issues = issues

    if fallback is not None:
        return fallback, []
    return None, first_issues


def _parse_page_header(
    document: LoadedDocument, page_number: int
) -> tuple[DocumentHeader | None, list[HeaderIssue]]:
    """Attempt to read the header block from one page."""
    lines = [
        line.strip() for line in document.page(page_number).text.split("\n") if line.strip()
    ]
    if not lines:
        return None, [
            HeaderIssue("Comp_Name", f"page {page_number} has no readable text")
        ], False

    issues: list[HeaderIssue] = []

    # The date anchors the whole header block. Only about a third of these
    # documents label the venue at all; the rest simply place it on the line
    # above the date, so the date has to be found first and the block read
    # outwards from it.
    date_index, comp_date, date_source = -1, "", ""
    # The competition date sits in the header block, within the first few
    # lines. Searching further down finds schedule rows instead, which on a
    # cover page yields a "header" of schedule text rather than the real one
    # printed further into the document.
    for index, line in enumerate(lines[1:5], start=1):
        if _ORGANISER.match(line):
            continue
        if parsed := parse_first_date(line):
            date_index, comp_date, date_source = index, parsed, line
            break

    if not comp_date:
        issues.append(
            HeaderIssue(
                "Comp_Date",
                "no competition date could be read from the first few lines of page 1",
            )
        )
        return None, issues, False

    # An explicit "Venue :" label wins wherever one exists; otherwise the venue
    # is the line directly above the date.
    venue, venue_index = "", -1
    venue_labelled = False
    for index, line in enumerate(lines[:date_index]):
        if match := _VENUE.match(line):
            venue, venue_index = match.group("value").strip(), index
            venue_labelled = True
            break

    if not venue and date_index >= 2:
        venue_index = date_index - 1
        candidate = lines[venue_index]
        venue = (match.group("value").strip() if (match := _VENUE.match(candidate)) else candidate)
        if not _looks_like_venue(venue):
            venue, venue_index = "", -1

    # Some documents order the block title / date / venue rather than
    # title / venue / date, so look immediately below the date as well. Only
    # the very next line is considered: ranging further down a cover page finds
    # schedule rows, which pass for a venue and take the whole header with them.
    guessed_below_date = False
    if not venue and date_index + 1 < len(lines):
        candidate = lines[date_index + 1]
        if not _ORGANISER.match(candidate) and _looks_like_venue(candidate):
            venue, venue_index = candidate, date_index + 1
            guessed_below_date = True

    if not venue:
        issues.append(
            HeaderIssue(
                "Venue",
                "no venue could be identified: page 1 has no 'Venue :' line and no "
                f"line above the date {date_source!r}",
            )
        )

    # Everything above the venue is the title. A few documents wrap it over two
    # lines ("Selection Trial for the Asia Cup Stage 1" / "World Ranking
    # Tournament"), so the lines are joined rather than only the first taken.
    # The title is whatever precedes both the venue and the date, so that a
    # venue printed below the date cannot drag the date line into the title.
    title_end = min(venue_index, date_index) if venue_index >= 0 else date_index
    title_lines = [line for line in lines[:title_end] if not _VENUE.match(line)]
    comp_name = _join_title(title_lines) if title_lines else lines[0]
    # An OCR'd title arrives as one run-together word; restore its spaces so it
    # reads as a title both to the checks below and to whoever opens the sheet.
    if " " not in comp_name.strip():
        comp_name = unglue(comp_name)

    # A title must read like a title. On a schedule page the line above the
    # date is another date, which would otherwise become the competition name.
    if _is_corrupt(comp_name):
        return None, [
            HeaderIssue(
                "Comp_Name",
                f"the text layer on page {page_number} is damaged - the title reads "
                f"{comp_name[:60]!r} with duplicated characters",
            )
        ], False

    if len(comp_name) < 8 or not _LOOKS_LIKE_TITLE.search(comp_name):
        issues.append(
            HeaderIssue(
                "Comp_Name",
                f"the competition title read from page {page_number} is {comp_name!r}, "
                "which does not read like a competition title",
            )
        )
    elif parse_first_date(comp_name) and len(comp_name) < 30:
        issues.append(
            HeaderIssue(
                "Comp_Name",
                f"the line taken as the title on page {page_number} is {comp_name!r}, "
                "which is a date - this page is probably a schedule rather than the "
                "header block",
            )
        )

    if issues:
        return None, issues, False

    # 'Trustworthy' means the venue was labelled, or read from the line above
    # the date. Only the below-date guess is weak enough to be overridden by a
    # later page - it is the one that read 'Entry By Number' as a venue.
    return DocumentHeader(comp_name, comp_date, venue, date_source), [], not guessed_below_date
