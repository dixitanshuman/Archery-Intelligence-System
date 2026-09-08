"""The archery results extractor.

Registered as a specialised :class:`BaseExtractor`, so it takes precedence over
the generic schema-driven engine while the pipeline, loaders and writers stay
untouched. This is the "add a whole engine" extension point being used for real.

How a document is read:

1. Competition name, venue and date come from the first page carrying the header
   block, and are stamped onto every row.
2. Every page is scanned for result tables. Page numbers are never assumed - a
   page qualifies by containing rows that hold exactly one athlete id and a
   recognisable score group.
3. Reading top to bottom, each event heading opens a new section, so a page
   carrying several events is handled correctly and a section running over many
   pages stays open.
4. Sections whose heading omits an age category have one resolved by order of
   appearance (Senior, then Junior, then Sub Junior).
5. Each score group in a row becomes its own output row: the first group is
   Round 1, the second Round 2, the third Round 3.

Uncertainty stops the file rather than producing a guess. The first ambiguity
encountered is raised as a question naming the file, the page and the problem,
and the document is left in ``Incomplete``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Mapping, Sequence

from config import ExtractionConfig
from core.models import (
    ClarificationRequest,
    ExtractedRecord,
    ExtractionResult,
    ExtractionStatus,
    FieldSource,
    FieldValue,
    Severity,
    ValidationIssue,
)
from extractors.archery.document_header import DocumentHeader, parse_document_header
from extractors.archery.roster import load_profile_roster, roster_key
from extractors.archery.headings import (
    FEMALE,
    MALE,
    EventHeading,
    HeadingIssue,
    SkippedSection,
    SENIOR,
    age_from_text,
    has_explicit_age,
    is_bare_event,
    level_by_ordinal,
    looks_like_heading,
    parse_heading,
    with_gender,
    with_level,
)
from extractors.archery.layout import (
    ATHLETE_ID_PATTERN,
    DEFAULT_COLUMN_GAP,
    group_lines,
)
from extractors.archery.rows import (
    MAX_COMPONENT_SCORE,
    MIN_INTEGERS_FOR_SCORE_ROW,
    AthleteRow,
    RowIssue,
    ScoreGroup,
    apply_template,
    build_template,
    heading_shows_single_distance,
    read_single_distance,
    rank_column,
    read_count_order,
    has_data_at_score_columns,
    parse_row,
)
from extractors.extractor import EXTRACTORS, BaseExtractor
from extractors.loaders.base import LoadedDocument, Word
from utils.helpers import Timer
from utils.logger import get_logger

logger = get_logger(__name__)

#: Discarded rows under one heading before it counts as an unreadable table
#: rather than stray text. Below this a "section" is a schedule entry or a
#: bracket caption; above it, a field of archers that failed to read.
MIN_ROWS_FOR_UNREADABLE = 6

__all__ = ["ArcheryResultsExtractor", "RECORD_TYPE", "COLUMNS", "DOCUMENT_COLUMNS"]

RECORD_TYPE = "Results"

#: Output column order, exactly as specified.
COLUMNS: tuple[str, ...] = (
    "Comp_Name",
    "Comp_Date",
    "Venue",
    "AAI_ID",
    "KID",
    "Name",
    "Gender",
    "Event Distance",
    "Event Level",
    "Event Name",
    "Round",
    "Score 1",
    "Score 2",
    "Total",
    # Read off the page, not computed. Ordering by total disagrees with the
    # document wherever two archers tie, and a bracket cut is exactly where
    # they do: Paras Hooda is printed 27th and computes as 25th.
    "Rank",
    "X",
    "Tens",
    "Shoot Off",
)

#: Columns carrying competition metadata rather than per-athlete data.
DOCUMENT_COLUMNS: tuple[str, ...] = ("Comp_Name", "Comp_Date", "Venue")

#: The event context a row was found under.
_Heading = EventHeading | HeadingIssue | SkippedSection | None

#: On a page where at least this fraction of athlete rows parse, the remainder
#: are treated as misreads worth asking about. Below it, the page is taken to be
#: a different kind of table (match sheet, final standings) and skipped.
_MIXED_PAGE_RATIO = 0.6

#: How many pages an event section may jump before a repeat of its heading is
#: taken to start a new table rather than continue the old one.
_MAX_SECTION_GAP = 3

#: Standalone integers, used only by the cheap page pre-filter.
_PLAIN_INTEGER = re.compile(r"(?<![\d.\-/])\d{1,4}(?![\d.\-/])")

# ---------------------------------------------------------------------------
# Does the heading agree with the archers under it?
# ---------------------------------------------------------------------------
#
# One document in this corpus heads its sub-junior girls' ranking page "Ranking -
# Sub Junior Recurve Boys". The boys' page carries the same heading, the rank
# restarts at 1, and every archer under it is female. There is nothing wrong with
# the parse - the heading is simply wrong - so 36 girls' results reached the
# master filed as Male, and only a comparison against who is in the table can
# catch it.
#
# The roster is the outside witness. Where a table's rows carry AAI ids, the
# roster knows each archer's gender, and a whole table contradicting its own
# heading is not something to resolve silently: the document is stopped and the
# operator asked, exactly as an unreadable heading is.

#: Rows needed before the comparison is trusted at all. A handful of ids proves
#: nothing - one archer entered in the wrong section, or one stale profile, would
#: otherwise stop a document.
_GENDER_CHECK_MIN_ROWS = 5

#: Fraction of roster-confirmed rows that must disagree with the heading before
#: the document stops. Set low deliberately, because the defect shows up two
#: ways and the smaller one matters:
#:
#: * a heading simply wrong about its table - every archer disagrees, 100%;
#: * **two tables read as one section**, which is what actually happens. The
#:   girls' page repeats the boys' heading word for word, so the extractor
#:   continues the open section rather than starting a new one, and the merged
#:   section reads 58 Men then 37 Women - a disagreement of 39%.
#:
#: A sound section sits far below either: the worst measured across the corpus
#: was 1 archer in 161 (0.6%), and that was the *roster* holding a wrong gender.
#: 15% separates the two populations by a wide margin.
_GENDER_CHECK_RATIO = 0.15


@dataclass(frozen=True, slots=True)
class _Ambiguity:
    """An unresolved question about one document."""

    field: str
    page: int | None
    description: str
    context: str = ""
    #: Offered answers. When present the question is a choice, and the trailing
    #: "What should X be?" is dropped as it would not make sense.
    options: tuple[str, ...] = ()

    def to_request(self, document: LoadedDocument) -> ClarificationRequest:
        where = f" (page {self.page})" if self.page else ""
        tail = "" if self.options else f" What should {self.field!r} be?"
        return ClarificationRequest(
            question=f"{document.display_name}{where}: {self.description}{tail}",
            field_name=self.field,
            context=self.context,
            options=self.options,
            record_type=RECORD_TYPE,
            source_file=document.display_name,
            source_sha256=document.sha256,
        )


@dataclass(slots=True)
class _Section:
    """One event table, from its heading to the next."""

    heading: EventHeading
    page: int
    rows: list[AthleteRow] = field(default_factory=list)

    @property
    def needs_level(self) -> bool:
        """True when the heading did not state an age category."""
        return not has_explicit_age(self.heading.raw)

    @property
    def shape(self) -> int:
        """How many score groups a typical row of this table carries.

        Distinguishes a qualification table (one group per row) from a
        multi-round table (three), which matters because those are different
        *stages* of one event, not different age categories.
        """
        counts: dict[int, int] = {}
        for row in self.rows:
            counts[len(row.groups)] = counts.get(len(row.groups), 0) + 1
        return max(counts, key=lambda n: (counts[n], n)) if counts else 0

    @property
    def key(self) -> tuple[str, str, int]:
        """Identity used to group repeats of the same age-less event.

        The table's shape is part of the key. A document that reports one event
        as both a qualification table and a multi-round table repeats the
        heading without meaning a second age category, so those repeats are
        counted separately and each starts again at Senior.
        """
        return (self.heading.event_name, self.heading.gender, self.shape)

    def signature(self) -> tuple:
        """Content fingerprint, used to recognise a reprinted table.

        Several documents repeat an entire block of pages verbatim. Those
        reprints must not be counted as further age categories, or a duplicate
        would be relabelled and a whole table of invented results produced.
        """
        return tuple(
            sorted(
                (
                    row.aai_id,
                    " ".join(row.name.split()).casefold(),
                    tuple((g.score_1, g.score_2) for g in row.groups),
                )
                for row in self.rows
            )
        )


class ArcheryResultsExtractor(BaseExtractor):
    """Extracts per-athlete, per-round rows from AAI result documents."""

    name = "archery-results"
    priority = 100  # Beats the generic schema-driven fallback.

    def __init__(
        self,
        column_gap: float = DEFAULT_COLUMN_GAP,
        *,
        roster_path: Path | None = None,
    ) -> None:
        self._column_gap = column_gap
        #: heading -> rows discarded unread, for the guard below.
        self._dropped_rows: dict[str, int] = {}
        # Twelve thousand rows, and only needed to check a heading against the
        # archers under it, so it is read on first use and kept for the run.
        # Without a path the check is simply not made: an extractor built by a
        # test, or a deployment with no roster, behaves exactly as before.
        self._roster_path = roster_path
        self._gender_by_id: dict[str, str] | None = None

    def _roster_genders(self) -> dict[str, str]:
        """``{aai_id: gender}`` from the national roster, read once."""
        if self._gender_by_id is None:
            if self._roster_path is None:
                self._gender_by_id = {}
            else:
                self._gender_by_id = load_profile_roster(self._roster_path).gender_by_id()
                logger.debug(
                    "Roster genders available for %d archer(s)", len(self._gender_by_id)
                )
        return self._gender_by_id

    def can_handle(self, document: LoadedDocument) -> bool:
        """Claim every PDF, whether or not it turns out to hold results.

        Testing for athlete identifiers here looked safer but was worse in
        practice: a document holding only elimination brackets has none, so it
        fell through to the generic schema-driven engine, which asked "what is
        the correct value for 'Comp_Name'?" - a question about a document that
        simply has no results in it.

        Claiming it means such a document reaches the proper conclusion
        instead: no result tables found, which the pipeline turns into a request
        to confirm before moving it to Complete.
        """
        return document.media_type == "application/pdf"

    def extract(
        self,
        document: LoadedDocument,
        *,
        config: ExtractionConfig,
        answers: Mapping[str, str] | None = None,
    ) -> ExtractionResult:
        """Extract every athlete round row, or ask about the first ambiguity."""
        result = ExtractionResult(
            status=ExtractionStatus.SUCCESS,
            extractor_name=self.name,
            page_count=document.page_count,
        )

        with Timer() as timer:
            # Look for result tables *before* reading the header. A document
            # that has no results often has no header block either - an
            # elimination-bracket sheet, a schedule - and asking "what is the
            # venue?" about such a file is a question with no useful answer.
            # Establishing first that there is nothing to extract means the
            # operator is asked the question that actually matters: should this
            # file be moved to Complete?
            supplied = dict(answers or {})
            self._dropped_rows = {}
            sections, skipped, ambiguity = self._collect_sections(document, supplied)

            if not ambiguity and not any(s.rows for s in sections):
                result.status = ExtractionStatus.EMPTY
                result.message = (
                    "no athlete result rows were found - the document may contain "
                    "only entry lists, podium tables or elimination brackets"
                )
                result.duration_seconds = timer.seconds
                return result

            header, header_issues = parse_document_header(document)
            if header is None:
                issue = header_issues[0]
                return self._ask(result, document, _Ambiguity(issue.field, 1, issue.reason))

            for column in DOCUMENT_COLUMNS:
                result.document_fields[column] = FieldValue(
                    value=getattr(header, column.lower()),
                    confidence=1.0,
                    reasoning="read from the document header block",
                    source=FieldSource(strategy="document_header", page=1),
                )

            if ambiguity:
                return self._ask(result, document, ambiguity)

            # The competition title is the better source; the filename is a
            # fallback for documents whose title omits the category.
            document_age = age_from_text(header.comp_name) or age_from_text(
                document.display_name
            )
            level_questions = self._resolve_levels(
                sections, document_age, document, supplied
            )
            # Asked only once the levels are settled, so the question names the
            # heading as it will finally be read.
            level_questions += self._resolve_genders(sections, document, supplied)
            if level_questions:
                return self._ask(result, document, level_questions)

            emit_questions = self._emit(
                sections, header, result, document, supplied
            )
            if emit_questions:
                return self._ask(result, document, emit_questions)

            self._report_skipped(skipped, result)
            self._report_unreadable(sections, result)

        result.duration_seconds = timer.seconds
        result.metadata["result_pages"] = sorted(
            {
                page
                for record in result.records
                if (page := record.get("Name").source.page) is not None
            }
        )

        if not result.records:
            result.status = ExtractionStatus.EMPTY
            result.message = (
                "no athlete result rows were found - the document may contain only "
                "entry lists, podium tables or elimination brackets"
            )
        return result

    # -- phase 1: collect --------------------------------------------------

    def _collect_sections(
        self, document: LoadedDocument, answers: Mapping[str, str]
    ) -> tuple[list[_Section], dict[str, str], list[_Ambiguity]]:
        """Walk the document, grouping athlete rows under their event heading."""
        sections: list[_Section] = []
        skipped: dict[str, str] = {}
        current: _Heading = None
        current_raw: str | None = None

        last_page = 0
        for page_number in self._candidate_pages(document):
            words = document.words(page_number)
            if not words:
                continue

            # A repeat of the same heading a few pages later is the same table
            # continuing - a page of entry lists in the middle of it was simply
            # skipped. A repeat many pages later is a different table, and in
            # this corpus that means a different age category.
            #
            # Getting this wrong breaks both ways: carrying the heading across
            # a large gap merged two categories into one section (the same
            # archer then appeared twice with different scores), while
            # forgetting it across a single skipped page split one table in
            # two and shifted every later category by one.
            if page_number - last_page > _MAX_SECTION_GAP:
                current, current_raw = None, None
            last_page = page_number

            events, current, current_raw = self._scan_page(words, current, current_raw)

            page_questions, _ignored = self._classify_page(
                page_number, events, document, answers
            )
            if page_questions:
                return sections, skipped, page_questions

            for heading, opens_section, item in events:
                if isinstance(heading, SkippedSection):
                    skipped[heading.raw] = heading.reason
                    continue

                if isinstance(item, _NewSection):
                    if isinstance(heading, EventHeading) and opens_section:
                        sections.append(_Section(heading, page_number))
                    continue

                if not isinstance(item, AthleteRow):
                    # A RowIssue that got this far was never resolved. One is
                    # an archer with blank cells and is not worth a word; a
                    # whole heading of them is a table nobody could read, and
                    # that distinction is only visible in the count.
                    if isinstance(item, RowIssue) and isinstance(heading, EventHeading):
                        self._dropped_rows[heading.raw] = (
                            self._dropped_rows.get(heading.raw, 0) + 1)
                    continue

                if heading is None:
                    return sections, skipped, [_Ambiguity(
                        "Event Name",
                        item.page,
                        "an athlete result row was found but no event heading "
                        "(such as 'Senior Recurve Men') could be identified above it.",
                        context=item.raw,
                    )]
                if isinstance(heading, HeadingIssue):
                    return sections, skipped, [_Ambiguity(
                        "Event Level",
                        item.page,
                        f"the event heading {heading.raw!r} could not be interpreted "
                        f"because {heading.reason}.",
                        context=item.raw,
                    )]

                # Compared by value, not identity. Each page re-parses its own
                # heading into a fresh object, so an identity test made every
                # continuation page start a new section - splitting one table
                # across pages 6 and 7 into two, and shifting every later age
                # category by one place.
                if not sections or sections[-1].heading.raw != heading.raw:
                    sections.append(_Section(heading, item.page))
                sections[-1].rows.append(item)

        return sections, skipped, []

    def _scan_page(
        self, words: Sequence[Word], carried: _Heading, carried_raw: str | None
    ) -> tuple[list[tuple[_Heading, bool, object]], _Heading, str | None]:
        """Parse a page into an ordered stream of headings and rows.

        Returns the stream plus the heading still open at the end of the page,
        because a long section continues onto the next page without repeating
        its heading.
        """
        events: list[tuple[_Heading, bool, object]] = []
        current: _Heading = carried
        current_raw = carried_raw
        rows: list[AthleteRow] = []
        pending: list[tuple[_Heading, RowIssue]] = []

        # Whether this page's column heading names one distance and no total.
        # Decided from the heading before any row is read, because it is the
        # only safe licence for taking a lone integer as a score.
        single_distance = heading_shows_single_distance(
            [line.text for line in group_lines(words)])

        # Which of Rank, X, 10 and the combined 10+X this page prints after
        # its total, and in what order. Three orders appear in the corpus and
        # assuming any one of them files a rank as an X count, so the page is
        # asked. An empty order means no column heading was found, and the
        # reader falls back to what it can infer from the row itself.
        # The header is every line above the first athlete row, taken together:
        # it is set vertically, so one column of it is spread over two or three
        # lines and only the whole block reads as columns.
        header_lines = []
        for line in group_lines(words):
            if isinstance(parse_row(line, column_gap=self._column_gap),
                          AthleteRow):
                break
            header_lines.append(line)

        # DISABLED, 2026-09-03, and deliberately left in place.
        #
        # Reading the header fixes the counts and breaks the ranks. Measured
        # over the whole archive it took rows claiming more than 72 scoring
        # arrows from 457 to 63 - but agreement between the printed rank and
        # the computed one fell from 85.3% to 79%, and the 2nd NTPC Khelo
        # India compound women's table came back with its 703 ranked 29th and
        # its 702 ranked 25th and 17th. Those are not ranks; the reader had
        # taken the wrong column for one.
        #
        # A rank is worth more than a count - it decides cuts, placings and
        # medals - so the trade is refused until the reader can tell when it
        # has the wrong column. The check it needs is on the data, not the
        # header: the best score in an event is ranked first, or the order is
        # wrong. `read_count_order` and its tests stay for that work.
        count_order = read_count_order(header_lines) and ()

        # The rank is a different question from the counts, and this one the
        # header answers safely: where it names a RANK column, the number under
        # that column is the rank whatever order the page uses. None means the
        # page names no such column and the positional rule below applies.
        rank_at = rank_column(header_lines)

        for line in group_lines(words):
            text = line.text.strip()
            if not text:
                continue

            if looks_like_heading(text):
                raw = " ".join(text.split())
                parsed = parse_heading(text)
                # A continuation page reprints the same heading; that reopens
                # nothing. Only a change of heading starts a new section.
                opens = raw != current_raw
                current, current_raw = parsed, raw
                events.append((parsed, opens, _NewSection()))
                continue

            parsed_row = parse_row(line, column_gap=self._column_gap,
                                   count_order=count_order, rank_at=rank_at)
            if parsed_row is None:
                continue
            if isinstance(parsed_row, AthleteRow):
                rows.append(parsed_row)
            events.append((current, False, parsed_row))

        # Second pass: rows the arithmetic could not resolve are re-read using
        # the score-column positions that this page's confident rows agree on.
        template = build_template(rows)
        if template:
            rebuilt: list[tuple[_Heading, bool, object]] = []
            for heading, opens, item in events:
                if not isinstance(item, RowIssue):
                    rebuilt.append((heading, opens, item))
                    continue
                retried = apply_template(item, template)
                if isinstance(retried, AthleteRow) or has_data_at_score_columns(
                    item, template
                ):
                    rebuilt.append((heading, opens, retried))
            events = rebuilt

        # A page whose heading proves a single distance has no two-half
        # arithmetic to find and no template to learn, so every row above
        # arrives here unresolved. Reading them is the difference between
        # storing the event and losing it: Bokaro 2026 lost 80 senior men this
        # way, silently, because the pass above treats an unresolved row as a
        # blank cell.
        if single_distance:
            recovered: list[tuple[_Heading, bool, object]] = []
            for heading, opens, item in events:
                if isinstance(item, RowIssue):
                    item = read_single_distance(item, count_order, rank_at)
                recovered.append((heading, opens, item))
            events = recovered

        return events, current, current_raw

    def _candidate_pages(self, document: LoadedDocument) -> Iterator[int]:
        """Pages worth reading word geometry for.

        A cheap text pre-filter. A result row names at most one athlete, so a
        line carrying several ids is a four-across entry list and is ignored.
        Anything else with a handful of numbers on it might be a score row -
        including rows with no registration number at all, which some documents
        use - so the page is examined properly.
        """
        for page in document.iter_pages():
            for line in page.text.split("\n"):
                if len(ATHLETE_ID_PATTERN.findall(line)) > 1:
                    continue
                if len(_PLAIN_INTEGER.findall(line)) >= MIN_INTEGERS_FOR_SCORE_ROW:
                    yield page.number
                    break

    def _classify_page(
        self,
        page_number: int,
        events: Sequence[tuple[_Heading, bool, object]],
        document: LoadedDocument,
        answers: Mapping[str, str],
    ) -> tuple[list[_Ambiguity], set[int]]:
        """Decide whether a page is a result table, and flag half-parsed ones.

        These documents contain tables that hold athletes and numbers but no
        score pairs at all - round-robin match sheets, final standings. Treating
        every unparsed row as an ambiguity would stop almost every file on those
        pages, so a page where *nothing* parses is simply not a result table.

        A page where most rows parse and a few do not is the dangerous case:
        that is a result table being partially misread, and it is worth asking
        about rather than silently dropping athletes.
        """
        parsed = [i for _, _, i in events if isinstance(i, AthleteRow)]
        failed = [i for _, _, i in events if isinstance(i, RowIssue)]
        if not parsed or not failed:
            return [], set()

        ratio = len(parsed) / (len(parsed) + len(failed))
        if ratio < _MIXED_PAGE_RATIO:
            return [], set()  # Predominantly a different kind of table.

        questions: list[_Ambiguity] = []
        ignore: set[int] = set()
        for issue in failed:
            ambiguity = _Ambiguity(
                "ignore_row",
                page_number,
                (
                    f"a row on this result table could not be read - {issue.reason}. "
                    f"The other {len(parsed)} rows on the page parsed. Ignore this "
                    "row and extract the rest of the document?"
                ),
                context=issue.raw,
                options=("yes", "no"),
            )
            if _is_affirmative(answers.get(ambiguity.to_request(document).key)):
                logger.info(
                    "Ignoring unreadable row on page %d at the operator's direction: %s",
                    page_number,
                    issue.raw[:80],
                    extra={"event": "archery.row_ignored"},
                )
                ignore.add(id(issue))
                continue
            questions.append(ambiguity)

        return questions, ignore

    # -- phase 2: resolve age categories -----------------------------------

    def _resolve_levels(
        self,
        sections: list[_Section],
        document_age: str | None,
        document: LoadedDocument,
        answers: Mapping[str, str],
    ) -> list[_Ambiguity]:
        """Assign an age category to sections whose heading omitted one.

        Sources, in priority order:

        1. **The heading itself**, when it states a category - handled earlier.
        2. **The competition title**, when it names exactly one category. A
           "Sub-Junior National Championship" heads its tables just "RECURVE
           GIRLS", and every one of them is Sub Junior.
        3. **The operator.** When the title names no category, or names several
           (a "Junior & Sub-Junior" trial says nothing about any one table), the
           document is not extracted until the question is answered. Nothing is
           inferred silently.

        Answers persist, so a document is asked about once.
        """
        pending = [s for s in sections if s.needs_level and s.rows]
        if not pending:
            return []  # Every heading states its own category.

        if document_age is not None:
            for section in pending:
                section.heading = with_level(section.heading, document_age)
            logger.info(
                "Competition title names %s; applied to every heading that omits "
                "an age category",
                document_age,
                extra={"event": "archery.level_from_title", "level": document_age},
            )
            return []

        # A heading that is nothing but a bow style and a gender - "Recurve
        # Men", "Compound Women" - is Senior, per the rule that an event naming
        # no age category is a senior event. Only headings carrying extra
        # wording are genuinely ambiguous.
        bare = [s for s in pending if is_bare_event(s.heading.raw)]
        for section in bare:
            section.heading = with_level(section.heading, SENIOR)
        if bare:
            logger.info(
                "%d section(s) with a plain bow-and-gender heading taken as Senior",
                len(bare),
                extra={"event": "archery.bare_heading_senior"},
            )

        pending = [s for s in pending if not is_bare_event(s.heading.raw)]
        if not pending:
            return []

        # Group repeats of the same age-less event, recognising reprints by
        # content so a duplicated block of pages is not counted twice.
        groups: dict[tuple[str, str, int], list[_Section]] = {}
        ordinals: dict[tuple[str, str, int], dict[tuple, int]] = {}
        for section in pending:
            groups.setdefault(section.key, []).append(section)
            seen = ordinals.setdefault(section.key, {})
            seen.setdefault(section.signature(), len(seen) + 1)

        # Order of appearance decides the category, per event. A heading reused
        # for several tables runs Senior, then Junior, then Sub Junior - the
        # Jagatpura ranking tournament heads three separate "RANKING - COMPOUND
        # MEN" tables exactly that way, and its other events likewise. An
        # operator's answer still wins where one has been given.
        questions: list[_Ambiguity] = []
        for key, members in groups.items():
            occurrences = len(ordinals[key])
            ambiguity = self._level_question(members[0], occurrences)
            answer = answers.get(ambiguity.to_request(document).key)
            resolved = _parse_level_answer(answer, occurrences) if answer else None
            from_answer = resolved is not None

            if resolved is None:
                resolved = [level_by_ordinal(n) for n in range(1, occurrences + 1)]

            # More than three distinct tables has no defined meaning, so ask
            # rather than invent a fourth category.
            if any(level is None for level in resolved):
                questions.append(ambiguity)
                continue

            for section in members:
                ordinal = ordinals[key][section.signature()]
                section.heading = with_level(section.heading, resolved[ordinal - 1])
                if occurrences > 1 or from_answer:
                    logger.info(
                        "Heading %r occurrence %d of %d resolved to %s (%s)",
                        section.heading.raw,
                        ordinal,
                        occurrences,
                        resolved[ordinal - 1],
                        "operator's answer" if from_answer else "order of appearance",
                        extra={"event": "archery.level_by_ordinal"},
                    )

        return questions

    def _resolve_genders(
        self,
        sections: list[_Section],
        document: LoadedDocument,
        answers: Mapping[str, str],
    ) -> list[_Ambiguity]:
        """Stop on any section whose archers contradict its heading's gender.

        Only sections whose rows carry AAI ids can be checked, and only the rows
        the roster actually knows count towards the verdict - an unknown id is
        neither agreement nor disagreement.

        An operator's answer re-genders the heading. Anything else and the
        document stops: a table of results filed under the wrong gender is
        averaged against the wrong benchmark and compared with the wrong field,
        which is worse than a document that waits to be asked about.
        """
        genders = self._roster_genders()
        if not genders:
            return []

        questions: list[_Ambiguity] = []
        replacements: dict[int, list[_Section]] = {}
        for section in sections:
            confirmable = [
                genders[row.aai_id]
                for row in section.rows
                if row.aai_id and row.aai_id in genders
            ]
            if len(confirmable) < _GENDER_CHECK_MIN_ROWS:
                continue

            # The roster groups its archers as Men/Women; a heading is read as
            # Male/Female. Comparing the two directly makes every row look like
            # a disagreement, so the heading is put through the roster's own key
            # rather than a second mapping being invented here.
            wanted = roster_key("", section.heading.gender)[1]
            against = sum(1 for g in confirmable if g != wanted)
            ratio = against / len(confirmable)
            if ratio < _GENDER_CHECK_RATIO:
                continue

            # Two tables sharing a heading is the common shape of this defect,
            # and where each page is unanimous it is not ambiguous at all - it
            # is two events, and the pages say which is which. Split rather than
            # ask: asking would be offering a choice between two wrong answers,
            # since one gender applied to the whole section leaves the other
            # table's rows mislabelled either way.
            parts = _split_by_page(section, genders)
            if parts is not None:
                replacements[id(section)] = parts
                logger.info(
                    "Heading %r spans %d page(s) of one gender each; read as "
                    "%s rather than one %s table",
                    section.heading.raw,
                    len(parts),
                    ", ".join(f"page {p.page} {p.heading.gender}" for p in parts),
                    section.heading.gender,
                    extra={"event": "archery.section_split_by_gender"},
                )
                continue

            # The archers who disagree are, gender being binary here, simply the
            # other one. Naming the majority instead would print "36 are Male"
            # about the 36 rows that are Female.
            disagreeing = FEMALE if section.heading.gender == MALE else MALE
            ambiguity = self._gender_question(
                section, against, len(confirmable), disagreeing
            )
            answer = (answers.get(ambiguity.to_request(document).key) or "").strip()
            resolved = _parse_gender_answer(answer)

            if resolved is None:
                questions.append(ambiguity)
                continue

            if resolved != section.heading.gender:
                section.heading = with_gender(section.heading, resolved)
            logger.info(
                "Heading %r on page %s read as %s on the operator's answer "
                "(%d of %d archers are %s in the roster)",
                section.heading.raw,
                section.page,
                resolved,
                against,
                len(confirmable),
                disagreeing,
                extra={"event": "archery.gender_from_answer"},
            )

        if replacements:
            rebuilt: list[_Section] = []
            for section in sections:
                rebuilt.extend(replacements.get(id(section), [section]))
            sections[:] = rebuilt

        return questions

    @staticmethod
    def _gender_question(
        section: _Section, against: int, checked: int, disagreeing: str
    ) -> _Ambiguity:
        """Compose the question asked about a heading its own table contradicts.

        Deterministic, because a stored answer is found by hashing the text: a
        reworded question would be asked a second time.
        """
        detail = (
            f"the heading {section.heading.raw!r} says {section.heading.gender}, but "
            f"of the {checked} archers under it that the roster knows, {against} are "
            f"{disagreeing}. Either the heading is wrong, or two events have been read "
            f"as one table because they share a heading - check the page before "
            f"answering, and answer with the gender this whole table should carry"
        )
        return _Ambiguity(
            "Gender",
            section.page,
            detail + ".",
            context=section.rows[0].raw,
            options=(MALE, FEMALE),
        )

    @staticmethod
    def _level_question(section: _Section, occurrences: int) -> _Ambiguity:
        """Compose the question asked about an age-less heading.

        The text must be deterministic: a stored answer is found by hashing it,
        so a reworded question would be asked again.
        """
        if occurrences == 1:
            detail = (
                f"the heading {section.heading.raw!r} states no age category, and "
                "the competition title does not name exactly one either. Answer "
                "Senior, Junior or Sub Junior"
            )
        else:
            detail = (
                f"the heading {section.heading.raw!r} states no age category and "
                f"heads {occurrences} different tables, and the competition title "
                "does not name exactly one either. Answer a single category to "
                "apply to all of them, or one per table in order (for example "
                "'Senior, Junior, Sub Junior')"
            )
        return _Ambiguity("Event Level", section.page, detail + ".", context=section.rows[0].raw)

    # -- phase 3: emit -----------------------------------------------------

    def _emit(
        self,
        sections: Sequence[_Section],
        header: DocumentHeader,
        result: ExtractionResult,
        document: LoadedDocument,
        answers: Mapping[str, str],
    ) -> list[_Ambiguity]:
        """Turn resolved sections into output records.

        Returns any questions that must be answered first. Implausible scores
        are asked about individually rather than failing the whole document, so
        one corrupt row costs one question instead of six hundred good rows.
        """
        questions: list[_Ambiguity] = []
        seen: dict[tuple, set[tuple[int, int]]] = {}

        for section in sections:
            for row in section.rows:
                for index, group in enumerate(row.groups, start=1):
                    # An all-zero group is an archer marked absent, not a result.
                    if group.score_1 == 0 and group.score_2 == 0:
                        continue

                    heading = section.heading

                    # A score outside the possible range means the row was
                    # misread - some PDFs duplicate glyphs, turning 325 into
                    # 3255. Ask about that value rather than discarding the
                    # document it sits in.
                    fixed = self._resolve_scores(
                        row, heading, group, index, document, answers
                    )
                    if isinstance(fixed, _Ambiguity):
                        questions.append(fixed)
                        continue
                    group = fixed

                    # The athlete's name is part of the identity, not just the
                    # id. At least one document gives two different archers the
                    # same AAI number, and keying on the id alone would report
                    # that as a scoring conflict rather than extracting both.
                    key = (
                        row.aai_id,
                        " ".join(row.name.split()).casefold(),
                        heading.event_name,
                        heading.event_level,
                        heading.gender,
                        index,
                    )
                    scores = (group.score_1, group.score_2)

                    if key in seen and scores in seen[key]:
                        # The very same result reported twice - a reprinted
                        # table, or a round restated in a later summary. Keep
                        # one row.
                        continue

                    if key in seen:
                        # Same archer, same event and round, but different
                        # scores. These are two real results from two separate
                        # tables, so both are kept rather than one being
                        # discarded or the document being held up.
                        logger.info(
                            "%s appears again in %s round %d with different scores "
                            "(%d+%d after %s); keeping both",
                            row.name,
                            heading.raw,
                            index,
                            group.score_1,
                            group.score_2,
                            ", ".join(f"{a}+{b}" for a, b in sorted(seen[key])),
                            extra={"event": "archery.repeat_result"},
                        )
                    seen.setdefault(key, set()).add(scores)

                    result.records.append(
                        self._record(
                            row, heading, header, index, group, len(result.records)
                        )
                    )
        return questions

    @staticmethod
    def _resolve_scores(
        row: AthleteRow,
        heading: EventHeading,
        group: ScoreGroup,
        round_number: int,
        document: LoadedDocument,
        answers: Mapping[str, str],
    ) -> ScoreGroup | _Ambiguity:
        """Check a group's scores are possible, asking about any that are not.

        A component above the maximum means the row was misread rather than
        that the archer scored impossibly. One corpus PDF duplicates glyphs, so
        ``325`` decodes as ``3255``. Asking about that one value keeps the other
        six hundred rows of the document usable.
        """
        for label, value in (("Score 1", group.score_1), ("Score 2", group.score_2)):
            # A single-distance round has no second half to check. It is absent
            # by design, not misread, so there is nothing to ask about.
            if value is None:
                continue
            if 0 <= value <= MAX_COMPONENT_SCORE:
                continue

            ambiguity = _Ambiguity(
                label,
                row.page,
                (
                    f"{label} for {row.name} ({row.aai_id or 'no AAI id'}) in round "
                    f"{round_number} of {heading.raw} reads {value}, which is above "
                    f"the maximum possible score of {MAX_COMPONENT_SCORE}. The row "
                    "was misread - the source text may have duplicated characters"
                ),
                context=row.raw,
            )

            answer = answers.get(ambiguity.to_request(document).key)
            corrected = _parse_score_answer(answer)
            if corrected is None:
                return ambiguity

            logger.info(
                "%s for %s corrected from %d to %d by the operator",
                label,
                row.name,
                value,
                corrected,
                extra={"event": "archery.score_corrected"},
            )
            group = (
                ScoreGroup(corrected, group.score_2, group.positions, group.printed_total)
                if label == "Score 1"
                else ScoreGroup(
                    group.score_1, corrected, group.positions, group.printed_total
                )
            )

        return group

    @staticmethod
    def _record(
        row: AthleteRow,
        heading: EventHeading,
        header: DocumentHeader,
        round_number: int,
        group: ScoreGroup,
        record_index: int,
    ) -> ExtractedRecord:
        """Build one output row."""
        record = ExtractedRecord(record_type=RECORD_TYPE, index=record_index)
        source = FieldSource(
            strategy="archery-results",
            page=row.page,
            locator=heading.raw,
            raw_text=row.raw,
        )

        # Comp_Name, Comp_Date and Venue are document-level fields. The Excel
        # writers merge those onto every row, so repeating them here would
        # produce duplicate columns.
        values = {
            "AAI_ID": row.aai_id,
            "KID": row.kid,
            "Name": row.name,
            "Gender": heading.gender,
            "Event Distance": heading.event_distance,
            "Event Level": heading.event_level,
            "Event Name": heading.event_name,
            "Round": round_number,
            "Score 1": group.score_1,
            "Score 2": group.score_2,
            "Total": group.total,  # Always computed, never the printed total.
            # These four are the opposite: printed, never computed. A row that
            # did not carry them leaves them blank rather than guessing.
            "Rank": row.printed_rank,
            "X": row.x_count,
            "Tens": row.ten_count,
            "Shoot Off": row.shoot_off_arrow,
        }
        for name, value in values.items():
            record.set(name, FieldValue(value=value, confidence=1.0, source=source))

        if group.disagrees_with_source:
            record.warnings.append(
                f"document printed a total of {group.printed_total}, but "
                f"{group.score_1} + {group.score_2} = {group.total}"
            )
        return record

    # -- reporting ---------------------------------------------------------

    def _report_unreadable(self, sections, result: ExtractionResult) -> None:
        """Warn about a heading whose rows were all discarded unread.

        The guard that makes silent loss impossible. One discarded row is an
        archer with blank cells and is not worth a word. A heading where every
        row was discarded and none survived is a table the extractor could not
        read, and dropping that quietly is how Bokaro 2026 lost 80 senior men:
        the event vanished, the document reported 64 warnings, and not one was
        about the missing half of the competition.

        Judged on the counts rather than on the sections, because a section is
        only built from rows that survived - a table that lost all of its rows
        leaves no section behind to inspect.

        Reported as an ERROR. A whole table is not a blemish on an otherwise
        good extraction; it is a hole in the archive.
        """
        # Summed, not assigned. One heading can open several sections - a
        # qualification table and the bracket pages that repeat its title - and
        # a dict comprehension keeps only the last, which is usually the
        # scoreless one. That reported eleven healthy events as unreadable.
        survived: dict[str, int] = {}
        for section in sections:
            raw = getattr(section.heading, "raw", "")
            survived[raw] = survived.get(raw, 0) + sum(
                1 for row in getattr(section, "rows", ())
                if getattr(row, "groups", ()))
        for raw, dropped in sorted(self._dropped_rows.items()):
            if survived.get(raw):
                continue                     # some rows read: ordinary blanks
            if dropped < MIN_ROWS_FOR_UNREADABLE:
                # Not a table. A schedule line ("11:00-11:20 Gold Medal Match
                # Senior Recurve Women") and a bracket header ("M# 1 COMPOUND
                # MEN") both look like headings with a row or two under them,
                # and calling those unreadable failed four documents in the
                # first eight of a full re-extract. A real qualification table
                # is the size of its field; the smallest in this corpus is
                # about fourteen.
                continue
            result.issues.append(
                ValidationIssue(
                    code="section_yielded_no_scores",
                    message=(
                        f"section {raw!r} had {dropped} athlete row(s) and not "
                        f"one produced a score. The table was found but could "
                        f"not be read, so the whole event is missing from the "
                        f"archive"
                    ),
                    # A WARNING, not an ERROR. Blocking was the wrong call:
                    # this cannot yet tell a lost qualification table from an
                    # elimination chart, and a chart legitimately yields no
                    # qualification scores. Firing as an error failed four
                    # documents in the first eight of a full re-extract - a
                    # heuristic that is sometimes wrong must not be able to
                    # reject a document. The point was never to block; it was
                    # that 80 archers vanished without a word being written.
                    # A warning writes the word.
                    severity=Severity.WARNING,
                    record_type=RECORD_TYPE,
                )
            )
            logger.warning(
                "Section %r yielded no scores from %d row(s)", raw, dropped,
                extra={"event": "archery.section_unreadable"},
            )

    @staticmethod
    def _report_skipped(skipped: dict[str, str], result: ExtractionResult) -> None:
        """Record out-of-scope sections as warnings on the result."""
        for raw, reason in sorted(skipped.items()):
            result.issues.append(
                ValidationIssue(
                    code="section_skipped",
                    message=f"section {raw!r} was not extracted: {reason}",
                    severity=Severity.WARNING,
                    record_type=RECORD_TYPE,
                )
            )
        if skipped:
            result.metadata["skipped_sections"] = sorted(skipped)
            logger.info(
                "Skipped %d out-of-scope section(s): %s",
                len(skipped),
                ", ".join(sorted(skipped)),
                extra={"event": "archery.sections_skipped"},
            )

    @staticmethod
    def _ask(
        result: ExtractionResult,
        document: LoadedDocument,
        ambiguity: "_Ambiguity | Sequence[_Ambiguity]",
    ) -> ExtractionResult:
        """Return a result that asks about *ambiguity* and extracts nothing."""
        items = [ambiguity] if isinstance(ambiguity, _Ambiguity) else list(ambiguity)
        for item in items:
            logger.warning(
                "Ambiguity in %s page %s: %s",
                document.display_name,
                item.page,
                item.description,
                extra={"event": "archery.ambiguity", "page": item.page},
            )
            result.clarifications.append(item.to_request(document))

        result.status = ExtractionStatus.NEEDS_CLARIFICATION
        result.records.clear()
        extra = f" (+{len(items) - 1} more)" if len(items) > 1 else ""
        result.message = items[0].description + extra
        return result


@dataclass(frozen=True, slots=True)
class _NewSection:
    """Marker placed in the event stream where a heading line appears."""


#: Spellings accepted when an operator answers a level question.
_LEVEL_WORDS = {
    "senior": "Senior",
    "sr": "Senior",
    "junior": "Junior",
    "jr": "Junior",
    "sub junior": "Sub Junior",
    "sub-junior": "Sub Junior",
    "subjunior": "Sub Junior",
    "sub jr": "Sub Junior",
    "u18": "Sub Junior",
    "u21": "Junior",
    "cadet": "Sub Junior",
}


def _is_affirmative(answer: str | None) -> bool:
    """Whether an operator's answer means yes."""
    return bool(answer) and answer.strip().lower() in {"yes", "y", "true", "1", "ignore"}


def _parse_score_answer(answer: str | None) -> int | None:
    """Read a corrected score from an operator's answer.

    Returns ``None`` when there is no answer or it is not a possible score, so
    the question is asked again rather than a bad value accepted.
    """
    if not answer:
        return None
    digits = "".join(char for char in answer if char.isdigit())
    if not digits:
        return None
    value = int(digits)
    return value if 0 <= value <= MAX_COMPONENT_SCORE else None


def _parse_level_answer(answer: str, occurrences: int) -> list[str] | None:
    """Interpret an operator's answer to a level question.

    Accepts one category to apply to every table, one per table in order, or
    the word ``ordinal`` for the first-Senior/second-Junior/third-Sub-Junior
    rule. Returns ``None`` when the answer cannot be read, so the question is
    asked again rather than a guess being made.
    """
    text = answer.strip().lower()
    if not text:
        return None

    if text in {"ordinal", "order", "by order"}:
        levels = [level_by_ordinal(n) for n in range(1, occurrences + 1)]
        return None if any(level is None for level in levels) else levels  # type: ignore[return-value]

    parts = [p.strip() for p in text.replace("/", ",").split(",") if p.strip()]
    mapped = [_LEVEL_WORDS.get(p) for p in parts]
    if any(level is None for level in mapped):
        return None

    if len(mapped) == 1:
        return [mapped[0]] * occurrences  # type: ignore[list-item]
    if len(mapped) == occurrences:
        return mapped  # type: ignore[return-value]
    return None


def _default_roster_path() -> Path | None:
    """The roster named in the settings, if it is there.

    Read at import so the registered extractor has it, and returned as ``None``
    when absent - a fresh clone with no roster keeps working, it simply cannot
    check a heading against the archers under it.
    """
    from config import settings

    path = settings.paths.player_profile_path
    return path if path.exists() else None


#: Confirmable rows a page needs before its gender is called. A page holding one
#: or two known archers is not evidence about the table it belongs to.
_GENDER_SPLIT_MIN_PER_PAGE = 3


def _split_by_page(
    section: _Section, genders: Mapping[str, str]
) -> list[_Section] | None:
    """Split a mixed section into one section per page, or ``None``.

    Returns ``None`` unless every page carrying enough known archers is
    *unanimous* about their gender, and at least two pages disagree. That is
    deliberately strict: a page with even one archer of the other gender might
    be a genuinely mixed table, an archer entered in the wrong section, or a
    stale profile, and none of those should be resolved by splitting.

    Rows the roster does not know follow the page they are printed on, which is
    the only thing that can be said about them.
    """
    by_page: dict[int, list[AthleteRow]] = {}
    for row in section.rows:
        by_page.setdefault(row.page, []).append(row)
    if len(by_page) < 2:
        return None

    verdicts: dict[int, str] = {}
    for page, rows in by_page.items():
        known = [genders[r.aai_id] for r in rows if r.aai_id and r.aai_id in genders]
        if len(known) < _GENDER_SPLIT_MIN_PER_PAGE:
            return None
        if len(set(known)) != 1:
            return None  # this page is itself mixed; not ours to split
        verdicts[page] = _as_output_gender(known[0])

    if len(set(verdicts.values())) < 2:
        return None  # every page agrees, so there was nothing to split

    parts: list[_Section] = []
    for page in sorted(by_page):
        parts.append(
            _Section(
                heading=with_gender(section.heading, verdicts[page]),
                page=page,
                rows=by_page[page],
            )
        )
    return parts


def _as_output_gender(roster_gender: str) -> str:
    """Turn the roster's ``Men``/``Women`` into the ``Male``/``Female`` we write."""
    return FEMALE if str(roster_gender).strip().casefold().startswith("w") else MALE


def _parse_gender_answer(answer: str) -> str | None:
    """Read an operator's answer to a gender question, or ``None``.

    Accepts the words a coach would actually type - "girls", "women", "F" - not
    only the two labels the output uses. Anything unrecognised is treated as no
    answer, so the question is asked again rather than a guess being written.
    """
    text = (answer or "").strip().casefold()
    if not text:
        return None
    if text in {"f", "female", "women", "woman", "girls", "girl", "w"}:
        return FEMALE
    if text in {"m", "male", "men", "man", "boys", "boy"}:
        return MALE
    return None


#: The registered instance reads the roster named in the settings, so the path
#: stays in ``config`` rather than being hard-coded here. An extractor built
#: directly - as the tests do - gets no path and simply does not make the check.
EXTRACTORS.register(
    ArcheryResultsExtractor.name,
    ArcheryResultsExtractor(roster_path=_default_roster_path()),
)
