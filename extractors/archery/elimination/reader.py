"""Walking a document for its brackets.

Page numbers are never assumed. A page belongs to the elimination section when
its own content says so - it carries a line naming bracket rounds and enough
archer rows underneath to pair - which is what lets one reader handle documents
whose brackets start on page 3, page 29 or page 68.

Two rules hold the categories together.

**A bracket runs across pages.** A 64-archer draw is printed over two or three
sheets, and only the first names the category. A page that names no category
therefore continues the previous one, exactly as the qualification extractor
carries an event heading across pages.

**The same match is often printed twice.** Each sheet reprints the column that
fed it, so the quarter-final appears both at the right-hand edge of the
1/8 sheet and at the left-hand edge of the semi-final sheet. Matches are
de-duplicated on the two archers and the round, so the count is the number of
matches shot rather than the number of times they were drawn.

Out-of-scope categories - Indian Round, team and mixed team - are counted and
named, never silently dropped. They are excluded for the same reason the
qualification extractor excludes them: the rating model is defined for Recurve
and Compound individual events.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Final, Iterable, Sequence

from config import ExtractionConfig
from extractors.archery.elimination.bracket import Match, Placing, read_section
from extractors.archery.elimination.columns import find_sections
from extractors.archery.elimination.rank_list import find_rank_list_header, read_rank_list
from extractors.archery.elimination.tokens import MAX_SET_POINTS
from extractors.archery.headings import (
    COMPOUND,
    RECURVE,
    SUB_JUNIOR,
    EventHeading,
    HeadingIssue,
    SkippedSection,
    age_from_text,
    has_explicit_age,
    is_bare_event,
    with_event,
    looks_like_heading,
    parse_heading,
    with_level,
)
from extractors.archery.layout import Line, group_lines
from extractors.loaders.base import LoadedDocument
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "CategoryBracket",
    "EliminationData",
    "PageProblem",
    "read_eliminations",
    "MIN_ENTRIES_PER_PAGE",
]

#: A bracket sheet always draws at least one complete match plus the archers it
#: fed from, so a "bracket" with fewer entries than this is a schedule line or a
#: medal table that happens to name a round.
MIN_ENTRIES_PER_PAGE: int = 4

#: What must be left of a name after a unit is split off its end. Below
#: this the match was a coincidence rather than a run-together unit.
_MIN_NAME_AFTER_UNIT: int = 4


@dataclass(frozen=True, slots=True)
class PageProblem:
    """Something on one page that could not be read with confidence."""

    page: int
    category: str
    detail: str

    def describe(self) -> str:
        where = f"page {self.page}"
        if self.category:
            where += f", {self.category}"
        return f"{where}: {self.detail}"


@dataclass(slots=True)
class CategoryBracket:
    """Every match and final placing read for one event category."""

    label: str
    heading: EventHeading
    matches: list[Match] = field(default_factory=list)
    placings: list[Placing] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)
    duplicates: int = 0

    def add_match(self, match: Match, seen: set[tuple[str, str, str]]) -> None:
        key = match.key()
        if key in seen:
            self.duplicates += 1
            return
        seen.add(key)
        self.matches.append(match)


@dataclass(slots=True)
class EliminationData:
    """The elimination section of one competition document."""

    categories: dict[str, CategoryBracket] = field(default_factory=dict)
    #: Category headings that were recognised but are out of scope.
    skipped: dict[str, str] = field(default_factory=dict)
    problems: list[PageProblem] = field(default_factory=list)
    pages_read: list[int] = field(default_factory=list)
    #: Headings that could not be interpreted at all, keyed by page.
    unreadable_headings: list[tuple[int, str]] = field(default_factory=list)
    #: Pages whose inherited bow style was overruled by their own scores.
    corrected_headings: list[tuple[int, str]] = field(default_factory=list)

    @property
    def matches(self) -> list[Match]:
        return [m for bracket in self.categories.values() for m in bracket.matches]

    @property
    def placings(self) -> list[Placing]:
        return [p for bracket in self.categories.values() for p in bracket.placings]

    @property
    def has_data(self) -> bool:
        return bool(self.matches or self.placings)

    @property
    def duplicate_count(self) -> int:
        return sum(bracket.duplicates for bracket in self.categories.values())


def read_eliminations(
    document: LoadedDocument, config: ExtractionConfig | None = None
) -> EliminationData:
    """Read every bracket in *document*."""
    data = EliminationData()
    document_age = age_from_text(document.display_name)
    current: EventHeading | None = None
    seen_by_category: dict[str, set[tuple[str, str, str]]] = {}
    # The printed final ranking of each category, from its own rank-list pages.
    rank_lists: dict[str, list[Placing]] = {}

    for page in document.iter_pages():
        words = document.words(page.number)
        if not words:
            # Without word geometry the columns cannot be separated, and a
            # text-only reading of a bracket interleaves them into nonsense.
            continue

        lines = group_lines(words)
        sections = find_sections(page.number, lines)
        if not sections:
            _read_rank_list_page(data, page.number, lines, document_age, rank_lists)
            continue

        for section in sections:
            heading, note = _heading_for(
                _heading_candidates(lines, section), document_age, current
            )
            if note is not None:
                data.unreadable_headings.append((page.number, note))
            if isinstance(heading, SkippedSection):
                data.skipped.setdefault(heading.raw, heading.reason)
                current = None
                continue
            if heading is None:
                continue
            inherited = heading is current
            current = heading

            read = read_section(section)
            if read.entry_count < MIN_ENTRIES_PER_PAGE:
                continue

            if inherited:
                # What the page says about itself first, then what its scores
                # show. The shorthand settles gender too, which no score can.
                heading, changed = _shorthand_heading(section, heading)
                if not changed:
                    heading, changed = _bow_from_scores(heading, read, page.number)
                if changed:
                    data.corrected_headings.append(
                        (page.number, f"page {page.number}: {changed}")
                        if not changed.startswith("page")
                        else (page.number, changed)
                    )
                    # The correction is what this page actually is, so it is
                    # what the *next* page inherits if that one names nothing
                    # either. Sundernagar prints "CADET CG" on one sheet and
                    # carries the draw onto the next without repeating it: left
                    # uncorrected here, that next sheet reaches back past the
                    # marker to a recurve heading several pages earlier, and
                    # files a compound bracket's matches under it.
                    current = heading

            label = category_label(heading)
            bracket = data.categories.setdefault(
                label, CategoryBracket(label=label, heading=heading)
            )
            seen = seen_by_category.setdefault(label, set())

            if page.number not in bracket.pages:
                bracket.pages.append(page.number)
            if page.number not in data.pages_read:
                data.pages_read.append(page.number)

            for match in read.matches:
                bracket.add_match(match, seen)
            _merge_placings(bracket, read.placings)

            for detail in read.problems:
                data.problems.append(PageProblem(page.number, label, detail))

    for label, printed in rank_lists.items():
        _apply_rank_list(data.categories[label], printed)

    units = _units_seen(data)
    for bracket in data.categories.values():
        bracket.matches.sort(key=lambda m: (m.round.order, m.marker.number if m.marker else 0))
        bracket.placings.sort(key=lambda p: p.position)
        _separate_units(bracket, units)
        _spread_seeds(bracket)

    logger.info(
        "Eliminations: %d page(s), %d category/categories, %d match(es), %d placing(s), "
        "%d duplicate(s) suppressed, %d unresolved page(s)",
        len(data.pages_read),
        len(data.categories),
        len(data.matches),
        len(data.placings),
        data.duplicate_count,
        len(data.problems),
        extra={"event": "elimination.read"},
    )
    return data


#: The bow style and gender written as two letters inside a bracket, which one
#: document uses instead of heading its pages: ``CADET CB`` is Cadet Compound
#: Boys, ``CADET RG`` Cadet Recurve Girls. It says more than the scores can -
#: they show the bow style but nothing about who shot it - so where the page
#: prints one it settles the category outright.
_SHORTHAND: Final[re.Pattern[str]] = re.compile(
    r"\b(?P<age>CADET|SUB\s*JUNIOR|JUNIOR|SENIOR)\s+(?P<bow>[CR])(?P<gender>[BG])\b",
    re.IGNORECASE,
)

_SHORTHAND_AGE: Final[dict[str, str]] = {"CADET": SUB_JUNIOR}


def _shorthand_heading(section, heading: EventHeading) -> tuple[EventHeading, str]:
    """The category a page writes in shorthand inside its own bracket.

    Returns the heading unchanged when the page prints none. The bow style,
    gender and age come from the shorthand; the distance is then recomputed
    from them. The shorthand never states a distance, but it does not need to -
    the distance follows from the bow style and the age, and keeping the
    inherited one is how a cadet compound draw ended up at a recurve distance.
    """
    for line in section.lines:
        found = _SHORTHAND.search(line.text)
        if not found:
            continue
        bow = COMPOUND if found.group("bow").upper() == "C" else RECURVE
        gender = "Male" if found.group("gender").upper() == "B" else "Female"
        age = _SHORTHAND_AGE.get(
            found.group("age").upper().replace(" ", ""),
            age_from_text(f" {found.group('age')} ") or heading.event_level,
        )
        corrected = with_event(
            heading, event_name=bow, gender=gender, event_level=age
        )
        if corrected == heading:
            return heading, ""
        return corrected, (
            f"the page prints {found.group(0)!r} inside its bracket, so it has been "
            f"read as {bow} {gender} {age} rather than the "
            f"{heading.event_name} {heading.gender} {heading.event_level} it inherited"
        )
    return heading, ""


#: The share of a page's scores that must agree before they overrule the
#: heading it inherited. A recurve bracket scores in single digits and a
#: compound one in three, so a genuine disagreement is lopsided, not marginal.
_SCORE_MAJORITY: float = 0.9

#: A page needs this many scores before they are evidence of anything.
_MIN_SCORES_TO_JUDGE: int = 6


def _bow_from_scores(
    heading: EventHeading, read, page: int
) -> tuple[EventHeading, str]:
    """Correct an inherited bow style that this page's own scores contradict.

    A page that prints no category takes the previous page's, which is right
    for a bracket continued across sheets and wrong for a new event. The
    Sundernagar document ends with four Cadet compound draws that head none of
    their pages, so they inherit a recurve heading and their ordinary totals of
    133 to 149 become impossible set points.

    The scores settle it, because nothing else separates the two disciplines so
    cleanly: recurve is scored in set points, a single digit and seven at most,
    compound out of 150. Only an inherited heading is overruled - one the page
    printed itself is what the organisers wrote and is left alone.
    """
    values = [
        entry.score.value
        for match in read.matches
        for entry in (match.a, match.b)
        if entry.score is not None and entry.score.value is not None
    ]
    if len(values) < _MIN_SCORES_TO_JUDGE:
        return heading, ""

    cumulative = sum(1 for value in values if value > MAX_SET_POINTS)
    if cumulative >= len(values) * _SCORE_MAJORITY:
        inferred = COMPOUND
    elif len(values) - cumulative >= len(values) * _SCORE_MAJORITY:
        inferred = RECURVE
    else:
        return heading, ""

    if inferred == heading.event_name:
        return heading, ""
    # with_event, not replace: the distance follows from the bow style, so
    # correcting one without the other leaves a compound bracket at 70m.
    corrected = with_event(heading, event_name=inferred)
    return corrected, (
        f"page {page} names no category, so it inherited {heading.event_name}; "
        f"{cumulative} of {len(values)} scores on it are cumulative totals, so it "
        f"has been read as {inferred}"
    )


def _units_seen(data: EliminationData) -> set[str]:
    """Every state or unit this document printed in its own column.

    Learned from the document rather than listed in the code, so a new unit -
    a services team, a board, a state that changes its name - needs no change
    here.
    """
    return {
        entry.unit.casefold()
        for match in data.matches
        for entry in (match.a, match.b)
        if entry.unit
    }


def _separate_units(bracket: CategoryBracket, units: set[str]) -> None:
    """Split a unit off a name that was printed hard against it.

    Some rows render the name and the unit with no gap between them, so they
    arrive as one string - ``Vaidehi Hirachandra Jadhav Maharashtra``. Left
    alone the unit becomes part of the name, and the name then matches no entry
    in the qualification list, so the archer gets no AAI id and their matches
    cannot be joined to their scores.
    """
    for match in bracket.matches:
        for entry in (match.a, match.b):
            if not entry.name:
                continue
            lowered = entry.name.casefold()
            for unit in units:
                # With a space, and without: the text layer renders these both
                # ways - "Punanda Sharma Manipur" and
                # "TADIBOINA BHUVANA RAJESWARIAndhra Pradesh" - and the second
                # leaves a name that matches no archer anywhere.
                if not lowered.endswith(unit):
                    continue
                head = entry.name[: -len(unit)].strip()
                if len(head) < _MIN_NAME_AFTER_UNIT:
                    continue
                entry.unit = entry.unit or entry.name[-len(unit) :]
                entry.name = head
                break


def _spread_seeds(bracket: CategoryBracket) -> None:
    """Give every appearance of an archer the seed their first round stated.

    Only the opening column of a bracket prints the seeding; later columns put
    the target number in the same position instead. An archer's seed is a
    property of the draw rather than of the round, so it is read once from the
    earliest round that states it and carried forward - which is what makes
    "beat a higher seed" answerable for a semi-final as well as a first round.

    Two rules keep this from inventing a seeding rather than spreading one.

    **A seed the page printed is never overwritten.** Two archers of the same
    name appear in one draw - the 41st Sub-Junior Championship has two Khushi
    Kumaris, seeded 12th and 45th - and giving the second the first one's seed
    would destroy the only thing that tells them apart.

    **The unit is part of the key where the page prints one.** For the same
    reason: it is what makes the Uttar Pradesh Khushi Kumari a different archer
    from the SPSB one, and their seeds are not interchangeable.
    """
    if not bracket.matches:
        return

    def key(entry) -> tuple[str, str]:
        return entry.name.casefold(), entry.unit.casefold()

    seeds: dict[tuple[str, str], int] = {}
    by_name: dict[str, set[int]] = {}
    for match in bracket.matches:  # already ordered earliest round first
        for entry in (match.a, match.b):
            if entry.seed is not None:
                seeds.setdefault(key(entry), entry.seed)
                by_name.setdefault(entry.name.casefold(), set()).add(entry.seed)

    for match in bracket.matches:
        for entry in (match.a, match.b):
            if entry.seed is not None:
                continue
            known = seeds.get(key(entry))
            if known is None:
                # No unit printed on this appearance. The name alone will do,
                # but only while it names one archer: where two share it, the
                # appearance keeps no seed rather than a coin-flip.
                candidates = by_name.get(entry.name.casefold(), set())
                known = next(iter(candidates)) if len(candidates) == 1 else None
            if known is not None:
                entry.seed = known


def category_label(heading: EventHeading) -> str:
    """The name a bracket is filed under: ``Recurve Men Senior``."""
    gender = "Men" if heading.gender.casefold().startswith("m") else "Women"
    return f"{heading.event_name} {gender} {heading.event_level}"


def _read_rank_list_page(
    data: EliminationData,
    page: int,
    lines: Sequence[Line],
    document_age: str | None,
    rank_lists: dict[str, list[Placing]],
) -> None:
    """Collect a printed final ranking, if this page is one.

    See :mod:`.rank_list`. The category is read from the lines above the
    header the same way a bracket's is, but never inherited: a ranking that
    names no event is reported and left out rather than filed under whichever
    bracket came before it.
    """
    header = find_rank_list_header(lines)
    if header is None:
        return
    placings = read_rank_list(lines, header)
    if not placings:
        return
    above = list(lines[: header.index])
    joined = [_joined_line(above[i], above[i + 1]) for i in range(len(above) - 1)]
    heading, note = _heading_for(_interleave(above, joined), document_age, None)
    if note is not None:
        data.unreadable_headings.append((page, note))
    if isinstance(heading, SkippedSection):
        data.skipped.setdefault(heading.raw, heading.reason)
        return
    if heading is None:
        data.problems.append(
            PageProblem(page, "", f"final ranking of {len(placings)} archer(s) names no event")
        )
        return
    label = category_label(heading)
    bracket = data.categories.setdefault(label, CategoryBracket(label=label, heading=heading))
    if page not in bracket.pages:
        bracket.pages.append(page)
    if page not in data.pages_read:
        data.pages_read.append(page)
    printed = rank_lists.setdefault(label, [])
    known = {(p.position, p.name.casefold()) for p in printed}
    printed.extend(p for p in placings if (p.position, p.name.casefold()) not in known)
    logger.info(
        "%s page %d: %d place(s) read from the printed final ranking",
        label, page, len(placings), extra={"event": "elimination.rank_list"},
    )


def _apply_rank_list(bracket: CategoryBracket, printed: Sequence[Placing]) -> None:
    """Make the printed final ranking the category's placings.

    The rank list is the document's own statement of every place, so it wins
    over the ranking column read beside the bracket. A place it does not cover
    keeps what the bracket gave. An AAI id the bracket printed for an archer is
    carried onto the same archer's rank-list row, which prints none.
    """
    ids = {p.name.casefold(): p.aai_id for p in bracket.placings if p.aai_id}
    covered = {p.position for p in printed}
    names = {p.name.casefold() for p in printed}
    kept = [
        p for p in bracket.placings
        if p.position not in covered and p.name.casefold() not in names
    ]
    bracket.placings = kept + [
        p if p.aai_id else replace(p, aai_id=ids.get(p.name.casefold(), ""))
        for p in printed
    ]


def _merge_placings(bracket: CategoryBracket, placings: Iterable[Placing]) -> None:
    """Add placings not already recorded for this category."""
    known = {(p.position, p.name.casefold()) for p in bracket.placings}
    for placing in placings:
        key = (placing.position, placing.name.casefold())
        if key not in known:
            known.add(key)
            bracket.placings.append(placing)


#: How far past the bracket header to look for a category that is printed
#: below it rather than above. Where a document does that, the category sits
#: within the first few rows of the bracket, at the far right of the page.
_HEADING_LOOKAHEAD: int = 6


def _joined_line(first, second):
    """The two lines as one, for a category set over two rows.

    Given the top of the upper line, so that a caller ordering candidates by
    position treats the pair as sitting where the category starts.
    """
    return Line(page=first.page, top=first.top, words=first.words + second.words)


def _interleave(single: Sequence, pairs: Sequence) -> list:
    """Each line followed by the pair it begins, nearest the bracket last.

    The caller reads this backwards, so a line and its joined form are tried
    together rather than every single line before any pair - a category that
    wrapped should be recognised where it is printed, not lose to a stray line
    further up the page.
    """
    out: list = []
    for position, line in enumerate(single):
        out.append(line)
        if position < len(pairs):
            out.append(pairs[position])
    return out


def _heading_candidates(lines: Sequence, section: PageSection) -> list:
    """Lines that could carry this bracket's category.

    Most documents print the category above the bracket header. Some print it
    to the right of the first match instead, *below* the header - the Jagatpura
    tournament labels twelve brackets that way - so both are searched.

    The list is ordered for a caller that reads it backwards: the lines above
    come out nearest-first, and only then the lines below. Above wins because
    that is where a category belongs; below is the fallback.

    Each neighbouring pair above is offered joined as well as apart, because a
    category too wide for its box is set over two lines and neither half names
    an event on its own: one sheet reads ``SUB JUNIOR COMPOUND`` / ``GIRLS
    ELIMINATION CHART``, where the first line has no gender and the second no
    bow style. Unjoined, that page names nothing, inherits the category above
    it, and files a whole sub-junior draw under the juniors - which shows up as
    a bracket with twice as many matches as its round can hold.
    """
    above = list(lines[: section.header_index])
    below = list(section.lines[:_HEADING_LOOKAHEAD])
    joined = [
        _joined_line(above[position], above[position + 1])
        for position in range(len(above) - 1)
    ]
    return list(reversed(below)) + _interleave(above, joined)


def _heading_for(
    lines: Sequence,
    document_age: str | None,
    current: EventHeading | None,
) -> tuple[EventHeading | SkippedSection | None, str | None]:
    """The category this bracket belongs to.

    Searched from the bracket header outwards, because that is where the
    category is printed. A section that names none continues the previous one.
    """
    for line in reversed(lines):
        # The category is read from its own cell, not from the whole line. Where
        # a document prints it inside the bracket it shares a line with a match
        # number, and "M# 1 COMPOUND WOMEN" is not a bare bow-and-gender heading
        # while "COMPOUND WOMEN" is - which is the difference between the rule
        # that makes it a Senior event and a fall back to the previous category.
        text = next(
            (cell.text for cell in line.cells() if looks_like_heading(cell.text)),
            line.text,
        )
        if not looks_like_heading(text):
            continue
        parsed = parse_heading(text)
        if isinstance(parsed, SkippedSection):
            return parsed, None
        if isinstance(parsed, HeadingIssue):
            return current, f"{parsed.raw!r} - {parsed.reason}"
        # A heading that does not state an age category takes it from the
        # competition title, which is where these documents put it. Only when
        # the title names no single category does the rule in parse_heading -
        # a bare bow-and-gender heading is a Senior event - stand.
        if not has_explicit_age(text) and document_age:
            parsed = with_level(parsed, document_age)
        elif not has_explicit_age(text) and not is_bare_event(text) and current:
            return current, None
        return parsed, None

    return current, None
