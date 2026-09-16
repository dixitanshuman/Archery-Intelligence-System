"""Turning one bracket page into matches.

The page has already been split into columns by :mod:`.columns`. What remains is
to work out, within each column, which lines are archers, which are match
numbers, and which two archers met.

Four things make that harder than it looks, and each has a named step below.

**A name and a unit have the same shape.** Nothing about "Haryana" says it is
not an archer, and both are simply letters in a cell. They are told apart by
what surrounds them: inside one entry the order is always *numbers, name, unit,
score*, so the first block of letters is the name, the second is the unit, and a
third block of letters - or any block of letters that follows a number - is the
next column's archer (:func:`_split_line`).

**An entry can span three lines.** A long name wraps, and the unit and score
stay on the middle line, so ``KODANDAPANI`` / ``22 Andhra Pradesh 13`` /
``THARUNEESH JATHYA`` is one archer. Fragments are clustered vertically inside
their column before anything is read from them (:func:`_cluster`).

**Match numbers are printed in two different places.** The layouts that number
matches ``M#7`` put that beside the round label, to the right of the names; the
layouts that print a bare target number put it in a narrow gutter to the left of
them. Each is assigned to its column by the rule that fits it
(:func:`_assign_markers`).

**The winner is printed twice.** Whoever wins is re-printed in the next column
as a competitor in the next round, level with the two archers who met. That
repetition is the most reliable statement of the result these documents make -
better than comparing the scores, because it survives a missing score, an
archer who did not start, and a shoot-off. It is used first, and the scores are
then checked against it (:func:`_decide_winner`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Final, Iterable, Sequence

from extractors.archery.elimination.columns import (
    Band,
    PageSection,
    band_for_point,
    band_for_span,
)
from extractors.archery.elimination.rounds import Round, parse_round_label
from extractors.archery.elimination.tokens import (
    MAX_CUMULATIVE_SCORE,
    MAX_SET_POINTS,
    MIN_CUMULATIVE_SCORE,
    STATUS_BROKEN,
    STATUS_BYE,
    STATUS_DNS,
    Score,
    as_target_label,
    is_bye_text,
    is_heading_cell,
    is_integer,
    is_official_line,
    looks_like_corrupted_marker,
    looks_like_name,
    parse_match_marker,
    parse_placing,
    parse_score,
    split_leading_score,
    split_leading_seed,
    split_trailing_score,
    split_trailing_placing,
    strip_loser_prefix,
)
from extractors.archery.headings import is_shorthand_category, looks_like_heading
from extractors.archery.layout import (
    AAI_PATTERN,
    Cell,
    Line,
    ANCHOR_TOLERANCE,
    aai_id_or_blank,
    column_anchors,
    on_anchor,
)
from utils.names import name_tokens, same_person

__all__ = [
    "Entry",
    "Marker",
    "Placing",
    "Match",
    "BracketPage",
    "read_section",
    "WINNER_ADVANCED",
    "WINNER_STAR",
    "WINNER_SHOOT_OFF",
    "WINNER_SCORE",
    "WINNER_BYE",
    "WINNER_WALKOVER",
    "WINNER_SET_POINTS",
    "WINNER_PLACED",
]

# -- how the winner of a match was established ------------------------------

WINNER_ADVANCED: Final[str] = "advanced"
WINNER_STAR: Final[str] = "starred"
WINNER_SHOOT_OFF: Final[str] = "shoot-off"
WINNER_SCORE: Final[str] = "score"
WINNER_BYE: Final[str] = "bye"
WINNER_WALKOVER: Final[str] = "walkover"
#: One archer's set points were read and the other's were not, and the number
#: that was read settles it: a set match is won at six, so one to five is a
#: loser's total and six or seven a winner's.
WINNER_SET_POINTS: Final[str] = "set points"
#: A placement match with one score read, settled by the finishing places the
#: page prints beside it - see :func:`records._settle_from_placings`.
WINNER_PLACED: Final[str] = "placed"

#: What a set match is won at. The one-arrow shoot-off that breaks a 5-5
#: finishes 6-5, so a winner's total is never below this.
_SET_POINTS_TO_WIN: Final[int] = 6

# -- measured thresholds ----------------------------------------------------

#: Start a new fragment before a name this far from the cell on its left, even
#: when nothing else suggests a break. A column's own seed sits 26pt from its
#: name at the widest measured; the jump between columns is 100pt and up.
_GAP_BEFORE_NAME: Final[float] = 34.0


#: A run of bare integers this close to a following name belongs to that name,
#: not to the entry on its left. Measured: a target number sits 8pt from the
#: name it labels, while the previous column's score sits 30pt away.
_PULL_BACK_GAP: Final[float] = 22.0

#: Lines this close together inside one column are one wrapped entry. Measured
#: across every layout in this corpus: wrapped lines are 3.1-5.7pt apart and
#: separate entries are 9.6pt apart at the tightest.
_WRAP_GAP: Final[float] = 7.5

#: The same, for a line holding a single run of letters and nothing else. That
#: is the shape of a wrapped tail - "Uttar" / "Pradesh", "NARNAWARE" - and a
#: real entry never looks like it: every one carries a seed, a target or a
#: score somewhere. Two blocks of letters do not qualify either, because a name
#: and a unit together are an entry in the layouts that print no scores.
_TAIL_WRAP_GAP: Final[float] = 10.5


#: How far outside a pair's own lines the next column's winner may sit. The
#: winner is drawn level with one of the two, so this only absorbs rounding.
_ADVANCE_TOLERANCE: Final[float] = 3.0

#: A name set with a space between every letter, which one document does:
#: ``T h i r u m uru Ganesh Mani``. Three or more single letters in a row is
#: not something a real name does, so the run is closed up.
_SPACED_LETTERS: Final[re.Pattern[str]] = re.compile(r"\b(?:[A-Za-z]\s+){2,}[A-Za-z]\b")

#: A word broken by a single space in the middle, which the same documents do:
#: ``Madhura Shailendra D hamangaonkar``, ``Thirumuru Ganesh ManiR atnam``,
#: ``MadhuravarshiniM uruganantham``. The break leaves a capital stranded on
#: one side of the space and a lower-case run on the other, which is what tells
#: it apart from an initial - an initial is followed by another capital
#: (``T Chikitha``, ``B GOPICHANDU``) and is left alone.
#:
#: Two forms, and they are repaired differently because the space is in a
#: different place relative to the word it broke:
#:
#: *A lone capital* is the head of the word that follows it, so the space is
#: closed: ``D hamangaonkar`` is ``Dhamangaonkar``.
#:
#: *A capital ending a longer word* is the head of the **next** word, which
#: has lost it, so the space moves left rather than closing:
#: ``MadhuravarshiniM uruganantham`` is ``Madhuravarshini Muruganantham`` and
#: ``ManiR atnam`` is ``Mani Ratnam``. Closing that space instead would make
#: one word of two and the archer would still match nothing.
#:
#: Both require the next word to open in lower case, which is what tells a
#: break apart from an initial - an initial is followed by a capital
#: (``T Chikitha``) and is left alone.
_LONE_CAPITAL: Final[re.Pattern[str]] = re.compile(r"\b([A-Z])\s+(?=[a-z])")
_TRAILING_CAPITAL: Final[re.Pattern[str]] = re.compile(r"(?<=[a-z])([A-Z])\s+(?=[a-z])")


@dataclass(frozen=True, slots=True)
class Marker:
    """A match or target number printed beside a match."""

    top: float
    number: int
    #: True when printed as ``M#n``. Those sit to the right of the names;
    #: bare target numbers sit to their left, and the two are placed into
    #: columns by different rules.
    explicit: bool
    centre: float
    band: int = -1


@dataclass(slots=True)
class Entry:
    """One archer's line in one column of the bracket."""

    band: int
    top: float
    bottom: float
    page: int
    name: str = ""
    unit: str = ""
    aai_id: str = ""
    seed: int | None = None
    target: int | None = None
    score: Score | None = None
    #: Set on the classification bracket, where entrants are identified by the
    #: match they lost rather than by a seed.
    loser_of: int | None = None
    name_x0: float = 0.0
    raw: str = ""
    #: On a "Rank Score" layout, a single trailing number that is either the
    #: rank alone or the rank and score set with no gap between them. Which it
    #: is cannot be told from the entry by itself, so the text is kept here and
    #: settled by :func:`unglue_rank_and_score` once the page has been read.
    pending_rank_score: str = ""

    @property
    def is_bye(self) -> bool:
        return is_bye_text(self.name) or (
            self.score is not None and self.score.status == STATUS_BYE
        )

    @property
    def did_not_start(self) -> bool:
        return self.score is not None and self.score.status == STATUS_DNS

    @property
    def is_broken(self) -> bool:
        """Whether the source printed a formula error where a value belongs."""
        return self.score is not None and self.score.status == STATUS_BROKEN

    @property
    def is_athlete(self) -> bool:
        """Whether this entry names a real person."""
        return bool(self.name) and not self.is_bye


@dataclass(frozen=True, slots=True)
class Placing:
    """A final position printed in the ranking column."""

    position: int
    name: str
    aai_id: str
    page: int


@dataclass(slots=True)
class Match:
    """Two archers, their scores, and who won."""

    page: int
    band: int
    round: Round
    a: Entry
    b: Entry
    marker: Marker | None = None
    winner: Entry | None = None
    winner_source: str = ""
    #: True when both entrants arrived here by losing an earlier match, which
    #: is what the classification (placing) bracket is.
    classification: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def loser(self) -> Entry | None:
        if self.winner is None:
            return None
        return self.b if self.winner is self.a else self.a

    @property
    def went_to_shoot_off(self) -> bool:
        return any(
            entry.score is not None and entry.score.went_to_shoot_off
            for entry in (self.a, self.b)
        )

    @property
    def is_bye(self) -> bool:
        return self.a.is_bye or self.b.is_bye

    @property
    def is_walkover(self) -> bool:
        return not self.is_bye and (self.a.did_not_start or self.b.did_not_start)

    def key(self) -> tuple[str, str, str]:
        """Identity of the match within a category, for de-duplication.

        A bracket sheet reprints the column that fed it, so the same match can
        be read twice. The two names and the round identify it; the names are
        ordered so that reading them either way round gives the same key.
        """
        names = tuple(sorted((self.a.name.casefold(), self.b.name.casefold())))
        return (self.round.code, names[0], names[1])


@dataclass(slots=True)
class BracketPage:
    """Everything read from one bracket section of one page."""

    page: int
    header_text: str
    bands: tuple[Band, ...]
    matches: list[Match] = field(default_factory=list)
    placings: list[Placing] = field(default_factory=list)
    #: Columns whose entries could not be paired, with the reason. These are
    #: what a page-level question is raised about.
    problems: list[str] = field(default_factory=list)
    entry_count: int = 0


# ---------------------------------------------------------------------------
# Step 1 - split each line into per-column fragments
# ---------------------------------------------------------------------------

_KIND_NUMBER: Final[str] = "number"
_KIND_SCORE: Final[str] = "score"
_KIND_TEXT: Final[str] = "text"
_KIND_PLACING: Final[str] = "placing"
#: A target written as ``T-5`` rather than as a bare number. Kept apart from an
#: ordinary number because it says outright what it is, which settles the one
#: ambiguity a leading number otherwise has.
_KIND_TARGET: Final[str] = "target"


@dataclass(frozen=True, slots=True)
class _Token:
    """One meaningful piece of a line, with where it sits on the page.

    Splitting happens at this level rather than at the cell level because cells
    routinely carry two values with no gap wide enough to separate them:
    ``9 Kumud Saini`` is one column's target number and the *next* column's
    archer, ``10 BYE`` is a target number and an absent opponent, and
    ``8 5(9)`` is a rank and a score. Reading a cell as a unit would keep those
    together and file half of them under the wrong round.
    """

    kind: str
    text: str
    x0: float
    x1: float
    top: float


def _strip_prefix_words(cell: Cell) -> tuple[list[tuple[str, float, float, float]], int | None]:
    """Drop a ``Loser of M#n`` label from the front of a cell's words.

    The label runs into the archer's name with no space in most layouts
    (``Loser of M#5Ujjwal Dhama``) and stands alone in others (``Loser of M# 9``
    in its own column). Both are handled by measuring how much of the joined
    text the label consumed and dropping exactly those words - the one it cuts
    into keeps whatever is left of it, at its own position.
    """
    body, loser_of = strip_loser_prefix(cell.text)
    # Keyed on whether a label was stripped, not on whether it carried a
    # readable number: a scan gives ``Loser of M#s``, which is still a label
    # and still has to come off. Returning early on a missing number left it
    # in place, and "Loser of M#s" went into the data as an archer.
    if body == cell.text:
        return [(w.text, w.x0, w.x1, w.top) for w in cell.words], None

    consumed = len(cell.text) - len(body)
    kept: list[tuple[str, float, float, float]] = []
    position = 0
    for word in cell.words:
        end = position + len(word.text)
        if end > consumed:
            text = word.text[max(consumed - position, 0) :]
            if text:
                kept.append((text, word.x0, word.x1, word.top))
        position = end + 1  # the space that joined it to the next word
    return kept, loser_of


def _unglue_scores(
    words: Sequence[tuple[str, float, float, float]],
) -> list[tuple[str, float, float, float]]:
    """Separate a score printed hard against the name beside it.

    ``146(10)Purva`` arrives as one word, and its two halves belong to
    different columns - the score to the round just shot, the name to the round
    it feeds. ``Dhamangaonkar149`` is the same defect the other way round, and
    costs the archer both their identifier and their score at once.

    The split point is placed across the word's width in proportion to its
    characters, which is close enough for a column decision.
    """
    split: list[tuple[str, float, float, float]] = []
    for text, x0, x1, top in words:
        score, rest = split_leading_score(text)
        if score and rest:
            boundary = x0 + (x1 - x0) * len(score) / len(text)
            split.append((score, x0, boundary, top))
            split.append((rest, boundary, x1, top))
            continue
        seed, named = split_leading_seed(text)
        if seed and named:
            boundary = x0 + (x1 - x0) * len(seed) / len(text)
            split.append((seed, x0, boundary, top))
            split.append((named, boundary, x1, top))
            continue
        word, ordinal = split_trailing_placing(text)
        if ordinal and word:
            boundary = x0 + (x1 - x0) * len(word) / len(text)
            split.append((word, x0, boundary, top))
            split.append((ordinal, boundary, x1, top))
            continue
        name, trailing = split_trailing_score(text)
        if trailing and name:
            boundary = x0 + (x1 - x0) * len(name) / len(text)
            split.append((name, x0, boundary, top))
            split.append((trailing, boundary, x1, top))
            continue
        split.append((text, x0, x1, top))
    return split


def _tokenise(cell: Cell) -> tuple[list[_Token], int | None]:
    """Break one cell into numbers, scores and runs of letters."""
    words, loser_of = _strip_prefix_words(cell)

    tokens: list[_Token] = []
    run: list[tuple[str, float, float, float]] = []

    def flush() -> None:
        if run:
            tokens.append(
                _Token(
                    _KIND_TEXT,
                    " ".join(w[0] for w in run),
                    run[0][1],
                    run[-1][2],
                    run[0][3],
                )
            )
            run.clear()

    for text, x0, x1, top in _unglue_scores(words):
        if parse_placing(text):
            flush()
            tokens.append(_Token(_KIND_PLACING, text, x0, x1, top))
        elif (target := as_target_label(text)) is not None:
            flush()
            tokens.append(_Token(_KIND_TARGET, str(target), x0, x1, top))
        elif is_integer(text):
            flush()
            tokens.append(_Token(_KIND_NUMBER, text, x0, x1, top))
        elif is_bye_text(text):
            run.append((text, x0, x1, top))
        elif parse_score(text) is not None:
            flush()
            tokens.append(_Token(_KIND_SCORE, text, x0, x1, top))
        else:
            run.append((text, x0, x1, top))
    flush()
    return tokens, loser_of


@dataclass(slots=True)
class _Fragment:
    """A run of tokens on one line that belong to one column."""

    top: float
    tokens: list[_Token] = field(default_factory=list)
    loser_of: int | None = None
    #: Filled in once the fragment has been placed in a column.
    band: int = -1
    #: True when nothing follows this fragment on its line, which is what makes
    #: its last value safe to read as that column's score.
    ends_line: bool = False

    @property
    def x0(self) -> float:
        return min(token.x0 for token in self.tokens)

    @property
    def x1(self) -> float:
        return max(token.x1 for token in self.tokens)

    @property
    def text_count(self) -> int:
        return sum(1 for token in self.tokens if token.kind == _KIND_TEXT)

    @property
    def has_placing(self) -> bool:
        return any(token.kind == _KIND_PLACING for token in self.tokens)

    @property
    def text(self) -> str:
        return " ".join(token.text for token in self.tokens)

    def name_x0(self) -> float:
        """Where this fragment's first block of letters starts."""
        return next(
            (token.x0 for token in self.tokens if token.kind == _KIND_TEXT), self.x0
        )


def _crosses_column(
    fragment: _Fragment, token: _Token, bands: Sequence[Band]
) -> bool:
    """Whether *token* is drawn beyond the column *fragment* belongs to.

    A number can be this entry's score or the next column's rank, and the two
    can be over a hundred points apart on the page in either case - a wide
    layout puts an archer's own score far to the right of its name. What
    separates them is the round label: labels are printed over their columns,
    so a value at or past the *next* label is in the next column, whatever the
    distance.

    The fragment's own column is decided by the same rule that will place it
    later, rather than by where it happens to have reached: a short name in a
    wide column stops before its own label, and reading that as "still in the
    previous column" cuts the entry off from its score.
    """
    if not bands:
        return False
    own = band_for_span(fragment.x0, fragment.x1, bands)
    if own is None:
        return False
    following = [band.centre for band in bands if band.centre > own.centre]
    return bool(following) and token.x0 >= following[0]


def _split_line(
    line: Line, bands: Sequence[Band] = (), anchors: Sequence[float] = ()
) -> tuple[list[_Fragment], list[Marker]]:
    """Split one line into column fragments, lifting out explicit match markers.

    ``M#`` markers are removed first because they are printed inside the column
    they label rather than beside it; leaving them in place would glue one
    column's marker to the next column's entry.

    *anchors* carry the page's own column positions so that a name reaching
    close to the unit beside it is still cut from it - see
    :meth:`Line.cells`.
    """
    markers: list[Marker] = []
    stream: list[tuple[_Token, int | None]] = []
    for cell in line.cells(anchors=anchors):
        # A label the source spreadsheet turned into a date is still a label.
        # Its number is unrecoverable - every small serial renders the same -
        # so it is dropped rather than recorded, and the numbering plan fills
        # the gap from the match's position. Left in, it reads as a name.
        if looks_like_corrupted_marker(cell.text):
            continue
        number = parse_match_marker(cell.text)
        if number is not None:
            markers.append(
                Marker(
                    top=line.top,
                    number=number,
                    explicit=True,
                    centre=(cell.x0 + cell.x1) / 2,
                )
            )
            continue
        tokens, loser_of = _tokenise(cell)
        for index, token in enumerate(tokens):
            stream.append((token, loser_of if index == 0 else None))

    fragments: list[_Fragment] = []
    previous: _Token | None = None
    for position, (token, loser_of) in enumerate(stream):
        following = stream[position + 1][0] if position + 1 < len(stream) else None
        if not fragments:
            new = True
        elif _crosses_column(fragments[-1], token, bands):
            new = True
        elif token.kind != _KIND_TEXT:
            # A number this far from what precedes it, with no name yet in the
            # fragment, is the next column's - the fragment so far is the
            # previous column's match number standing on its own.
            new = not fragments[-1].text_count and (
                token.x0 - fragments[-1].x1 >= _GAP_BEFORE_NAME
            )
            # Or the fragment is already a whole entry - a name, a unit and a
            # score - and this number is followed by letters. Then it is the
            # next archer's seed and they are both on this line, which is how
            # two rows of a bracket arrive as one when their tops coincide.
            #
            # The score has to be there already. Without that test a name and a
            # unit alone were enough, so the entry's own score was handed to the
            # next column the moment a name followed it on the line - which is
            # every line of a bracket, the columns being drawn side by side.
            new = new or (
                fragments[-1].text_count >= 2
                and fragments[-1].tokens[-1].kind in (_KIND_NUMBER, _KIND_SCORE)
                and following is not None
                and following.kind == _KIND_TEXT
            )
            # Or it is a finishing position printed a column away from an entry
            # that is already whole - a name, a unit and a score. Then it is the
            # ranking drawn beside the bracket rather than this archer's own
            # placing, and absorbing it loses a real competitor: a placing
            # inside an entry marks it as a ranking row and drops it, leaving
            # that archer's round with an odd number and no matches at all.
            #
            # Wholeness is what makes this safe to act on. A ranking row proper
            # is a name and an ordinal with no unit and no score between them,
            # so it fails this test, stays in one piece, and is still dropped -
            # which is the right answer for it.
            new = new or (
                token.kind == _KIND_PLACING
                and token.x0 - fragments[-1].x1 >= _GAP_BEFORE_NAME
                and fragments[-1].text_count >= 2
                and fragments[-1].tokens[-1].kind in (_KIND_NUMBER, _KIND_SCORE)
            )
        elif fragments[-1].text_count:
            # Distance cannot decide this: a column's own unit sits 56pt from
            # its name in the widest layout here, further than the 31pt between
            # two adjacent columns in the narrowest. Only the order tells them
            # apart.
            new = (
                # A third block of letters cannot belong to one entry: the
                # first is the name and the second is the unit.
                fragments[-1].text_count >= 2
                # Letters after a number start the next column - within an
                # entry no unit ever follows a number.
                or (previous is not None and previous.kind != _KIND_TEXT)
            )
        else:
            # Nothing but numbers so far. Those are this name's seed and target
            # unless they are a whole column away, in which case they are the
            # previous column's match number and the name starts afresh.
            gap = token.x0 - fragments[-1].x1
            new = gap >= _GAP_BEFORE_NAME

        if new:
            fragments.append(_Fragment(top=line.top))

        fragments[-1].tokens.append(token)
        if loser_of is not None:
            fragments[-1].loser_of = loser_of
        previous = token

    return [f for f in fragments if f.tokens], markers


def _pull_back(fragments: Sequence[_Fragment], score_columns: dict[int, float]) -> None:
    """Move a target number off one column's entry onto the next column's.

    A bracket prints ``… DEEPSHIKHA Haryana 141 | 9 Purvasha Shende 134``: the
    ``141`` is one archer's score and the ``9`` is the target number of the
    match the next archer shot. Both sit between the two names, so which one
    belongs where cannot be settled from that line alone.

    It is settled from the column instead. Every entry in a column puts its
    score at the same horizontal position, so a number standing in that
    position is a score and stays; a number standing anywhere else so close to
    the following name belongs to that name. Documents that print no target
    numbers at all simply never move anything, which is the right answer for
    them.
    """
    for previous, following in zip(fragments, fragments[1:]):
        if not previous.tokens or not following.tokens:
            continue
        if following.tokens[0].kind != _KIND_TEXT:
            continue
        candidate = previous.tokens[-1]
        if candidate.kind != _KIND_NUMBER:
            continue
        if following.tokens[0].x0 - candidate.x1 > _PULL_BACK_GAP:
            continue
        column = score_columns.get(previous.band)
        if column is not None and abs(candidate.x0 - column) <= _COLUMN_TOLERANCE:
            continue
        previous.tokens.pop()
        following.tokens.insert(0, candidate)


#: How far a value may sit from its column's usual position and still be taken
#: as being in it. Columns are rendered to the same x within a point or two;
#: four absorbs that without reaching the next column.
_COLUMN_TOLERANCE: Final[float] = 4.0


def _score_columns(
    per_band: dict[int, list[_Fragment]]
) -> dict[int, float]:
    """Where each column prints its scores.

    Read from the entries that end their line, because those cannot have had a
    following column's number mistaken for their score - there is no following
    column on that line.
    """
    columns: dict[int, float] = {}
    for band, fragments in per_band.items():
        numeric = [
            fragment
            for fragment in fragments
            if fragment.tokens and fragment.tokens[-1].kind in {_KIND_NUMBER, _KIND_SCORE}
        ]
        # Line-ending entries are the safest sample, but a column drawn beside
        # a taller one may have none - every one of its lines carries a
        # neighbour too. Falling back to all of its entries still finds the
        # column, because the number that does not belong there is the
        # exception rather than the rule.
        preferred = [f for f in numeric if f.ends_line] or numeric
        positions = sorted(fragment.tokens[-1].x0 for fragment in preferred)
        if positions:
            columns[band] = positions[len(positions) // 2]
    return columns


# ---------------------------------------------------------------------------
# Step 2 - cluster fragments into entries within a column
# ---------------------------------------------------------------------------


def _cluster(fragments: Sequence[_Fragment]) -> list[list[_Fragment]]:
    """Group a column's fragments into entries, joining wrapped lines."""
    ordered = sorted(fragments, key=lambda f: f.top)
    clusters: list[list[_Fragment]] = []
    for fragment in ordered:
        if not clusters:
            clusters.append([fragment])
            continue
        limit = _TAIL_WRAP_GAP if _is_wrapped_tail(fragment) else _WRAP_GAP
        if fragment.top - clusters[-1][-1].top <= limit and not _starts_an_entry(
            fragment, clusters[-1]
        ):
            clusters[-1].append(fragment)
        else:
            clusters.append([fragment])
    return clusters


def _starts_an_entry(fragment: _Fragment, above: Sequence[_Fragment]) -> bool:
    """Whether *fragment* opens a new archer rather than continuing *above*.

    A seed leads an entry and never a continuation of one, so a fragment that
    opens with a number belongs to the next archer - *provided the one above is
    already whole*. That proviso is what keeps a genuinely wrapped entry
    together: ``KODANDAPANI`` / ``22 Andhra Pradesh 13`` / ``THARUNEESH
    JATHYA`` is one archer whose middle line does start with a number, but the
    line above it is a bare name with no unit, so nothing is complete yet.

    Without this a page whose lines are tightly spaced - the scanned document
    in this corpus, whose rows sit 7pt apart where the rest use 10 - joins two
    archers into one and halves the column.

    Two archers *do* sometimes arrive as one entry on the scanned document in
    this corpus, where a lost score leaves a name and a unit sitting under
    another name and unit. Two attempts to catch that here were both measured
    worse than leaving it: counting blocks of letters cost the university games
    32 matches, because a long unit wraps as two blocks of its own, and adding
    "and starts at the same left edge" still split genuine wrapped entries. The
    pages it affects are reported instead, which loses their column rather than
    inventing archers across the rest of the corpus.
    """
    if not fragment.tokens or fragment.tokens[0].kind != _KIND_NUMBER:
        return False
    texts = sum(
        1
        for above_fragment in above
        for token in above_fragment.tokens
        if token.kind == _KIND_TEXT
    )
    # Two blocks of letters is the whole test, and deliberately so. Requiring a
    # number with them - to catch the layout that wraps a long name across two
    # lines, leaving "Vaidehi Hirachandra" and a truncated "Maharashtr" on the
    # first - was measured at 24 matches lost on the tightly-spaced scan this
    # rule exists to protect, against 12 gained on the wrapping one.
    return texts >= 2


def _is_stranded_word(cluster: Sequence[_Fragment]) -> bool:
    """Whether a whole entry is nothing but one word that lost its way.

    Every archer in this corpus carries a number somewhere - a seed, a target
    or a score - so an entry made of a single run of letters and no number at
    all is not one. What it is, on the pages where this happens, is half of a
    unit that wrapped and then failed to rejoin its own entry: ``Jammu &
    Kashmir`` leaves ``Kashmir`` behind, ``Uttar Pradesh`` leaves ``Pradesh``.

    Those normally join the entry above them, and the wrap gap is what decides
    it; where the gap is a fraction too wide - 7.9pt against a limit of 7.5 -
    the word stands alone and is counted as a competitor, and its column then
    holds an odd number of archers and yields no matches at all.

    Rather than widen the gap, which merges real archers on the tightly-spaced
    scans, the leftover is recognised for what it is and dropped. Nothing is
    lost by it: the entry it belongs to has already been read, with its name
    and its score, and only part of the unit is missing.

    One *word*, not one run of letters. A scanned page also produces entries
    whose name and unit have run together into a single token - ``BHAGORA
    BHARGAVI VARGISHKU|Gujarat``, joined by a stray rule from the table - and
    those are whole archers with a name to identify them. The half of a unit
    left over from a wrap never is: it is one word.
    """
    if len(cluster) != 1:
        return False
    tokens = cluster[0].tokens
    if len(tokens) != 1 or tokens[0].kind != _KIND_TEXT:
        return False
    text = tokens[0].text.strip()
    # The *head* of a wrapped unit, not the tail. "Jammu & Kashmir" breaks
    # after the ampersand, and "Jammu &" is two words so the one-word test
    # below never caught it - it became an archer, and took the semi-final
    # place of the opponent it displaced. Nothing ends a name with "&".
    if text.endswith("&"):
        return True
    return len(text.split()) == 1


def _is_wrapped_tail(fragment: _Fragment) -> bool:
    """Whether *fragment* can only be the rest of the entry above it.

    One run of letters and nothing else. Every entry in this corpus carries a
    number somewhere - a seed, a target or a score - so a line without one is
    the tail of the entry above rather than a new archer.

    """
    return bool(fragment.tokens) and all(
        token.kind == _KIND_TEXT for token in fragment.tokens
    )


def _repair(name: str) -> str:
    """Close up a name the text layer broke apart.

    Two kinds of break, both from the same handful of documents: letters set
    with a space between every one of them, and a word split once in the
    middle. Left as they are the name matches no archer, so it takes no
    identifier and its matches cannot be joined to anybody's record.

    >>> _repair("Madhura Shailendra D hamangaonkar")
    'Madhura Shailendra Dhamangaonkar'
    >>> _repair("MadhuravarshiniM uruganantham")
    'Madhuravarshini Muruganantham'
    >>> _repair("Thirumuru Ganesh ManiR atnam")
    'Thirumuru Ganesh Mani Ratnam'
    >>> _repair("T Chikitha")
    'T Chikitha'
    >>> _repair("SHWETA SINGH haryana")
    'SHWETA SINGH haryana'
    """
    closed = _SPACED_LETTERS.sub(lambda m: m.group(0).replace(" ", ""), name)
    # A capital that ends a longer word belongs to the next word, so the space
    # moves in front of it; a lone capital heads the word after it, so the
    # space closes. Order matters: the first rule would otherwise see the
    # capital it just moved as a lone one.
    moved = _TRAILING_CAPITAL.sub(lambda m: " " + m.group(1), closed)
    return _LONE_CAPITAL.sub(lambda m: m.group(1), moved).strip()


#: Tokens closer than this horizontally are the same block of an entry, which
#: is how the two halves of a wrapped name are recognised as one name. It is
#: the cell-splitting gap: anything wider was already a separate cell.
_BLOCK_GAP: Final[float] = 8.0


def _blocks(
    tokens: Sequence[_Token], anchors: Sequence[float] = ()
) -> list[_Token]:
    """Merge a clustered entry's tokens into left-to-right blocks.

    A wrapped entry has its name on two lines and its unit on the middle one,
    so reading the tokens in line order gives ``Vaidehi Hirachandra`` /
    ``Maharashtra`` / ``Jadhav`` and makes the unit part of the name. Grouping
    by column first and reading each column top to bottom gives the name back
    whole.

    *anchors* are the page's column positions. They have to be honoured here as
    well as when the line was cut into cells: a name that reaches within
    :data:`_BLOCK_GAP` of the unit beside it - ``KHUSHBOO JAWA`` ends 6.80pt
    before ``Rajasthan`` - is split into two cells by the anchor and then
    merged straight back into one block by the distance, leaving the entry with
    its unit inside its name and no unit of its own.
    """
    ordered = sorted(tokens, key=lambda t: (t.x0, t.top))
    grouped: list[list[_Token]] = []
    for token in ordered:
        # A column boundary only separates tokens that begin *different*
        # columns. The second line of a wrapped name begins the same one as the
        # first - ``Sharvari Somnath`` over ``Shende``, both at the name
        # column - and treating that as a boundary leaves the tail out of the
        # name and standing in for the unit.
        starts_a_column = on_anchor(token.x0, anchors) and (
            not grouped
            or abs(token.x0 - grouped[-1][0].x0) > ANCHOR_TOLERANCE
        )
        if (
            grouped
            and token.kind == _KIND_TEXT
            and grouped[-1][-1].kind == _KIND_TEXT
            and token.x0 - max(t.x1 for t in grouped[-1]) < _BLOCK_GAP
            and not starts_a_column
        ):
            grouped[-1].append(token)
        else:
            grouped.append([token])

    merged: list[_Token] = []
    for block in grouped:
        block.sort(key=lambda t: (t.top, t.x0))
        merged.append(
            _Token(
                kind=block[0].kind,
                text=" ".join(t.text for t in block),
                x0=min(t.x0 for t in block),
                x1=max(t.x1 for t in block),
                top=block[0].top,
            )
        )
    return merged


def _read_entry(
    band: int,
    page: int,
    cluster: Sequence[_Fragment],
    rank_before_score: bool = False,
    anchors: Sequence[float] = (),
) -> Entry | None:
    """Interpret one clustered entry: seed, target, name, unit, score.

    The token order within an entry is fixed - numbers, name, unit, numbers -
    so the roles follow from position. The one judgement is which leading
    number is the seed. The first column of a bracket prints the seeding, so a
    number in front of a name there is a seed; every later column prints the
    target the match is shot on instead, and those seeds are filled in
    afterwards from the round that stated them.
    """
    fragments = sorted(cluster, key=lambda f: f.top)
    tokens = _blocks(
        [token for fragment in fragments for token in fragment.tokens], anchors
    )
    if not tokens:
        return None

    leading: list[int] = []
    labelled_target: int | None = None
    while tokens and tokens[0].kind in {_KIND_NUMBER, _KIND_TARGET}:
        token = tokens.pop(0)
        if token.kind == _KIND_TARGET:
            labelled_target = int(token.text)
        else:
            leading.append(int(token.text))

    trailing: list[_Token] = []
    while tokens and tokens[-1].kind in {_KIND_NUMBER, _KIND_SCORE}:
        trailing.insert(0, tokens.pop())

    texts = [token.text for token in tokens if token.kind == _KIND_TEXT]
    if not texts:
        return None
    # The header row sits inside the section like any other line, and its cells
    # are words in the name position. Read as an archer it adds a phantom to
    # the column and stops the round pairing.
    if all(is_heading_cell(text) for text in texts):
        return None
    # The officials sign the foot of the sheet, and their names sit in the
    # first column like any archer. The job title beside them is what says
    # otherwise.
    if any(is_official_line(text) for text in texts):
        return None

    # The name is the first block of letters that reads as one, not simply the
    # first block. A set-by-set shoot-off - "5,10,X" - is no score pattern, so
    # it stays text, and where it is printed left of the name it would take the
    # name's place and the archer would be dropped.
    position = next(
        (
            index
            for index, text in enumerate(texts)
            if looks_like_name(_strip_leading_arrow(_repair(text)))
        ),
        0,
    )
    name = _strip_leading_arrow(_repair(texts[position]))
    unit = texts[position + 1] if len(texts) > position + 1 else ""

    aai_id = aai_id_or_blank(name)
    if aai_id:
        name = AAI_PATTERN.sub("", name, count=1).strip()
    if not name or not looks_like_name(name):
        return None

    score = parse_score(trailing[-1].text) if trailing else None
    pending = ""
    if (
        rank_before_score
        and len(trailing) == 1
        and trailing[0].kind == _KIND_NUMBER
    ):
        # This layout prints "Rank Score", and only one number survived. It is
        # either the rank on its own - this archer has no score - or the rank
        # and the score set with no gap, which the text layer hands over as one
        # word: "136" is rank 13 and a score of 6.
        #
        # Reading it as a score would put a finishing position into the score
        # column, a 12 where a recurve match cannot exceed 7. Discarding it
        # loses a real score and, because a match is only written when both of
        # its scores were read, loses the whole match. Neither can be decided
        # here, so the text is carried and settled against the archer's own
        # seed once the page is read.
        score = None
        pending = trailing[0].text

    # One leading number and two trailing ones means the leading number is the
    # target this match was shot on and the first trailing one is the seed -
    # that is the shape of the layouts which print a rank column beside the
    # score. Outside the first column a lone leading number is a target too.
    if labelled_target is not None:
        # The target said what it was, so whatever else leads is the seeding.
        seed, target = (leading[0] if leading else None), labelled_target
    elif len(leading) >= 2:
        seed, target = leading[0], leading[1]
    elif leading and len(trailing) >= 2 and trailing[0].kind == _KIND_NUMBER:
        seed, target = int(trailing[0].text), leading[0]
    elif leading:
        seed, target = (leading[0], None) if band == 0 else (None, leading[0])
    else:
        seed, target = None, None

    return Entry(
        pending_rank_score=pending,
        band=band,
        top=fragments[0].top,
        bottom=fragments[-1].top,
        page=page,
        name=" ".join(name.split()),
        unit=unit,
        aai_id=aai_id,
        seed=seed,
        target=target,
        score=score,
        loser_of=next((f.loser_of for f in fragments if f.loser_of is not None), None),
        name_x0=fragments[0].name_x0(),
        raw=" | ".join(f.text for f in fragments),
    )


# ---------------------------------------------------------------------------
# Step 3 - give each match number to a column
# ---------------------------------------------------------------------------


#: A recurve match is shot for set points and ends at 6 or 7; a compound match
#: is shot for a total, and 60 is far below anything a bracket archer shoots.
#: Between the two lies every rank and target number a bracket prints.
_MAX_SET_POINTS: Final[int] = 7
_MIN_COMPOUND: Final[int] = 60
_MAX_COMPOUND: Final[int] = 150


def drop_wrapped_units(entries: "dict[int, list[Entry]]") -> int:
    """Remove entries that are a unit which wrapped onto its own line.

    Where a sheet sets an archer's name on one line and their unit and score on
    the next, and the gap between the two is a shade wider than the wrap limit,
    the second line stands alone and is read as a competitor: an archer called
    "Delhi" with a score of 144. Its column then holds an odd number of archers
    and pairs into nothing, so the whole column is lost - which is how a
    thirteen-archer bracket came to hold five matches.

    :func:`_is_stranded_word` already drops the same leftover when it carries
    no number. It cannot drop these, because the score on the line makes them
    look like a result.

    **The page identifies them itself.** A real archer has a unit beside their
    name; a wrapped unit has none, and the word it consists of is a unit that
    other entries on the same page are using.

    It must also carry a score, because that is what makes it the tail of a
    real entry rather than a loose fragment. Without that condition the rule
    also removes empty strays, and the two archers left behind pair with each
    other into a match that was never shot - one such invented a scoreless
    lower-bracket match and pushed its bracket past the 32 its format plays.

    The score is lost with them, because it belongs to an archer whose name the
    wrap did not leave behind. Losing one score to recover a column is the
    trade this makes.
    """
    units = {
        entry.unit.strip().casefold()
        for column in entries.values()
        for entry in column
        if entry.unit and entry.unit.strip()
    }
    if not units:
        return 0

    removed = 0
    for index, column in entries.items():
        # Only a column that cannot pair as it stands. A column with an even
        # number of archers already yields its matches, and taking an entry out
        # of it can only do harm - which is exactly what happened when this ran
        # over every column: twelve matches lost on the scanned document
        # against four gained on the wrapping one.
        if len(column) % 2 == 0:
            continue
        candidates = [
            entry for entry in column
            if not entry.unit.strip()
            and entry.score is not None
            and entry.name.strip().casefold() in units
        ]
        if not candidates:
            continue
        # Just enough to make the column pair, oldest first, and never more.
        drop = {id(entry) for entry in candidates[: len(column) % 2]}
        survivors = [e for e in column if id(e) not in drop]

        # Refuse when the column would still hold an archer with no score.
        # Those are the entries a wrap has already damaged, and pairing them
        # invents a match that was never shot: one such put "Amandeep Kaur -
        # Aditi Jaiswal" in a lower bracket with no scores on either side and
        # pushed its bracket to 33 matches, past the 32 its format plays.
        if any(e.score is None and not e.is_bye for e in survivors):
            continue

        entries[index] = survivors
        removed += len(drop)
    return removed


def _seed_key(name: str) -> tuple[str, ...]:
    """An archer's name reduced to the tokens that identify them."""
    return tuple(name_tokens(name))


def _plausible_score(text: str, compound: bool | None) -> "Score | None":
    """A number that could be a match score on this page, or None.

    The two disciplines score in ranges that do not overlap: recurve is shot
    for set points and cannot exceed 7, compound is shot for a total and does
    not fall below 60. Everything between them is a rank, a target number or a
    misread.

    *compound* says which page this is. It matters: a bare ``1`` is a perfectly
    good recurve set score and an impossible compound total, so without it the
    rank column of a compound bracket reads as a page full of one-point wins.
    Where the page has not said which it is, only a three-figure value is
    accepted - no rank in these brackets reaches one.
    """
    score = parse_score(text)
    if score is None or score.value is None:
        return None
    value = score.value
    if compound is True:
        return score if _MIN_COMPOUND <= value <= _MAX_COMPOUND else None
    if compound is False:
        return score if 0 <= value <= _MAX_SET_POINTS else None
    # The page has not said which it is, so either range is allowed. This is
    # only reached with the seed's backing: the number began with the archer's
    # own rank, which is evidence enough that what follows is their score.
    return score if (0 <= value <= _MAX_SET_POINTS
                     or _MIN_COMPOUND <= value <= _MAX_COMPOUND) else None


def _scores_compound(entries: "dict[int, list[Entry]]") -> bool | None:
    """Which discipline this page is scored in, from the scores already read.

    Read off the page rather than taken from the heading, because the heading
    is what a mis-titled page gets wrong - and the scores cannot lie: no
    recurve match reaches 60, and no compound match stops at 7.
    """
    for column in entries.values():
        for entry in column:
            score = entry.score
            if score is not None and score.value is not None:
                if score.value >= _MIN_COMPOUND:
                    return True
                if score.value > _MAX_SET_POINTS:
                    # Between the ranges: a misread, and no evidence either way.
                    continue
    for column in entries.values():
        for entry in column:
            score = entry.score
            if score is not None and score.value is not None:
                return False
    return None


def unglue_rank_and_score(entries: "dict[int, list[Entry]]") -> int:
    """Settle a lone number on a layout that prints a rank beside the score.

    Where those two columns are set tightly, the text layer returns them as one
    word: ``136`` is a rank of 13 and a score of 6, ``102`` is a rank of 10 and
    a score of 2. Where the rank is not printed at all, the same lone number is
    simply the score - a compound ``150``.

    Neither can be decided from the number by itself, and reading it wrongly is
    expensive in both directions. Taken for a score, a rank puts a 13 where a
    recurve match cannot exceed 7. Discarded, a real score is lost, and since a
    match is only written when *both* its scores were read, the whole match
    goes with it - which is why brackets in this archive hold half the matches
    their format plays.

    **The archer's own seed decides it.** The first column of a bracket prints
    the seeding cleanly, so the seed is known from elsewhere on the page:

        pending equals the seed        the rank alone; no score was printed
        pending begins with the seed   the rest is the score
        pending is something else      the rank was not printed; it is a score

    Where both readings are possible - a seed of 10 and a pending ``102``,
    which is either rank 10 with a score of 2 or a compound total of 102 - the
    split wins, because this layout does print the rank.

    With no seed to measure against, only a value no rank could be is taken,
    so nothing is invented on a guess.

    Returns how many scores were recovered.
    """
    compound = _scores_compound(entries)
    # Every number this page offers as the archer's own, not just the first.
    # A sheet prints a target number as well as a seed, and where the target
    # wraps onto its own line it is read as the seed - so "Amit kumar" is
    # seeded 7 in one column and 23 in another. Taking one and stopping means
    # "77" is measured against 23, does not split, and is then thrown away as
    # an impossible recurve score. The match went with it, and the archive had
    # him losing a match the sheet shows him winning 7-1.
    seeds: dict[tuple[str, ...], set[int]] = {}
    #: The first seed seen for an archer, which is the one this function used
    #: before it learned to try the others. It still decides the "rank alone"
    #: case: testing that against *every* number an archer carries throws away
    #: a real score whenever it happens to equal one of them, which cost four
    #: scores at the 1st NRT. The wider set is used only to split, where it can
    #: add a reading but never remove one.
    primary: dict[tuple[str, ...], int] = {}
    for column in entries.values():
        for entry in column:
            if entry.seed is not None and entry.name:
                key = _seed_key(entry.name)
                seeds.setdefault(key, set()).add(entry.seed)
                primary.setdefault(key, entry.seed)

    recovered = 0
    for column in entries.values():
        for entry in column:
            pending = entry.pending_rank_score
            if not pending or entry.score is not None:
                continue
            key = _seed_key(entry.name)
            candidates = seeds.get(key) or set()
            score = None

            if candidates:
                # The rank on its own. This archer's score really was not
                # printed, and none is invented for them. Judged against the
                # first seed only - see `primary` above.
                first = primary.get(key)
                if first is not None and pending == str(first):
                    continue
                # Longest first, so a two-figure seed is tried before the
                # one-figure number that happens to share its first digit.
                for seed in sorted(candidates, key=lambda n: -len(str(n))):
                    prefix = str(seed)
                    if pending.startswith(prefix) and len(pending) > len(prefix):
                        score = _plausible_score(pending[len(prefix):],
                                                 compound)
                        if score is not None:
                            break
                if score is None:
                    score = _plausible_score(pending, compound)
            elif len(pending) >= 3:
                # No seed to measure against, so only a three-figure compound
                # total is taken - no rank in these brackets reaches one, and
                # a set score is never three figures.
                score = _plausible_score(
                    pending, True if compound is None else compound)

            if score is None:
                continue
            entry.score = score
            entry.pending_rank_score = ""
            recovered += 1
    return recovered


def _assign_markers(
    markers: Sequence[Marker], bands: Sequence[Band], name_columns: dict[int, float]
) -> dict[int, list[Marker]]:
    """Place each match number in the column it labels.

    The two kinds sit in different places relative to the names, so each is
    placed by the rule that matches where it is drawn: an ``M#`` marker beside
    its round label, a bare target number immediately left of the names it
    separates.
    """
    placed: dict[int, list[Marker]] = {band.index: [] for band in bands}
    ordered = sorted(
        ((index, x) for index, x in name_columns.items()), key=lambda pair: pair[1]
    )

    for marker in markers:
        band: Band | None
        if marker.explicit or not ordered:
            band = band_for_point(marker.centre, bands)
        else:
            to_the_right = [index for index, x in ordered if x >= marker.centre]
            if to_the_right:
                band = next(b for b in bands if b.index == to_the_right[0])
            else:
                band = band_for_point(marker.centre, bands)
        if band is not None:
            placed[band.index].append(
                Marker(
                    top=marker.top,
                    number=marker.number,
                    explicit=marker.explicit,
                    centre=marker.centre,
                    band=band.index,
                )
            )

    for index, found in placed.items():
        # Some layouts label a match twice: once as "M#3" and once with the
        # target number it is shot on. The match number is the one worth
        # keeping, and counting both would leave the column with twice as many
        # numbers as matches.
        explicit = [marker for marker in found if marker.explicit]
        found = explicit or found

        # A match number identifies a match, so the same number twice in one
        # column is the same label printed twice - which three pages in this
        # corpus do, both copies side by side on one line.
        seen: set[int] = set()
        kept: list[Marker] = []
        for marker in sorted(found, key=lambda m: m.top):
            if marker.number in seen:
                continue
            seen.add(marker.number)
            kept.append(marker)
        placed[index] = kept
    return placed


# ---------------------------------------------------------------------------
# Step 4 - pair entries into matches and decide the winner
# ---------------------------------------------------------------------------


def _decide_winner(match: Match, advanced: Entry | None) -> None:
    """Establish who won, preferring the strongest available evidence.

    Order matters. The name reprinted in the next column is the document's own
    statement of the result and survives a missing score, so it is used first;
    a star is the only mark that resolves a tie; and comparing the scores comes
    last because it cannot decide a shoot-off at all.
    """
    a, b = match.a, match.b

    if advanced is not None:
        match.winner = a if _same_archer(advanced.name, a.name) else b
        match.winner_source = WINNER_ADVANCED

    if a.is_bye or b.is_bye:
        winner = b if a.is_bye else a
        if match.winner is not None and match.winner is not winner:
            match.warnings.append(
                f"the bracket advances {match.winner.name!r} but the other entrant is a bye"
            )
        match.winner, match.winner_source = winner, WINNER_BYE
        return

    starred = [entry for entry in (a, b) if entry.score and entry.score.starred]
    if len(starred) == 1:
        _confirm(match, starred[0], WINNER_STAR)
        return

    if a.did_not_start != b.did_not_start:
        _confirm(match, b if a.did_not_start else a, WINNER_WALKOVER)
        return

    a_value = a.score.value if a.score else None
    b_value = b.score.value if b.score else None
    if a_value is not None and b_value is not None:
        if a_value != b_value:
            _confirm(match, a if a_value > b_value else b, WINNER_SCORE)
            return
        a_shoot = a.score.shoot_off_value if a.score else None
        b_shoot = b.score.shoot_off_value if b.score else None
        if a_shoot is not None and b_shoot is not None and a_shoot != b_shoot:
            _confirm(match, a if a_shoot > b_shoot else b, WINNER_SHOOT_OFF)
            return
        if match.winner is None:
            match.warnings.append(
                f"scores are level at {a.score.describe()} and neither is marked as the winner"
            )
        return

    if match.winner is None and (a_value is not None) != (b_value is not None):
        shown, blank = (a, b) if a_value is not None else (b, a)
        value = shown.score.value
        # A lone set-point total is not a walkover: one to five set points
        # can only be earned by shooting, and only lost with. The match was
        # shot and the other archer's number did not come off the page. At
        # the 1ST NTPC 2026 Recurve Men Junior bronze, Soham Sharad Kanase is
        # printed with 4 and Divyansh Chaudhary with nothing; calling that a
        # walkover to Kanase gave him a medal the page ranks Divyansh for.
        # Placement matches are where this bites: they are the last column,
        # so nobody is reprinted to their right to settle them first.
        #
        # Zero is left to the walkover reading below. A bye's winner is
        # printed with 0, so a lone 0 may be an uncontested winner as easily
        # as a 0-6 loser, and the number cannot say which.
        if 0 < value <= MAX_SET_POINTS:
            won = value >= _SET_POINTS_TO_WIN
            match.winner = shown if won else blank
            match.winner_source = WINNER_SET_POINTS
            match.warnings.append(
                f"{shown.name} is printed with {value} set point(s) and "
                f"{blank.name} with nothing; {value} is a "
                f"{'winning' if won else 'losing'} total in a set match, so "
                f"{match.winner.name} won"
            )
            return
        # One side has a score and the other has nothing at all, which is how
        # this corpus prints a match its opponent never contested.
        match.winner = shown
        match.winner_source = WINNER_WALKOVER


def _confirm(match: Match, winner: Entry, source: str) -> None:
    """Record *winner*, reconciling any disagreement with the bracket's advance.

    Where the two disagree the advance is trusted - it is the document's own
    statement of who went through, and it survives a missing score and a
    shoot-off - and the scores are read as having been printed against the
    wrong archers, so they are exchanged.

    That is the operator's reading of every case of this in the corpus: the
    pages show the pair's scores swapped, not the wrong archer advancing.
    Leaving them as printed would credit the winner with the loser's total and
    quietly bias every average built on the score columns, so the exchange is
    made and recorded on the match.

    **Unless one of the two is not a score at all.** The exchange is deduced
    from which number is higher, and a number outside every scoring system in
    this corpus says nothing about who shot better. Page 10 of the April 2026
    Khelo India final prints ``Charuta Mohan Kamalapur 6`` against ``Harpreet
    Kaur 32``: Charuta is the one the bracket advances, and exchanging on the
    strength of the 32 moved a corrupt number onto the winner and a real 6 onto
    the loser. The advance is still trusted - it is the winner either way - and
    the impossible value is left where it was printed, for
    :mod:`~extractors.archery.elimination.suspect` to put to the operator.
    """
    if match.winner is not None and match.winner is not winner:
        if not (_is_a_score(match.a.score) and _is_a_score(match.b.score)):
            match.warnings.append(
                f"the bracket advances {match.winner.name!r} but the higher score was "
                f"printed against {winner.name!r} ({match.a.name} {_shown(match.a)} v "
                f"{match.b.name} {_shown(match.b)}); one of the two is not a score in "
                "any system here, so they have been left as printed"
            )
            return
        loser = match.b if match.winner is match.a else match.a
        match.warnings.append(
            f"the bracket advances {match.winner.name!r} but the higher score was "
            f"printed against {winner.name!r} ({match.a.name} {_shown(match.a)} v "
            f"{match.b.name} {_shown(match.b)}); the two scores have been exchanged"
        )
        match.winner.score, loser.score = loser.score, match.winner.score
        return
    match.winner, match.winner_source = winner, source


def _is_a_score(score: Score | None) -> bool:
    """Whether *score* could have been shot under either scoring system.

    Set points run to :data:`MAX_SET_POINTS`; a cumulative total runs from
    :data:`MIN_CUMULATIVE_SCORE` to :data:`MAX_CUMULATIVE_SCORE`. A value in
    neither band - 32, say - was misprinted or misread, and no comparison
    against it means anything. A missing score is not a wrong one, so it
    passes: a match with one score and one blank is the ordinary case this
    function must not disturb.
    """
    if score is None or score.value is None:
        return True
    return (
        score.value <= MAX_SET_POINTS
        or MIN_CUMULATIVE_SCORE <= score.value <= MAX_CUMULATIVE_SCORE
    )


def _shown(entry: Entry) -> str:
    return entry.score.describe() if entry.score else "-"


def _same_archer(one: str, other: str) -> bool:
    """Whether two names on one page are the same archer.

    Deliberately *not* :func:`utils.names.same_person`. That searches a roster
    of twelve thousand, where an initial has to be allowed to stand for a name
    - and it therefore reads ``K. S. Vhenisa Sree`` as ``Saloni Kirar``, and as
    ``Sandiya``. Inside one bracket that is ruinous: the archer reprinted in
    the next column is how the reader knows who won, so a false match hands the
    match to the wrong archer, and the scores are then "exchanged" to agree
    with it. Page 47 of the December 2025 junior championship lost that way -
    K. S. Vhenisa Sree won 143-141 and was recorded as the loser.

    On one page an archer's name is either the same or shortened, so the test
    is the set of name parts, allowing one to be a subset of the other for the
    truncations these charts print (``BANAVATH PRIYA`` of ``BANAVATH PRIYA
    VAISHNAVI``).
    """
    first = {part for part in one.casefold().split() if part}
    second = {part for part in other.casefold().split() if part}
    if not first or not second:
        return False
    return first <= second or second <= first


def _advanced_for(pair: tuple[Entry, Entry], later: Sequence[Entry]) -> Entry | None:
    """The next column's entry that sits level with *pair*, if it is one of them."""
    top = min(pair[0].top, pair[1].top) - _ADVANCE_TOLERANCE
    bottom = max(pair[0].bottom, pair[1].bottom) + _ADVANCE_TOLERANCE
    for entry in later:
        if top <= entry.top <= bottom and any(
            _same_archer(entry.name, side.name) for side in pair
        ):
            return entry
    return None


# ---------------------------------------------------------------------------
# Reading a whole section
# ---------------------------------------------------------------------------


#: How far left of an ordinal its archer's name may be drawn, measured from the
#: name's right edge.
#:
#: The limit exists because the ranking cell is sometimes *empty* - one sheet
#: prints the podium positions with the names only on the page that repeats
#: them - and a search with no limit walks back over the whole line and takes
#: the first thing that reads like a name, which is 500pt away in another
#: column and is a state rather than an archer.
#:
#: **Why 150 and not the 90 this started at.** The distance is measured from the
#: name's *right* edge while the ranking column's *left* edge is what is fixed,
#: so the gap grows as the name gets shorter: "Aditya Shivprasad Pa..." ends 30pt
#: from its ordinal, "Anuj Kumar" 69pt, "Shani" 94pt. At 90 the limit was
#: therefore a test of name length, and it silently dropped 22 real placings -
#: every one of them a narrow name, leaving holes in rankings (1,2,3,4,_,6,7,8).
#:
#: Measured over all 3,387 ordinals in the corpus that have a name beside them,
#: the two populations do not overlap and are separated by a wide empty band::
#:
#:     0-90pt    3,359   accepted before, all sound
#:     90-110       22   real archers - Ekta Rani, Nishtha gupta, Minal, Shani
#:     110-220       0   nothing whatsoever
#:     220+          6   "15 BYE", "16 BYE", "Pradesh" - the case guarded against
#:
#: 150 sits in that empty band: 37% clear of the widest real gap (109.1) and 41%
#: short of the nearest false one (253.6). Any value from 110 to 250 behaves
#: identically on this corpus, so the choice is not delicate.
_RANKING_NAME_GAP: Final[float] = 150.0


#: A target label run into the front of a name. Some layouts print the target
#: an archer shot on in the same cell as their name, and the ranking column
#: then reads ``T-42 Ishita``. Left on, the name matches no roster entry and
#: the placing carries no AAI id - which is how two of the eight places in one
#: senior women's bracket came out unidentified.
_LEADING_TARGET: Final[re.Pattern[str]] = re.compile(r"^T\s*-\s*\d{1,3}\s+", re.IGNORECASE)


#: A shoot-off arrow printed hard against the archer's name. A tie is written
#: ``145(10)``, and where the bracket puts the arrow in its own cell the next
#: column's name can run onto it: ``(10)Prabhjot kaur``, ``(X) Vaishnavi
#: Gupta``, ``(9) Saloni Kirar``. The name then matches no roster entry and the
#: row carries no id. Only digits or an X, because that is all an arrow is.
_LEADING_ARROW: Final[re.Pattern[str]] = re.compile(r"^\(\s*(?:\d{1,2}|[Xx])\s*\)\s*")


def _strip_leading_arrow(name: str) -> str:
    """Drop a shoot-off arrow printed in front of an archer's name.

    >>> _strip_leading_arrow("(10)Prabhjot kaur")
    'Prabhjot kaur'
    >>> _strip_leading_arrow("(X) Vaishnavi Gupta")
    'Vaishnavi Gupta'
    >>> _strip_leading_arrow("(Punjab) Someone")
    '(Punjab) Someone'
    """
    return _LEADING_ARROW.sub("", str(name or "")).strip()


def _strip_target_label(name: str) -> str:
    """Drop a target label printed in front of an archer's name.

    >>> _strip_target_label("T-42 Ishita")
    'Ishita'
    >>> _strip_target_label("Tania Rani")
    'Tania Rani'
    """
    return _LEADING_TARGET.sub("", str(name or "")).strip()


def _placings_on(lines: Iterable[Line]) -> list[Placing]:
    """Final positions, read from the ranking column.

    The ordinal is printed to the right of the archer it belongs to, so the
    name is the block of letters immediately to its left on the same line -
    and *immediately* is enforced, because an empty ranking cell otherwise
    borrows a name from the bracket on the far side of the page.
    """
    found: list[Placing] = []
    for line in lines:
        cells = line.cells()
        for index, cell in enumerate(cells):
            position = parse_placing(cell.text)
            if position is None or not 1 <= position <= 64:
                continue
            # Two layouts put different things next to the ordinal. One prints
            # "<name> <ordinal>", the other "<id+name> <state> <ordinal>" - and
            # in the second the state is what sits immediately to the left, so
            # taking the first thing that reads like a name files the placing
            # under "Punjab". A cell carrying an AAI id is unambiguously the
            # archer, so it wins over a bare name found closer to the ordinal;
            # the bare name is kept only as a fallback for the first layout.
            name = ""
            fallback = ""
            reach = cell.x0
            for candidate in reversed(cells[:index]):
                if reach - candidate.x1 > _RANKING_NAME_GAP:
                    break
                reach = candidate.x0
                text, _ = strip_loser_prefix(candidate.text)
                if looks_like_name(text):
                    if aai_id_or_blank(text):
                        name = text
                        break
                    # Keep the *furthest* name-like cell reached, not the
                    # first. On the "<name> <state> <ordinal>" layout the
                    # state sits between the archer and the ordinal, so the
                    # nearest name-like cell is "Telangana" and the archer is
                    # one further left. Where the sheet prints no state -
                    # "<name> <ordinal>" - there is only one candidate and
                    # this picks the same cell either way.
                    #
                    # The walk still stops at a number or a score below, which
                    # is what keeps it from crossing out of the ranking column
                    # and taking a name out of the bracket.
                    fallback = text
                    continue
                # A number between the ordinal and the name means the walk has
                # left the ranking column and is crossing the bracket, where
                # the next thing that reads like a name is the archer's *state*.
                # That is how "Delhi" and "Punjab" reached the final placings:
                # the chain ran (99.2pt to "148", then 22.8pt to "Delhi").
                #
                # Integers were once allowed through here, which is exactly the
                # hole - a compound match total is an integer, so the guard it
                # was meant to be never fired on the sheets that needed it.
                if is_integer(text) or parse_score(text) is not None:
                    break
            name = name or fallback
            if not name or is_bye_text(name):
                continue
            aai_id = aai_id_or_blank(name)
            if aai_id:
                name = AAI_PATTERN.sub("", name, count=1).strip()
            # Re-tested after the seed is stripped off the front: the ranking
            # column writes an empty slot as "16 BYE", which only reads as a
            # bye once the number in front of it has gone.
            name = _strip_target_label(_repair(name)).lstrip("0123456789 ").strip()
            if is_bye_text(name):
                continue
            if name and looks_like_name(name):
                found.append(
                    Placing(
                        position=position,
                        name=" ".join(name.split()),
                        aai_id=aai_id,
                        page=line.page,
                    )
                )
    return found


#: Header cells needed before a line is taken for column names rather than
#: data. Two is enough - no archer row has two cells reading as headings - and
#: one would reject a real row whose unit happens to be an abbreviation.
_HEADER_CELLS_FOR_A_HEADING_ROW: Final[int] = 2


#: The signature block every one of these documents ends with. Those lines are
#: two names in capitals with nothing else on them, which is exactly the shape
#: of a bracket entry in the documents that print no scores - so they are
#: recognised by the titles printed underneath them instead.
_FOOTER = re.compile(
    r"\b(COMPET[AI]TION\s+DIRECTOR|RESULT\s+INCHARGE|TECHNICAL\s+DELEGATE|CHAIRMAN"
    r"|JUDGE|SECRETARY|SIGNATURE|ORGANISING|PRESIDENT|CHIEF\s+JUDGE)\b",
    re.IGNORECASE,
)


#: How far below a name its job title may sit and still belong to it. One line
#: of this corpus is 8-10pt; anything further apart is two unrelated rows.
_SIGNATURE_DROP: Final[float] = 12.0


def _signature_spans(lines: Sequence[Line]) -> list[tuple[float, float, float]]:
    """Where the officials' job titles are drawn, as ``(top, x0, x1)``.

    The names sit directly above these, and are what has to be recognised: a
    title says what it is, a name does not.
    """
    spans: list[tuple[float, float, float]] = []
    for line in lines:
        for cell in line.cells():
            if is_official_line(cell.text):
                spans.append((line.top, cell.x0, cell.x1))
    return spans


def _is_signature_name(
    fragment: _Fragment, top: float, spans: Sequence[tuple[float, float, float]]
) -> bool:
    """Whether *fragment* is an official's name, going by the title beneath it."""
    for title_top, x0, x1 in spans:
        if 0 < title_top - top <= _SIGNATURE_DROP and fragment.x0 < x1 and x0 < fragment.x1:
            return True
    return False


def _footer_top(lines: Sequence[Line]) -> float:
    """The height at which the signature block starts, or infinity.

    Everything below it is names and job titles, not results. The names sit on
    the line *above* the titles, so the cut is made one line higher.
    """
    for index, line in enumerate(lines):
        if _FOOTER.search(line.text):
            return lines[index - 1].top if index else line.top
    return float("inf")


def _summary_column(bands: Sequence[Band], columns: dict[int, float]) -> float | None:
    """Where a bracket's summary column starts, if it has one.

    A few layouts finish with a list of the medallists, or of the final
    ranking, drawn past the last round's scores. Those names have already been
    read as the competitors they were; kept again they become phantom archers
    in the last round. The cut is only made when the last round's score column
    is known, so a bracket that prints no scores - where the last column really
    is a list of archers who came through - is left alone.
    """
    if not bands:
        return None
    last = max(bands, key=lambda band: band.index)
    position = columns.get(last.index)
    return None if position is None else position + _COLUMN_TOLERANCE


def _is_wrapped_word(fragment: _Fragment, bands: Sequence[Band]) -> bool:
    """Whether *fragment* is one half of a value that wrapped.

    One run of letters and nothing else - no seed, no target, no score - and
    narrow enough to hold no round label, which is what leaves its column in
    doubt in the first place. An entry that carries any number of its own is
    placed by that number and is never in doubt.
    """
    if len(fragment.tokens) != 1 or fragment.tokens[0].kind != _KIND_TEXT:
        return False
    if len(fragment.text.split()) != 1:
        return False
    return not any(fragment.x0 <= band.centre <= fragment.x1 for band in bands)


def _rebind_wrapped_words(
    per_line: Sequence[Sequence[_Fragment]], bands: Sequence[Band]
) -> None:
    """Return each half of a wrapped value to the column of its own entry.

    A value too wide for its column is split over two lines, and either half
    can be the one left stranded: ``West`` above its name, ``BENGAL`` below it.
    Neither carries a round label, so both are placed by the fallback, which
    sends them to the column on the right - where they read as an archer who
    never shot and the column stops pairing.

    Both are answered the same way and in the same pass, because which half
    wrapped is a fact about the printing rather than about the bracket: a lone
    word belongs to the entry it overlaps on the line next to it, above or
    below.
    """
    for index, line in enumerate(per_line):
        neighbours = [
            other
            for offset in (-1, 1)
            if 0 <= index + offset < len(per_line)
            for other in per_line[index + offset]
        ]
        for fragment in line:
            if not _is_wrapped_word(fragment, bands):
                continue
            for other in neighbours:
                if other.band == fragment.band or not other.text_count:
                    continue
                if abs(other.top - fragment.top) > _WRAP_GAP:
                    continue
                if fragment.x0 < other.x1 and other.x0 < fragment.x1:
                    fragment.band = other.band
                    break


def _is_column_names(line: Line) -> bool:
    """Whether a line is a row of column names."""
    cells = line.cells()
    if not cells:
        return False
    heading_cells = sum(1 for cell in cells if is_heading_cell(cell.text))
    return heading_cells >= min(_HEADER_CELLS_FOR_A_HEADING_ROW, len(cells))


def read_section(section: PageSection) -> BracketPage:
    """Read every match and final placing from one bracket section."""
    page = BracketPage(
        page=section.page, header_text=section.header_text, bands=section.bands
    )
    if not section.bands:
        return page

    per_band: dict[int, list[_Fragment]] = {b.index: [] for b in section.bands}
    markers: list[Marker] = []
    labels: list[tuple[float, int]] = []
    per_line: list[list[_Fragment]] = []
    signatures = _signature_spans(section.lines)
    # Read once for the whole section: a column runs the height of the bracket,
    # so a single line never has enough words to show where its columns are.
    anchors = column_anchors(section.lines)

    for line in section.lines:
        # Several layouts print the column names on their own line below the
        # round labels. "Athlete Name" and "State/Ut" are letters in a cell like
        # any other, so unless the row is recognised it becomes two archers.
        if _is_column_names(line):
            continue
        fragments, explicit = _split_line(line, section.bands, anchors)
        markers.extend(explicit)

        kept: list[_Fragment] = []
        for fragment in fragments:
            # Some layouts give the "Loser of M#9" label a column of its own,
            # leaving nothing else in the fragment. The label still says how
            # its archer got here, so it is kept and matched to the entry drawn
            # level with it.
            if fragment.loser_of is not None and not fragment.text_count:
                labels.append((line.top, fragment.loser_of))
                continue
            # A name with an ordinal beside it is a final position, not a
            # competitor. Those are collected from the ranking column
            # separately; pairing them as matches would invent results.
            if fragment.has_placing:
                continue
            # Some documents print the category inside the bracket rather than
            # above it, so "COMPOUND WOMEN" sits in the last column where an
            # archer would be. It names the bracket, not an entrant.
            if looks_like_heading(fragment.text) or is_shorthand_category(
                fragment.text
            ):
                continue
            # The officials sign the sheet, and on the pages where they sign
            # beside the bracket their names land in a column as competitors.
            # The job title printed under the name is what gives it away.
            if _is_signature_name(fragment, line.top, signatures):
                continue
            # Likewise a round printed beside the match it labels rather than
            # in the header row: "GOLD MEDAL MATCH", "BRONZE MEDAL MATCH".
            if parse_round_label(fragment.text).is_known:
                continue
            band = band_for_span(fragment.x0, fragment.x1, section.bands)
            if band is None:
                continue
            fragment.band = band.index
            kept.append(fragment)

        for position, fragment in enumerate(kept):
            fragment.ends_line = position == len(kept) - 1
        per_line.append(kept)

    # A value too wide for its column is drawn over two lines, and the half
    # left on the line above has to be returned to its own column before
    # anything is counted - in the column it lands in it reads as an archer.
    _rebind_wrapped_words(per_line, section.bands)

    # Where each column prints its scores has to be known before a number
    # standing between two columns can be given to one of them, so the lines
    # are split first and only then read.
    for fragments in per_line:
        for fragment in fragments:
            per_band[fragment.band].append(fragment)
    columns = _score_columns(per_band)
    for band_fragments in per_band.values():
        band_fragments.clear()

    # Anything drawn to the right of the last round's scores is a summary
    # column, not a round: the medal winners, or the final ranking. Those names
    # are already in the matches that produced them, and counted again they
    # leave the last column with more archers than it had matches.
    beyond = _summary_column(section.bands, columns)

    for fragments in per_line:
        _pull_back(fragments, columns)
        for fragment in fragments:
            # Past the last round's scores is the summary column - the medal
            # winners, or the final ranking - and a name read there a second
            # time becomes a phantom archer in the last round.
            #
            # What is past it is decided by how the fragment opens rather than
            # by what it contains. A ranking row is a name followed by a
            # position; a bracket entry opens with its seed or its "Loser of"
            # label and only reaches its score at the end. So a fragment of
            # letters-first out there is the ranking, and one that opens with a
            # number is an entry whose column was measured a little short.
            #
            # The distinction is needed because the scan in this corpus degrades
            # those ordinals - "4th" comes back as "46" - leaving a ranking row
            # shaped exactly like an archer with a score.
            if (
                beyond is not None
                and fragment.x0 > beyond
                and fragment.text_count
                and fragment.loser_of is None
                and fragment.tokens
                and fragment.tokens[0].kind == _KIND_TEXT
            ):
                continue
            if fragment.text_count:
                per_band[fragment.band].append(fragment)
            else:
                # A fragment with no letters carries this column's target
                # numbers, printed between the two archers of each match.
                for token in fragment.tokens:
                    if token.kind == _KIND_NUMBER:
                        markers.append(
                            Marker(
                                top=fragment.top,
                                number=int(token.text),
                                explicit=False,
                                centre=(fragment.x0 + fragment.x1) / 2,
                            )
                        )

    entries: dict[int, list[Entry]] = {}
    name_columns: dict[int, float] = {}
    for band in section.bands:
        read = [
            entry
            for cluster in _cluster(per_band[band.index])
            if not _is_stranded_word(cluster)
            and (
                entry := _read_entry(
                    band.index,
                    section.page,
                    cluster,
                    section.rank_before_score,
                    anchors,
                )
            )
            is not None
        ]
        entries[band.index] = sorted(read, key=lambda e: e.top)
        page.entry_count += len(read)
        if read:
            name_columns[band.index] = min(entry.name_x0 for entry in read)

    # Now that every column has been read, the seeds printed in the first one
    # can settle the numbers the later columns left ambiguous.
    unglue_rank_and_score(entries)
    drop_wrapped_units(entries)

    _attach_loser_labels(labels, entries)

    placed = _assign_markers(markers, section.bands, name_columns)
    page.placings = _placings_on(section.lines)

    for band in section.bands:
        page.matches.extend(_matches_for(band, entries, placed, page))

    return page


def _attach_loser_labels(
    labels: Sequence[tuple[float, int]], entries: dict[int, list[Entry]]
) -> None:
    """Give a stray ``Loser of M#n`` label to the entry drawn level with it."""
    if not labels:
        return
    flat = [entry for found in entries.values() for entry in found]
    for top, number in labels:
        for entry in flat:
            if entry.loser_of is None and abs(entry.top - top) <= _ADVANCE_TOLERANCE:
                entry.loser_of = number
                break


#: How far from a pair its match number may be drawn. The layouts that number
#: matches put it either between the two archers or a row above the first, and
#: a row is about twelve points.
_MARKER_REACH: Final[float] = 22.0


def _match_markers_to_pairs(
    pairs: Sequence[tuple[Entry, Entry]], markers: Sequence[Marker]
) -> dict[int, Marker]:
    """Give each pairing the match number drawn beside it.

    Matched by position rather than by counting down the column, because a
    column often prints more numbers than it played: a draw whose lower half
    was all byes still numbers the matches that would have filled it. Pairing
    by order would then shift every number by one from that point down, and
    every match after it would be labelled as the wrong round.
    """
    taken: set[int] = set()
    assigned: dict[int, Marker] = {}
    for pair in pairs:
        top, bottom = min(p.top for p in pair), max(p.bottom for p in pair)
        centre = (top + bottom) / 2
        best: Marker | None = None
        for index, marker in enumerate(markers):
            if index in taken:
                continue
            if not top - _MARKER_REACH <= marker.top <= bottom + _MARKER_REACH:
                continue
            if best is None or abs(marker.top - centre) < abs(best.top - centre):
                best = marker
        if best is not None:
            assigned[id(pair[0])] = best
            taken.add(markers.index(best))
    return assigned


#: How far above its first archer a match number may be drawn. The number
#: heads the pair it labels, so an entry belongs to the last number at or
#: above it; this only allows for a number set level with its archer rather
#: than clear of them.
_MARKER_LEAD: Final[float] = 2.0


def _without_unopposed(
    entries: Sequence[Entry], markers: Sequence[Marker]
) -> list[Entry]:
    """Drop the archers in this column who had no opponent to shoot against.

    A draw that is not full leaves boxes empty, and an archer drawn against an
    empty box appears in the column alone: on the 9th-16th sheet of a draw that
    only thirteen archers entered, M#31 has one name and a blank beside it.
    Counted as a competitor they make the column odd, and an odd column is
    abandoned whole - four real matches thrown away for one archer who never
    shot.

    The match numbers say who belongs with whom. Each is drawn above the pair
    it labels, so an entry belongs to the last number at or above it, and a
    number holding a single scoreless entry is a match that never happened.

    Nothing is dropped unless it leaves the column pairable, so a column that
    is odd for some other reason is still reported rather than quietly
    trimmed.
    """
    if not markers:
        return list(entries)

    unopposed: set[int] = set()
    for index, marker in enumerate(markers):
        end = markers[index + 1].top if index + 1 < len(markers) else None
        under = [
            entry
            for entry in entries
            if entry.top >= marker.top - _MARKER_LEAD
            and (end is None or entry.top < end - _MARKER_LEAD)
        ]
        if len(under) == 1 and not under[0].score:
            unopposed.add(id(under[0]))

    if not unopposed:
        return list(entries)

    kept = [entry for entry in entries if id(entry) not in unopposed]
    return kept if len(kept) % 2 == 0 and len(kept) >= 2 else list(entries)


#: Rounds that can open a draw. A later round pairs by who won, not by seed,
#: and its numbers are targets rather than seeding.
_OPENING_ROUNDS: Final[frozenset[str]] = frozenset({"R64", "R32", "R16", "Quarter"})


def _pair_by_seeding(band: Band, entries: Sequence[Entry]) -> list[tuple[Entry, Entry]] | None:
    """Pair an opening column by the seeding printed on it, or ``None``.

    A first round draws seed 1 against the bottom seed, 2 against the next up,
    and so on, so **the two seeds of every match sum to the draw plus one**.
    That is a fact about how a bracket is built rather than about how the page
    was read, which makes it proof against the one thing vertical order cannot
    survive: an entry split in two, or lost, shifts every pair after it by one
    and the column then reads as a chain of matches nobody shot.

    The guard is deliberately hard, because seeds turn up outside an opening
    round: a column has to be the leftmost on its page, be a round that can
    open a draw, and print a **complete** seeding 1..draw for a draw of at
    least eight. A lower bracket seeded 17..24 fails it, and so does a
    half-read column.

    Measured over every text-layer document in the corpus, the guard holds on
    240 columns and gives exactly the pairing adjacency already gives on all
    240, differs on none, and pairs one column that adjacency cannot pair at
    all - page 22 of the April 2025 Khelo India tournament, where a name set
    over three lines is read as two archers and leaves seventeen.
    """
    if band.index != 0 or band.round.name not in _OPENING_ROUNDS:
        return None
    seeded = [entry for entry in entries if entry.seed is not None]
    seeds = [entry.seed for entry in seeded]
    if len(seeds) < 8 or len(set(seeds)) != len(seeds):
        return None
    draw = 1
    while draw < max(seeds):
        draw *= 2
    if draw < 8 or set(seeds) != set(range(1, draw + 1)):
        return None

    by_seed = {entry.seed: entry for entry in seeded}
    pairs = [(by_seed[seed], by_seed[draw + 1 - seed]) for seed in range(1, draw // 2 + 1)]
    # Order each pair, and the pairs themselves, the way the page prints them,
    # so the match numbers drawn beside the column still line up.
    pairs = [tuple(sorted(pair, key=lambda e: e.top)) for pair in pairs]
    pairs.sort(key=lambda pair: pair[0].top)
    return pairs


def _build(
    pairs: Sequence[tuple[Entry, Entry]],
    band: Band,
    own_markers: Sequence[Marker],
    later: Sequence[Entry],
    page: BracketPage,
) -> list[Match]:
    """Turn settled pairings into matches, numbered and with a winner decided."""
    assigned = _match_markers_to_pairs(list(pairs), list(own_markers))

    # A pair with no number is worth a note but not a question: the archers,
    # their scores and the winner have all been read, and only the label is
    # missing. It happens where a column prints numbers for matches that were
    # never shot, so there are more numbers on the page than pairings.
    mismatch = ""
    unlabelled = sum(1 for pair in pairs if id(pair[0]) not in assigned)
    if own_markers and unlabelled:
        mismatch = (
            f"the {band.round.label!r} column printed {len(own_markers)} match "
            f"number(s) for {len(pairs)} match(es), and {unlabelled} could not be "
            "matched to a pairing"
        )

    built: list[Match] = []
    for pair in pairs:
        marker = assigned.get(id(pair[0]))
        match = Match(
            page=page.page,
            band=band.index,
            round=band.round,
            a=pair[0],
            b=pair[1],
            marker=marker,
            classification=pair[0].loser_of is not None or pair[1].loser_of is not None,
        )
        _decide_winner(match, _advanced_for(pair, later))
        if mismatch:
            match.warnings.append(mismatch)
        if match.a.is_broken or match.b.is_broken:
            match.warnings.append(
                "the source document prints a formula error where a score should be"
            )
        built.append(match)
    return built


def _matches_for(
    band: Band,
    entries: dict[int, list[Entry]],
    markers: dict[int, list[Marker]],
    page: BracketPage,
) -> list[Match]:
    """Pair one column's entries into matches."""
    own = entries.get(band.index, [])
    own_markers = sorted(markers.get(band.index, []), key=lambda m: m.top)
    later = entries.get(band.index + 1, [])

    if len(own) < 2:
        return []

    # A column with no match numbers, nothing after it and no scores is not a
    # round at all: it is the list of archers who came through the last round
    # drawn on this page, printed so the bracket reads as a whole. Scores mean
    # a match was shot here - the final often carries neither a match number
    # nor a column after it, and dropping it would lose every gold and bronze
    # match in the document.
    if not own_markers and not later and not any(entry.score for entry in own):
        return []

    # The seeding, where the column prints a whole one, settles the pairing
    # without reference to vertical order - see _pair_by_seeding.
    seeded_pairs = _pair_by_seeding(band, own)
    if seeded_pairs is not None:
        paired = {id(entry) for pair in seeded_pairs for entry in pair}
        stray = [entry for entry in own if id(entry) not in paired]
        matches = _build(seeded_pairs, band, own_markers, later, page)
        if stray and matches:
            matches[0].warnings.append(
                f"the {band.round.label!r} column was paired by its seeding, which "
                f"left {len(stray)} entry/entries unaccounted for: "
                + ", ".join(repr(entry.name) for entry in stray[:4])
            )
        return matches

    if len(own) % 2:
        own = _without_unopposed(own, own_markers)

    if len(own) % 2 or len(own) < 2:
        original = entries.get(band.index, [])
        page.problems.append(
            f"the {band.round.label!r} column has {len(original)} archer(s), which "
            f"cannot be paired into matches (first: {original[0].name!r}, last: "
            f"{original[-1].name!r})"
        )
        return []

    pairs = [(own[i], own[i + 1]) for i in range(0, len(own), 2)]
    return _build(pairs, band, own_markers, later, page)
