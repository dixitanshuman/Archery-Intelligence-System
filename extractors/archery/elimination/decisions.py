"""Identifications an operator has made by hand.

Some names cannot be resolved from a document. Two archers called Khushi Kumari
shot Recurve Women Sub Junior in the same competition; two called Devansh Singh
are on the national roster. A bracket prints a name and a unit and nothing else,
so no rule can separate them - and the project's standing instruction is that an
ambiguous name gets no identifier rather than a guess.

That leaves a decision for a person, and this is where it is recorded. The file
is the operator's, not the extractor's: each row names an archer as a bracket
spells them and the AAI id they are, optionally narrowed to one bow style and
gender, and it is consulted before anything else. A decision therefore survives
re-extraction, and the reasoning behind it survives in the ``note`` column
rather than in somebody's memory.

    ==================== ====================================================
    ``name``             the name as the bracket prints it
    ``aai_id``           the identifier it stands for
    ``event_name``       optional - ``Recurve``/``Compound`` to narrow it
    ``gender``           optional - ``Men``/``Women`` to narrow it
    ``action``           optional - ``drop`` to exclude this archer's matches
    ``note``             why, for whoever reads this in a year
    ==================== ====================================================

A blank ``event_name`` or ``gender`` matches everything, so the common case -
"this name always means this archer" - is one row with two cells filled in.

``action`` covers the other decision an operator makes about a name they cannot
identify: leave the match in the data without an identifier, or take it out.
A row marked ``drop`` removes every match the archer appears in, and needs no
``aai_id`` - it is a statement that the row should not be there, which is why
it is recorded here beside the identifications rather than applied by hand to
a workbook that the next run would rebuild.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from openpyxl import load_workbook

from extractors.archery.elimination.roster import roster_key
from utils.logger import get_logger
from utils.names import name_tokens
from utils.paths import long_path, path_exists

logger = get_logger(__name__)

__all__ = [
    "Decisions",
    "load_decisions",
    "DECISION_COLUMNS",
    "ACTION_DROP",
    "PageMatch",
    "ScoreCorrection",
    "PAGE_SHEET",
    "SCORE_SHEET",
    "SCORE_COLUMNS",
]

DECISION_COLUMNS: Final[tuple[str, ...]] = (
    "name",
    "aai_id",
    "event_name",
    "gender",
    "action",
    "note",
)

#: The one value ``action`` takes today: exclude this archer's matches.
ACTION_DROP: Final[str] = "drop"

#: What a row is filed under when it names no bow style or gender: matches any.
_ANY: Final[str] = ""


def _key(name: str) -> str:
    """A name in the form two spellings of it agree on.

    Compared on its parts rather than as a string so that ``KHUSHI KUMARI``,
    ``Khushi Kumari`` and ``Khushi  Kumari`` are one entry, which is how these
    documents vary. Nothing looser: a decision is a statement about one archer
    and must not spread to a similar name on its own.
    """
    return " ".join(sorted(name_tokens(name)))


#: The sheet a score correction is written on, and its columns.
SCORE_SHEET: Final[str] = "Score Corrections"
SCORE_COLUMNS: Final[tuple[str, ...]] = (
    "source_file",
    "page",
    "archer",
    "opponent",
    "score",
    "shoot_off",
    "note",
)


@dataclass(frozen=True, slots=True)
class ScoreCorrection:
    """One archer's score in one match, as the operator says it should read."""

    source_file: str
    page: int
    archer: str
    #: Who they were shooting against. One page prints the same archer in
    #: several matches - the main draw, the lower bracket and a place decider -
    #: so the archer alone names three matches and a correction meant for one
    #: of them lands in all three. The opponent is what makes it a single
    #: match.
    opponent: str
    score: int | None
    shoot_off: str

    def applies_to(
        self, source_name: str, page: int, name: str, against: str
    ) -> bool:
        """Whether this correction is about one match, and this side of it."""
        return (
            page == self.page
            and source_name.startswith(self.source_file)
            and _key(name) == _key(self.archer)
            and _key(against) == _key(self.opponent)
        )


#: The sheet a whole page's matches are restated on, and its columns.
PAGE_SHEET: Final[str] = "Page Matches"
PAGE_COLUMNS: Final[tuple[str, ...]] = (
    "source_file",
    "page",
    "round",
    "bracket",
    "archer1",
    "unit1",
    "score1",
    "archer2",
    "unit2",
    "score2",
    "winner",
    "note",
)


@dataclass(frozen=True, slots=True)
class PageMatch:
    """One match on a page the operator has restated by hand.

    A score correction repairs a number and a decision repairs an identity, but
    neither can repair a *pairing*, and on the scanned document in this corpus
    that is what goes wrong: two archers' lines merge into one, so a row reads
    ``Deepak Kumar Prince Rajput`` against somebody else and the two real
    matches behind it are both lost. No rule recovers that - the page has to be
    read by a person and written down.

    Any row for a page replaces **every** match read from that page, because a
    half-corrected page is worse than either: the corrected matches would sit
    beside the mis-paired ones they contradict.
    """

    source_file: str
    page: int
    #: The heading the page prints over the column - ``1/8 EL``, ``Semi Final``
    #: - not the round it works out to. The same parser reads it as reads the
    #: page, so a restated match is labelled by exactly the same rules as one
    #: that was read.
    round_name: str
    #: ``Main`` or ``Placement``. A ranking tournament prints both halves of
    #: its draw in one column, so the heading alone cannot say which a match
    #: is, and the two are labelled differently in the output.
    bracket: str
    archer1: str
    unit1: str
    score1: str
    archer2: str
    unit2: str
    score2: str
    winner: str

    def applies_to(self, source_name: str, page: int) -> bool:
        return page == self.page and source_name.startswith(self.source_file)

    @property
    def is_placement(self) -> bool:
        """Whether this match decides places rather than advancing the draw."""
        return self.bracket.strip().casefold().startswith("plac")


@dataclass(slots=True)
class Decisions:
    """Hand-made identifications, by name and optionally by category."""

    #: ``(name key, bow, gender) -> aai id``. Bow and gender may be ``_ANY``.
    entries: dict[tuple[str, str, str], str] = field(default_factory=dict)
    notes: dict[tuple[str, str, str], str] = field(default_factory=dict)
    #: Names whose matches are to be left out altogether, keyed like *entries*.
    dropped: set[tuple[str, str, str]] = field(default_factory=set)
    #: Scores the operator has corrected by hand, in the order they were read.
    corrections: list[ScoreCorrection] = field(default_factory=list)
    #: Whole pages the operator has restated, keyed by (file prefix, page).
    pages: list[PageMatch] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (
            self.entries or self.dropped or self.corrections or self.pages
        )

    def page_matches(self, source_name: str, page: int) -> list["PageMatch"]:
        """Every match the operator restated for one page of one document."""
        return [row for row in self.pages if row.applies_to(source_name, page)]

    def restated_pages(self, source_name: str) -> set[int]:
        """The pages of *source_name* the operator has restated."""
        return {
            row.page for row in self.pages if source_name.startswith(row.source_file)
        }

    def is_dropped(self, name: str, event_name: str = "", gender: str = "") -> bool:
        """Whether an operator asked for this archer's matches to be left out."""
        key = _key(name)
        if not key:
            return False
        bow, women = roster_key(event_name, gender)
        return any(
            (key, *scope) in self.dropped
            for scope in ((bow, women), (bow, _ANY), (_ANY, women), (_ANY, _ANY))
        )

    def lookup(self, name: str, event_name: str = "", gender: str = "") -> str:
        """The id an operator gave this name, or ``""``.

        The most specific row wins: one naming both a bow style and a gender
        before one naming a bow style, before one naming neither.
        """
        key = _key(name)
        if not key:
            return ""
        bow, women = roster_key(event_name, gender)
        for scope in ((bow, women), (bow, _ANY), (_ANY, women), (_ANY, _ANY)):
            found = self.entries.get((key, *scope))
            if found:
                return found
        return ""


def load_decisions(path: Path) -> Decisions:
    """Read the decisions workbook, or return an empty set of them.

    A missing file is the normal state of a fresh checkout and is not an error:
    without it every name is resolved by the ordinary rules, and the ambiguous
    ones are reported as ambiguous.
    """
    decisions = Decisions()
    if not path_exists(path):
        logger.debug("No hand-made identifications at %s", path)
        return decisions

    try:
        workbook = load_workbook(long_path(path), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - never block extraction on this
        logger.warning("Could not read %s: %s", path.name, exc)
        return decisions

    try:
        sheet = workbook[workbook.sheetnames[0]]
        rows = sheet.iter_rows(values_only=True)
        header = [str(value or "").strip().casefold() for value in next(rows, ())]
        if "name" not in header or "aai_id" not in header:
            logger.warning(
                "%s has no 'name'/'aai_id' columns; ignoring it", path.name
            )
            return decisions

        index = {column: position for position, column in enumerate(header)}
        for row in rows:
            name = _cell(row, index.get("name"))
            aai_id = _cell(row, index.get("aai_id"))
            action = _cell(row, index.get("action")).casefold()
            if not name or not (aai_id or action):
                continue
            bow, women = roster_key(
                _cell(row, index.get("event_name")), _cell(row, index.get("gender"))
            )
            # An unstated bow style or gender matches everything, which
            # roster_key cannot express - it always names one of each.
            bow = bow if _cell(row, index.get("event_name")) else _ANY
            women = women if _cell(row, index.get("gender")) else _ANY
            key = (_key(name), bow, women)
            decisions.notes[key] = _cell(row, index.get("note"))
            if action == ACTION_DROP:
                decisions.dropped.add(key)
                continue
            decisions.entries[key] = aai_id
        if SCORE_SHEET in workbook.sheetnames:
            _read_corrections(workbook[SCORE_SHEET], decisions)
        if PAGE_SHEET in workbook.sheetnames:
            _read_page_matches(workbook[PAGE_SHEET], decisions)
    finally:
        workbook.close()

    logger.info(
        "%d hand-made identification(s), %d exclusion(s) and %d score "
        "correction(s) from %s",
        len(decisions.entries),
        len(decisions.dropped),
        len(decisions.corrections),
        path.name,
        extra={"event": "elimination.decisions_loaded"},
    )
    return decisions


def _read_corrections(sheet, decisions: "Decisions") -> None:
    """Fill in ``decisions.corrections`` from the score-correction sheet."""
    rows = sheet.iter_rows(values_only=True)
    header = [str(value or "").strip().casefold() for value in next(rows, ())]
    if "archer" not in header or "page" not in header:
        logger.warning("the %s sheet has no 'archer'/'page' columns", SCORE_SHEET)
        return

    index = {column: position for position, column in enumerate(header)}
    for row in rows:
        archer = _cell(row, index.get("archer"))
        opponent = _cell(row, index.get("opponent"))
        page = _cell(row, index.get("page"))
        if not archer or not opponent or not page.isdigit():
            continue
        score = _cell(row, index.get("score"))
        decisions.corrections.append(
            ScoreCorrection(
                source_file=_cell(row, index.get("source_file")),
                page=int(page),
                archer=archer,
                opponent=opponent,
                score=int(score) if score.isdigit() else None,
                shoot_off=_cell(row, index.get("shoot_off")),
            )
        )


def _read_page_matches(sheet, decisions: Decisions) -> None:
    """Read whole pages the operator has restated by hand."""
    rows = sheet.iter_rows(values_only=True)
    header = [str(value or "").strip().casefold() for value in next(rows, ())]
    if "page" not in header or "archer1" not in header:
        logger.warning("the %s sheet has no 'page'/'archer1' columns", PAGE_SHEET)
        return

    index = {column: position for position, column in enumerate(header)}
    for row in rows:
        page = _cell(row, index.get("page"))
        archer1 = _cell(row, index.get("archer1"))
        archer2 = _cell(row, index.get("archer2"))
        if not page.isdigit() or not archer1 or not archer2:
            continue
        decisions.pages.append(
            PageMatch(
                source_file=_cell(row, index.get("source_file")),
                page=int(page),
                round_name=_cell(row, index.get("round")),
                bracket=_cell(row, index.get("bracket")),
                archer1=archer1,
                unit1=_cell(row, index.get("unit1")),
                score1=_cell(row, index.get("score1")),
                archer2=archer2,
                unit2=_cell(row, index.get("unit2")),
                score2=_cell(row, index.get("score2")),
                winner=_cell(row, index.get("winner")),
            )
        )
    if decisions.pages:
        logger.info(
            "%d match(es) restated by hand across %d page(s)",
            len(decisions.pages),
            len({(row.source_file, row.page) for row in decisions.pages}),
        )


def _cell(row: tuple, position: int | None) -> str:
    if position is None or position >= len(row):
        return ""
    value = row[position]
    return "" if value is None else " ".join(str(value).split())
