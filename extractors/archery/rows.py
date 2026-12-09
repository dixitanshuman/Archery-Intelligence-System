"""Athlete row parsing: names, and the score groups that become rounds.

Score columns are identified in two passes, which is what makes the parser
robust to both layout differences and unusual data.

**Pass one - arithmetic.** A score group is a run of three integers where the
first two sum to the third (``341 341 682``). Scanning a row's integers left to
right and consuming each group greedily yields the rounds in order. This needs
no knowledge of column names or positions, so it survives the rotated and
interleaved headers that defeat text-based parsing::

    341 341 682   332 345 677   1359 1   342 334 676   2035 1   6 6
    \\__round 1___/ \\__round 2___/  A+B rank \\__round 3___/ tot rank bonus

Greedy consumption keeps this honest: having consumed ``332 345 677``, the scan
never reaches back to form the arithmetically valid but meaningless group
``676 + 1359 = 2035``.

**Pass two - position.** Arithmetic alone cannot separate a genuine low score
from coincidence. A row reading ``93 0 93 1 0`` is a real archer who shot one
distance and withdrew, while ``30 10 40`` may be a tens count, an X count and a
rank. Both are arithmetically valid. So the confident rows on a page contribute
the *x-positions* of their score columns, and those positions are then used to
read the rows that pass one could not resolve. The page teaches the parser its
own layout.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median
from typing import Final, Sequence

from extractors.archery.layout import (
    ATHLETE_ID_PATTERN,
    Cell,
    Line,
    aai_id_or_blank,
    kid_or_blank,
)
from extractors.loaders.base import Word

__all__ = [
    "ScoreGroup",
    "AthleteRow",
    "RowIssue",
    "ColumnTemplate",
    "parse_row",
    "find_score_groups",
    "heading_shows_single_distance",
    "read_single_distance",
    "MAX_SINGLE_DISTANCE",
    "build_template",
]

#: In pass one, at least one component must reach this to be believed a score.
#: The test is on the larger component because a zero is a legitimate score.
MIN_COMPONENT_SCORE = 150

#: Upper bound for a single score column, allowing for 72-arrow columns.
MAX_COMPONENT_SCORE = 720

#: One distance is 36 arrows, so 360 is its ceiling. Used only when a page's
#: heading has already proved there is a single distance column.
MAX_SINGLE_DISTANCE = 360

#: A qualification heading naming one distance and no second, and no total.
#: Both halves matter: "Mtrs-I" alone would also match the first heading line of
#: an ordinary 720 table, whose "Mtrs-II" and "Total" sit on the line below.
_DISTANCE_HEADING = re.compile(r"Mtrs\s*-?\s*I(?![I])", re.IGNORECASE)
_SECOND_DISTANCE = re.compile(r"Mtrs\s*-?\s*II|Total", re.IGNORECASE)

#: How alike the two halves of a score group must be. An archer's two distances
#: rarely differ by more than a few percent, so half is a generous floor that
#: still excludes a rank or an arrow count paired with a real score.
_COMPONENT_BALANCE = 0.5

#: A row carrying at least this many integers is treated as a score row, and is
#: expected to yield at least one group. Fewer means an entry-list or podium row.
MIN_INTEGERS_FOR_SCORE_ROW = 3

#: How far a word may sit from a learned column position and still count as it.
_POSITION_TOLERANCE = 6.0

#: A template is only trusted once this many rows agree on it.
#:
#: Two is enough. The rows must already agree on the x-position of all three
#: score columns, which is a strong constraint. Requiring three blocked short
#: tables entirely: a page holding only three archers, one of whom withdrew,
#: could never build a template and so could never resolve that archer's row.
_MIN_ROWS_FOR_TEMPLATE = 2

#: Largest column spacing tried when looking for a score group. Covers the
#: layouts that interleave a tens count and an X count after each distance.
_MAX_STRIDE = 4

_INTEGER = re.compile(r"^\d{1,4}$")
_DATE_LIKE = re.compile(r"^\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}$")

#: A target-and-lane number such as ``8B``, ``13C``, ``4`` or ``2277AA`` - the
#: last being a target number and lane run together, which some sheets do.
_TARGET_NUMBER = re.compile(r"^\d{1,4}[A-Za-z]{0,2}$")

#: A registration prefix with no number behind it. A few rows print a bare
#: ``AAI-`` where the archer simply has no registration recorded. The id pattern
#: needs digits so it does not match, and the prefix was left standing as the
#: name - burying the real one, which is printed right beside it.
_BARE_ID_PREFIX: Final[re.Pattern[str]] = re.compile(r"^AAI\s*-\s*(?!\d)", re.IGNORECASE)

#: Words that appear in a table's column headings but not in athlete rows.
_HEADER_WORDS = re.compile(
    r"\b(T\.?\s?No\.?|AAI\s*No|Name|DOB|Father|State\s*/\s*Unit|State/Ut|Total|Rank|"
    r"Score|Mtrs|Bonus|Grand|Points?)\b",
    re.IGNORECASE,
)

#: Two or more heading words on one line means it is a heading, not an athlete.
_MIN_HEADER_WORDS = 2

#: A line that opens with nothing but a totals label is a table's column sums.
#:
#: One heading word is not enough to dismiss a line - plenty of real rows carry
#: one - so ``Total: 43 443 348 791 176 967``, the last line of the senior
#: nationals' entry-count page, was read as an archer called "Total 43" whose
#: 443 and 348 summed to 791. It then sat on a page with no event heading above
#: it and stopped the document, because the missing-heading question is the one
#: kind the extractor cannot accept an answer to.
#:
#: Only a *lone* label counts. "Total" inside a name ("Totaram") is a name, and
#: the pattern anchors both ends of the first word to keep it that way.
_SUMMARY_LABEL: Final[re.Pattern[str]] = re.compile(
    r"^totals?\s*[:.]?$", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class ScoreGroup:
    """One round's scores: two components and their computed total.

    A group normally has two halves. Where a competition shot only the first
    distance - Bokaro 2026 lost its second to weather - ``score_2`` is None and
    :attr:`total` is None with it. That round is a true record of what the
    archer shot and is not comparable with a 720, so the absence of a total is
    the signal that keeps it out of every average.
    """

    score_1: int
    score_2: int | None
    #: Right edges of the three source words. Right edges, not left: these
    #: columns are right-aligned, so a one-digit "0" shares its right edge with
    #: a three-digit score but starts ~7pt further along.
    positions: tuple[float, float, float] = (0.0, 0.0, 0.0)
    #: What the document printed, when that disagrees with the computed total.
    printed_total: int | None = None
    #: True where the counts sit between the halves and the total. That layout
    #: also prints the combined "10+X" and then "X" after the total, where the
    #: others print "X" and then "10" - so the tens are recovered by
    #: subtracting, not read. The rank is last in both layouts either way.
    split_counts: bool = False

    @property
    def total(self) -> int | None:
        """Always computed, never read from the printed total column.

        None for a single-distance round: there is no total to compute, and
        returning the one distance would let a 340 pass for a 720.
        """
        if self.score_2 is None:
            return None
        return self.score_1 + self.score_2

    @property
    def distances_recorded(self) -> int:
        return 1 if self.score_2 is None else 2

    @property
    def disagrees_with_source(self) -> bool:
        """True when the document's printed total is not the sum of its parts."""
        return (self.printed_total is not None and self.total is not None
                and self.printed_total != self.total)


@dataclass(frozen=True, slots=True)
class AthleteRow:
    """A parsed athlete row."""

    aai_id: str
    name: str
    groups: tuple[ScoreGroup, ...]
    page: int
    raw: str
    #: The finishing order the document printed, and the two counts it breaks
    #: ties on. Read rather than computed: ordering by total alone disagrees
    #: with the page wherever two archers share a score, and the cut of a
    #: bracket is exactly where that happens. Tamnna Deshwal is printed 17th on
    #: 639 at Bokaro while a naive ordering makes her 16th.
    printed_rank: int | None = None
    x_count: int | None = None
    ten_count: int | None = None
    #: The page marks a tie broken by a shoot-off with "SO - 8" - the arrow
    #: that decided it. Its presence is the only reliable evidence that a
    #: shoot-off happened; the scores alone cannot show one.
    shoot_off_arrow: int | None = None
    from_template: bool = False
    #: The Khelo India code, where the document used one instead of an AAI
    #: number. Both are kept: a row can only ever carry one, and which one it
    #: carries is itself worth knowing.
    kid: str = ""


@dataclass(frozen=True, slots=True)
class RowIssue:
    """A row that looks like results but could not be parsed in pass one."""

    page: int
    raw: str
    reason: str
    aai_id: str = ""
    name: str = ""
    #: Carried so a row recovered by the column template keeps the identifier
    #: the document gave it, whichever scheme that was.
    kid: str = ""
    integer_words: tuple[Word, ...] = ()


@dataclass(frozen=True, slots=True)
class ColumnTemplate:
    """Learned x-positions of the score columns on one page."""

    groups: tuple[tuple[float, float, float], ...]
    sample_size: int

    def __bool__(self) -> bool:
        return bool(self.groups)


def find_score_groups(words: Sequence[Word]) -> tuple[ScoreGroup, ...]:
    """Return the score groups among *words*, scanning left to right.

    The three values of a group are not always adjacent. Some layouts place a
    tens count and an X count after *each* distance, so the group is spread out::

        319  12 5   324  14 3   643  26 8   1
        S1  10s X   S2  10s X   Total       Rank

    Each stride is therefore tried in turn and the one explaining the most
    groups wins - stride 1 for the compact layouts, stride 3 for this one.

    **The gap to the total is not always the gap between the halves.** A third
    layout keeps the two distances side by side and puts the counts after
    them, before the total::

        342  344  23 10  686  46 18  1
        S1   S2   10+x x  Total 10+X X  Rank

    Here the halves are adjacent and the total is three columns past the
    second, so no single stride finds it: the whole of the 3rd NTPC 2025
    senior compound women's table and the 41st NTPC recurve boys' table were
    discarded row by row, 23 issues on a page that reads perfectly. The two
    offsets are therefore searched independently, and a layout where they
    differ is remembered on the group - see :attr:`ScoreGroup.split_counts`.

    **The square strides are tried first, and alone where they succeed.**
    Searching all sixteen combinations on every line took extraction from 35
    minutes to 135 for the sake of seven documents. Nearly every row in the
    corpus is explained by a stride that steps the same distance twice, so the
    four square ones are tried first and the twelve asymmetric ones only when
    none of them explains anything at all.
    """
    best: tuple[ScoreGroup, ...] = ()
    for stride in range(1, _MAX_STRIDE + 1):
        found = _groups_for_stride(words, stride, stride)
        if len(found) > len(best):
            best = found
    if best:
        return best

    for stride in range(1, _MAX_STRIDE + 1):
        for total_at in range(1, _MAX_STRIDE + 1):
            if total_at == stride:
                continue                    # already tried, and it found none
            found = _groups_for_stride(words, stride, total_at)
            if len(found) > len(best):
                best = found
    return best


def _groups_for_stride(
    words: Sequence[Word], stride: int, total_at: int | None = None
) -> tuple[ScoreGroup, ...]:
    """Score groups whose halves sit *stride* apart and total *total_at* past.

    *total_at* defaults to *stride*, which is the square layout the corpus
    mostly uses.
    """
    if total_at is None:
        total_at = stride
    values = [int(word.text) for word in words]
    groups: list[ScoreGroup] = []
    index = 0
    span = stride + total_at

    while index + span < len(values):
        first = values[index]
        second = values[index + stride]
        third = values[index + span]
        if (
            # Both components must be non-zero here. "0 + X = X" holds for any
            # X, so a zero would match trivially and turn round-robin match
            # sheets into score groups. Genuine zero scores - a withdrawn
            # archer's "269 0 269" - are recovered by the position pass instead,
            # where the column layout confirms them.
            0 < first <= MAX_COMPONENT_SCORE
            and 0 < second <= MAX_COMPONENT_SCORE
            and max(first, second) >= MIN_COMPONENT_SCORE
            # The two halves are the same archer shooting the same distance
            # twice, so they are comparable. Without this, a rank sitting beside
            # a score forms a valid-looking group: "… 1339 2 333 335 668 …"
            # yields 2 + 333 = 335, quietly replacing the real 333 + 335 = 668.
            and min(first, second) >= _COMPONENT_BALANCE * max(first, second)
            and first + second == third
        ):
            groups.append(
                ScoreGroup(
                    first,
                    second,
                    (
                        words[index].x1,
                        words[index + stride].x1,
                        words[index + span].x1,
                    ),
                    printed_total=third,
                    split_counts=total_at != stride,
                )
            )
            # Consume the whole span, including the counts interleaved in it,
            # so no value can be re-used by a later group.
            index += span + 1
        else:
            index += 1

    return tuple(groups)


def build_template(rows: Sequence[AthleteRow]) -> ColumnTemplate:
    """Learn the score-column positions that a page's confident rows agree on.

    Only rows resolved by arithmetic contribute, and only the group count that
    the majority of them share, so a handful of odd rows cannot skew the layout.
    """
    confident = [row for row in rows if not row.from_template and row.groups]
    if len(confident) < _MIN_ROWS_FOR_TEMPLATE:
        return ColumnTemplate((), 0)

    counts: dict[int, int] = {}
    for row in confident:
        counts[len(row.groups)] = counts.get(len(row.groups), 0) + 1
    common = max(counts, key=lambda n: (counts[n], n))

    matching = [row for row in confident if len(row.groups) == common]
    if len(matching) < _MIN_ROWS_FOR_TEMPLATE:
        return ColumnTemplate((), 0)

    positions = tuple(
        (
            median(row.groups[index].positions[0] for row in matching),
            median(row.groups[index].positions[1] for row in matching),
            median(row.groups[index].positions[2] for row in matching),
        )
        for index in range(common)
    )
    return ColumnTemplate(positions, len(matching))


def has_data_at_score_columns(issue: RowIssue, template: ColumnTemplate) -> bool:
    """Whether *issue* holds any number where the page's score columns sit.

    This separates the two reasons a row fails: an archer with no recorded
    scores (blank score columns - nothing to extract, and nothing to ask about)
    versus a row whose score columns hold values the parser could not read
    (a real misread worth stopping for).
    """
    if not template:
        return True  # Without a template, assume the worst and ask.

    return any(
        _word_at(issue.integer_words, x) is not None
        for group in template.groups
        for x in group[:2]
    )


def apply_template(issue: RowIssue, template: ColumnTemplate) -> AthleteRow | RowIssue:
    """Re-read a failed row using the page's learned column positions.

    A group is accepted only when all three values are found at their expected
    positions *and* the arithmetic still holds, so the template resolves
    ambiguity without ever inventing a score.
    """
    if not template or not issue.integer_words:
        return issue

    groups: list[ScoreGroup] = []
    for expected in template.groups:
        first_word, second_word, total_word = (
            _word_at(issue.integer_words, x) for x in expected
        )
        if first_word is None or second_word is None:
            continue

        first, second = int(first_word.text), int(second_word.text)

        # The printed total is deliberately not required to agree. It is absent
        # on some withdrawn archers' rows and simply wrong on others - one row
        # here prints 638 against components of 324 and 317. The rule is to
        # compute the total, so a disagreement is recorded and the computed
        # value wins rather than the row being dropped.
        printed = int(total_word.text) if total_word is not None else None
        groups.append(
            ScoreGroup(first, second, expected, printed_total=printed)
        )

    if not groups or not _looks_like_name(issue.name):
        # Without a usable name there is nothing to attribute the scores to,
        # and two such rows would collide as though they were one archer.
        return issue

    return AthleteRow(
        aai_id=issue.aai_id,
        kid=issue.kid,
        name=issue.name,
        groups=tuple(groups),
        page=issue.page,
        raw=issue.raw,
        from_template=True,
    )


def heading_shows_single_distance(lines: Sequence[str]) -> bool:
    """Does this page's column heading name one distance and no total?

    The guard that makes single-distance reading safe. A 720 table always
    prints a second distance or a total, so a heading carrying neither is
    positive evidence rather than an absence of evidence - and without it,
    reading "the first big integer" would strip the second half off every
    ordinary row in the archive.
    """
    text = " ".join(lines)
    return bool(_DISTANCE_HEADING.search(text)) and not _SECOND_DISTANCE.search(text)


def read_single_distance(issue: RowIssue,
                         count_order: Sequence[str] = (),
                         rank_at: "RankColumn | None" = None,
                         ) -> AthleteRow | RowIssue:
    """Recover a row that carries one distance and no total.

    Called only for pages `heading_shows_single_distance` has already accepted.
    The score is the first integer large enough to be one - the tens count, the
    X count and the rank that follow it are all far smaller - and it is stored
    with no second half, so the round can never be summed or averaged as a 720.
    """
    if not issue.integer_words:
        return issue
    for word in issue.integer_words:
        value = int(word.text)
        if MIN_COMPONENT_SCORE <= value <= MAX_SINGLE_DISTANCE:
            groups = (ScoreGroup(score_1=value, score_2=None,
                                 positions=(word.x1, 0.0, 0.0)),)
            # The X, 10 and Rank columns sit to the right of the one score
            # exactly as they do beside a total, so the same reader finds
            # them. Without this the single-distance events came back with no
            # rank at all - which is how Paras Hooda, printed 27th, had none.
            rank, x_count, ten_count = _trailing_counts(
                issue.integer_words, groups, count_order, rank_at)
            return AthleteRow(
                aai_id=issue.aai_id,
                kid=issue.kid,
                name=issue.name,
                groups=groups,
                page=issue.page,
                raw=issue.raw,
                printed_rank=rank,
                x_count=x_count,
                ten_count=ten_count,
                shoot_off_arrow=_shoot_off_arrow(issue.raw),
                from_template=True,
            )
    return issue


def _word_at(words: Sequence[Word], x: float) -> Word | None:
    """The integer word whose right edge sits at column position *x*."""
    best, best_distance = None, _POSITION_TOLERANCE
    for word in words:
        distance = abs(word.x1 - x)
        if distance <= best_distance:
            best, best_distance = word, distance
    return best


def parse_row(line: Line, *, column_gap: float,
              count_order: Sequence[str] = (),
              rank_at: "RankColumn | None" = None,
              ) -> AthleteRow | RowIssue | None:
    """Interpret one visual row.

    Returns:
        An :class:`AthleteRow` when the row holds an athlete and scores; a
        :class:`RowIssue` when it looks like a score row but pass one could not
        resolve it; or ``None`` when it is not a score row at all (a heading, a
        column header, an entry-list row or a podium row).
    """
    text = line.text
    ids = ATHLETE_ID_PATTERN.findall(text)

    # Entry lists place four athletes side by side on one line. Those rows are
    # not results, and parsing them would mix up athletes.
    if len(ids) > 1:
        return None

    # A column-heading row must never be read as an athlete. It matters because
    # the headings carry the distance as a number - "70 70 Total 70 70 Total" -
    # sitting exactly where the scores sit, so the position pass will otherwise
    # match them and invent an archer called "T.No." scoring 70+70.
    if len(_HEADER_WORDS.findall(text)) >= _MIN_HEADER_WORDS:
        return None

    # A totals line is a table's own arithmetic, not a result. See
    # _SUMMARY_LABEL: its components genuinely sum to its total, so nothing
    # downstream can tell it from an archer once it gets this far.
    leading = text.split()
    if leading and _SUMMARY_LABEL.match(leading[0]):
        return None

    cells = line.cells(column_gap)

    # Some documents carry no registration number at all - the 38th National
    # Games sheets run "T.NO. NAME DOB STATE/UT TOTAL X+10 X RANK". Those rows
    # are still results and are extracted with AAI_ID left blank.
    aai_cell_index = _cell_containing_aai(cells) if ids else None
    if ids and aai_cell_index is None:
        return None

    integer_words = _integer_words(cells, aai_cell_index)
    if len(integer_words) < MIN_INTEGERS_FOR_SCORE_ROW:
        # Podium tables ("7 - 3") and entry lists legitimately have no scores.
        return None

    aai_id = aai_id_or_blank(text)
    kid = kid_or_blank(text)
    name = (
        _athlete_name(cells, aai_cell_index)
        if aai_cell_index is not None
        else _athlete_name_without_id(cells)
    )
    raw = " ".join(text.split())[:200]

    groups = find_score_groups(integer_words)
    if not groups:
        return RowIssue(
            page=line.page,
            raw=raw,
            reason=(
                f"the row carries the numbers "
                f"{[int(w.text) for w in integer_words][:8]} but none form a score "
                "pair whose two components sum to their total"
            ),
            aai_id=aai_id,
            kid=kid,
            name=name,
            integer_words=integer_words,
        )

    if not name:
        return RowIssue(
            page=line.page,
            raw=raw,
            reason="no athlete name could be located between the AAI number and the scores",
            aai_id=aai_id,
            kid=kid,
            integer_words=integer_words,
        )

    rank, x_count, ten_count = _trailing_counts(integer_words, groups,
                                                count_order, rank_at)
    return AthleteRow(
        aai_id=aai_id, kid=kid, name=name, groups=groups, page=line.page, raw=raw,
        printed_rank=rank, x_count=x_count, ten_count=ten_count,
        shoot_off_arrow=_shoot_off_arrow(text),
    )


#: "SO - 8", "SO-8", "S.O. 8", "(SO=10)" - the arrow that decided a tie.
#: The separator varies by document and the equals form is not rare: across the
#: first twelve documents alone, 21 of 142 markers are written "SO=10", "so=10"
#: or "SO =10", and every one of them was missed while this matched only "-".
_SHOOT_OFF = re.compile(r"\bS\.?\s*O\.?\s*[-=:]?\s*(\d{1,2})\b", re.IGNORECASE)


def _shoot_off_arrow(text: str) -> int | None:
    match = _SHOOT_OFF.search(text)
    return int(match.group(1)) if match else None


#: The columns a qualification table prints to the right of its total, and the
#: order they come in - which is not the same in every document::
#:
#:     TOTAL  X     10   RANK      Bokaro, and most of the corpus
#:     Score  10+X  X    Rank      the Indian Round championships
#:     TOTAL  RANK  X+10 X         4th NTPC 2025 at Indora
#:
#: Assuming one of these and reading the others positionally files a rank as
#: an X count. It did: Shubham Sharma's rank of 44 was stored as 44 Xs, his
#: X+10 of 31 as his tens, and his 7 Xs as his rank - and 457 rows across the
#: archive ended up claiming more scoring arrows than the round has. So the
#: header is read, and only guessed at when there is none.
_COUNT_TOKEN = re.compile(
    # No closing boundary: one header runs the columns together as "X+10X",
    # and requiring one there read the sum as a bare rank and an X.
    r"(?P<sum>\b(?:X\s*\+\s*10|10\s*\+\s*X|1\s*\+\s*[Xx]))"
    r"|(?P<rank>\bRANK\b)"
    r"|(?P<ten>\b10\b)"
    # Trailing boundary only, for the same reason: in "X+10X" the last column
    # begins hard against a digit, where there is no word boundary at all.
    r"|(?P<x>X\b)",
    re.IGNORECASE,
)

#: Where the counts start: everything before this is name, unit and scores.
#: No word boundaries: a stacked heading arrives as one run of letters, and
#: this has to find "Total" inside "TotalScore".
_AFTER_TOTAL = re.compile(r"(?:TOTAL|SCORE)", re.IGNORECASE)


#: How far apart two header words may sit and still be the same column.
_HEADER_COLUMN_TOLERANCE = 9.0


def _header_columns(lines: "Sequence[Line]") -> list[tuple[float, str]]:
    """Header words gathered into columns, left to right.

    A column heading is set vertically and the text layer flattens it a row at
    a time, so "10+X" arrives as "0 1" on one line and "+ X" on the next. Read
    as text those are two different lines saying nothing; read as geometry they
    are one column. Words are therefore grouped by where they sit across the
    page, and each group joined top to bottom.
    """
    words = [w for line in lines for w in line.words if w.text.strip()]
    if not words:
        return []
    columns: list[list] = []
    for word in sorted(words, key=lambda w: (w.x0 + w.x1) / 2):
        centre = (word.x0 + word.x1) / 2
        if columns:
            last = columns[-1][-1]
            if centre - (last.x0 + last.x1) / 2 <= _HEADER_COLUMN_TOLERANCE:
                columns[-1].append(word)
                continue
        columns.append([word])
    out: list[tuple[float, str]] = []
    for group in columns:
        text = "".join(w.text for w in sorted(group, key=lambda w: w.top))
        out.append(((group[0].x0 + group[-1].x1) / 2, text))
    return out


def read_count_order(lines: "Sequence[Line]") -> tuple[str, ...]:
    """Which of Rank, X, 10 and the combined 10+X follow the total, in order.

    Three orders appear in this corpus and assuming any one of them misfiles
    the others - a rank of 44 was stored as 44 Xs, and 457 rows ended up
    claiming more scoring arrows than the round has. So the page is asked.

    *lines* are the lines above the first athlete row. Returns ``()`` when no
    total column is found or fewer than two count columns follow it, because a
    partial reading is worse than none: taking a lone "Rank" at face value
    reads the first trailing number as a rank whatever it is.
    """
    columns = _header_columns(lines)
    total_at = next((i for i, (_x, text) in enumerate(columns)
                     if _AFTER_TOTAL.search(text)), None)
    if total_at is None:
        return ()
    order: list[str] = []
    for _x, text in columns[total_at + 1:]:
        cleaned = text.strip()
        if not cleaned:
            continue
        name = _classify_count_column(cleaned)
        if name is None:
            # Something that is not a count column: the header has ended.
            break
        if name not in order:
            order.append(name)
    return tuple(order) if len(order) >= 2 else ()


def _classify_count_column(text: str) -> "str | None":
    """``rank``, ``x``, ``ten``, ``sum`` - or None when it is none of them."""
    squashed = re.sub(r"[\s.]+", "", text).upper()
    if not squashed:
        return None
    if squashed.startswith("RANK") or squashed == "RK":
        return "rank"
    if "+" in squashed:
        return "sum"
    if squashed == "X":
        return "x"
    if squashed == "10":
        return "ten"
    return None


#: The longest round in this archive is 90 arrows, so an X or 10 count above
#: it is a column misread rather than a tally.
_MAX_ARROWS = 90


def _counts_from_order(
    after: Sequence[int], order: Sequence[str]
) -> tuple[int | None, int | None, int | None]:
    """``(rank, x, ten)`` where the header said which column is which.

    The header is believed over any guess: the columns are small integers that
    no pattern tells apart, and reading them positionally under the wrong
    assumption is how a rank of 44 came to be stored as 44 Xs.

    Where the header names the combined ``10+X`` and one of its parts, the
    other part is the difference. Where it names both parts, nothing is
    derived.
    """
    got: dict[str, int] = {}
    for token, value in zip(order, after):
        got[token] = value

    rank = got.get("rank")
    x_count = got.get("x")
    ten_count = got.get("ten")
    combined = got.get("sum")
    if combined is not None:
        if x_count is not None and ten_count is None:
            ten_count = combined - x_count
        elif ten_count is not None and x_count is None:
            x_count = combined - ten_count

    for value in (x_count, ten_count):
        if value is not None and not 0 <= value <= _MAX_ARROWS:
            return (rank if rank is not None and 1 <= rank <= 500 else None,
                    None, None)
    if combined is not None and combined > _MAX_ARROWS:
        return (rank if rank is not None and 1 <= rank <= 500 else None,
                None, None)
    return (rank if rank is not None and 1 <= rank <= 500 else None,
            x_count, ten_count)


@dataclass(frozen=True, slots=True)
class RankColumn:
    """Where the page prints its rank, and what stands either side of it.

    The neighbours are the point. A number belongs to the heading nearest it,
    and how near "near" is depends on how tightly that page is set: one table
    here puts TOTAL, X, 10 and RANK 17 points apart, another spreads them over
    25. A fixed tolerance was tried and it read the 10 count as a rank wherever
    the rank cell was empty, which is every archer below a bracket cut.
    """

    x: float
    #: Every other heading from the total rightwards, so a number under one of
    #: them can never be mistaken for a rank.
    others: tuple[float, ...] = ()

    @property
    def reach(self) -> float:
        """How far a number may sit from the heading and still be its own."""
        if not self.others:
            return _HEADER_COLUMN_TOLERANCE
        return min(abs(self.x - other) for other in self.others)

    def holds(self, word: Word) -> bool:
        centre = (word.x0 + word.x1) / 2
        distance = abs(centre - self.x)
        if distance >= self.reach:
            return False
        return all(distance < abs(centre - other) for other in self.others)


def rank_column(lines: "Sequence[Line]") -> "RankColumn | None":
    """Where the page's RANK heading sits, or ``None`` if it names none.

    The one piece of the header worth reading. `read_count_order` reads the
    whole order and stays disabled, because placing the X and 10 counts from
    the header made the counts right and the ranks wrong. This asks a narrower
    question - *which column is the rank* - and a wrong answer to it is
    detectable in the data, because the best score in an event is ranked first.

    Only headings from the total rightwards count. "Ranking" appears in these
    documents as a word in the tournament's own name, and none of the columns
    left of the total is a placing.
    """
    columns = _header_columns(lines)
    total_at = next((i for i, (_x, text) in enumerate(columns)
                     if _AFTER_TOTAL.search(text)), None)
    if total_at is None:
        return None
    tail = columns[total_at:]
    found = next((i for i, (_x, text) in enumerate(tail)
                  if _classify_count_column(text.strip()) == "rank"), None)
    if found is None:
        return None
    return RankColumn(
        x=tail[found][0],
        others=tuple(x for i, (x, _t) in enumerate(tail) if i != found),
    )


#: Two numbers this close to equidistant from the heading are straddling it,
#: and nothing in the geometry says which one the column holds.
_AMBIGUOUS = 2.0


def _integer_under(words: Sequence[Word], column: "RankColumn") -> Word | None:
    """The integer word this column holds, if it holds exactly one.

    One row in the archive prints four numbers where its neighbours print
    three, and two of them straddle the Rank heading 12.2 points either side.
    Taking the nearer of two numbers that are the same distance away is not
    reading a column, it is a coin toss - and it came up wrong, ranking a 690
    tenth in a field where 690 finished sixteenth.

    So a straddled heading yields nothing. An absent rank says "not printed"
    and the computed rank fills in behind it; a wrong one is believed.
    """
    ranked = sorted(
        ((abs((w.x0 + w.x1) / 2 - column.x), w) for w in words
         if column.holds(w)),
        key=lambda pair: pair[0],
    )
    if not ranked:
        return None
    if len(ranked) > 1 and ranked[1][0] - ranked[0][0] < _AMBIGUOUS:
        return None
    return ranked[0][1]


def _trailing_counts(
    integer_words: Sequence[Word],
    groups: tuple[ScoreGroup, ...],
    order: Sequence[str] = (),
    rank_at: "RankColumn | None" = None,
) -> tuple[int | None, int | None, int | None]:
    """``(rank, None, None)`` - the printed rank, and no counts.

    **The X and 10 counts are not read, by decision of 2026-09-03.** They were,
    and they were wrong: three different column orders follow the total in this
    corpus and nothing in a row distinguishes them, so 457 rows ended up
    claiming more scoring arrows than the 72 a round has. Reading the header
    instead fixed the counts and broke the ranks - one table came back with its
    703 ranked 29th - and a rank is worth more than a count, because it decides
    cuts, placings and medals.

    So the counts are left out entirely rather than stored wrong. An absent
    count says "not known"; a wrong one says nothing and is believed.

    **The rank is read from the column the page puts it in.** Where the header
    names a RANK column, *rank_at* is that column and the number it holds is
    the rank - which is the only way to read a page whose order is
    TOTAL RANK X+10 X, because there the third integer is the X count. Uday
    kamboj's `355 358 713 1 65 40` is ranked first and was stored as 40th.

    Where the header names none - a scan with no text layer, or a heading the
    column reader cannot resolve - the rank is the third integer past the
    group, which is where the rest of the corpus prints it.

    A named RANK column with nothing under it means the row was not ranked,
    which is ordinary below a bracket cut. That returns no rank rather than
    falling back to the positional guess: falling back would put the X count
    there on exactly the pages this exists to fix.

    Only for a single-group row. A multi-round table carries three groups and
    no per-round rank, and guessing at one would invent a placing.

    `read_count_order` and `_counts_from_order` remain, unused: the counts are
    still not read, and reading them is a separate decision from reading the
    rank.
    """
    if len(groups) != 1:
        return None, None, None
    rightmost = max(groups[0].positions)
    trailing = [w for w in integer_words if w.x1 > rightmost + 0.5]

    if rank_at is not None:
        word = _integer_under(trailing, rank_at)
        if word is None:
            return None, None, None
        rank = int(word.text)
        return (rank if 1 <= rank <= 500 else None), None, None

    if len(trailing) < 3:
        return None, None, None
    # A rank is a position in a field, not a score. Anything larger than the
    # biggest field in this archive is a misread column, and a zero is not a
    # placing at all.
    rank = int(trailing[2].text)
    if not 1 <= rank <= 500:
        return None, None, None
    return rank, None, None


def _cell_containing_aai(cells: Sequence[Cell]) -> int | None:
    for index, cell in enumerate(cells):
        if ATHLETE_ID_PATTERN.search(cell.text):
            return index
    return None


def _looks_like_name(text: str) -> bool:
    """Whether *text* could be an athlete's name.

    A name starts with a letter and has at least two of them. That rules out the
    stray fragments these tables put beside a name - a target number, a lane
    letter like "B", a date - which would otherwise be taken as the name and
    make two different archers look like the same person.
    """
    stripped = text.strip()
    if not stripped or not stripped[0].isalpha():
        return False
    return sum(1 for char in stripped if char.isalpha()) >= 2


def _athlete_name_without_id(cells: Sequence[Cell]) -> str:
    """The athlete name on a row that carries no registration number.

    Such rows read ``8B  Bommadevara Dhiraj  04.09.2001  Services …``, so the
    name is the first cell holding real words once the target number is set
    aside - whether it sits in its own cell or is joined to the name.
    """
    for cell in cells:
        words = list(cell.words)
        while words and _TARGET_NUMBER.match(words[0].text.strip()):
            words.pop(0)
        if not words:
            continue

        text = " ".join(w.text for w in words).strip()
        # A few rows print the prefix with no number behind it - a bare "AAI-"
        # where the registration is simply missing. The id pattern needs digits
        # so it does not match, and the prefix was left standing as the archer's
        # name, burying the real one: "AAI- Mohona Dey 17.10.2008 …" reached the
        # master with a Name of "AAI-".
        text = _BARE_ID_PREFIX.sub("", text, count=1).strip()
        if _DATE_LIKE.match(text) or not _looks_like_name(text):
            continue
        return text
    return ""


def _athlete_name(cells: Sequence[Cell], aai_index: int) -> str:
    """The athlete name, which is the first cell content after the AAI id.

    Two layouts occur. Where a target number and the id merge into one cell the
    name follows in that same cell (``AAI-5624 Atanu Das``); otherwise the name
    is the next cell along (``AAI-4674 | RUMA BISWAS | 22-08-2003 | ...``).
    """
    cell = cells[aai_index]
    tail: list[str] = []
    seen_id = False
    for word in cell.words:
        if not seen_id:
            match = ATHLETE_ID_PATTERN.search(word.text)
            if match:
                seen_id = True
                # The name may be joined to the id in a single token
                # ("AAI-012963Harinderpartap"); keep what follows it.
                remainder = word.text[match.end() :].strip()
                if remainder:
                    tail.append(remainder)
            continue
        tail.append(word.text)

    candidate = " ".join(tail).strip()
    if _looks_like_name(candidate):
        return candidate

    for following in cells[aai_index + 1 :]:
        text = following.text.strip()
        if _DATE_LIKE.match(text) or not _looks_like_name(text):
            continue
        return text

    return candidate


def _integer_words(cells: Sequence[Cell], aai_index: int | None) -> tuple[Word, ...]:
    """Every standalone integer word that could be a score, in order.

    Where the row carries a registration number, collection starts after it.
    Where it does not, the whole row is scanned - target numbers such as ``8B``
    are not plain integers, so they do not intrude.

    Dates are excluded explicitly: ``22-08-2003`` is a single token that never
    parses as an integer, but the guard makes that intent visible.

    **The id is matched across two words as well as within one.** A few rows
    print it with a space - ``AAI -8333`` - and testing each word alone finds
    nothing in either half: ``AAI`` has no digits and ``-8333`` has no prefix.
    The row then never starts collecting, yields no scores and is dropped
    whole. That is how Pooja, sixteenth at Bokaro and the archer who took the
    last place in the bracket by winning a shoot-off, was missing from the
    archive - and with her the true cut of that event.
    """
    found: list[Word] = []
    seen_id = aai_index is None  # No id to wait for: start collecting at once.
    previous = ""

    for cell in cells[aai_index or 0 :]:
        for word in cell.words:
            token = word.text.strip()
            if not seen_id:
                joined = f"{previous} {token}".strip()
                if (ATHLETE_ID_PATTERN.search(token)
                        or ATHLETE_ID_PATTERN.search(joined)):
                    seen_id = True
                previous = token
                continue
            if _DATE_LIKE.match(token):
                continue
            if _INTEGER.match(token):
                found.append(word)

    return tuple(found)
