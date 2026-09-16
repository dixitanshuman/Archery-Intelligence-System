"""The elimination output schema.

One row per match, because a match is the smallest thing that actually happened
and everything else is derived from it. A per-athlete table would double every
row and then need reconciling; a per-round summary would throw away the
opponent, which is what makes a result mean anything.

:data:`SPECIFIED_COLUMNS` is the schema the operator gave: same columns, same
order, same names, with the two shoot-off columns regularised to one spelling
at their request. That block alone is written to the elimination master.
Everything else lives in :data:`ADDITIONAL_COLUMNS`, which stays on the record
and reaches the per-document workbook but not the master.

**The ``Round`` column carries the half of the draw as well as the stage.** The
main bracket reads ``R64``, ``R32``, ``R16``, ``Quarter``, ``Semi``, ``Final``.
A match in the classification bracket says which places it decided instead -
``3rd-4th`` for the bronze match, then ``5th-6th`` and ``7th-8th``; every
other match in the losing half is ``Lower bracket``. A national
ranking tournament ranks every archer from 1 to 16, so most of its matches are
in that half of the draw, and this is how the column shows it. The documents
print World Archery's fractions (``1/8 EL`` is the round of sixteen, not of
eight); what the page said is kept in ``Round Label``.

**Which uncontested matches are written depends on the bow**, by the operator's
rule of 2026-08-19. A bye is a line in the draw with nobody in it; a walkover is
an archer marked DNS or absent, whose opponent advanced without drawing a bow.

*Recurve* byes and walkovers are **not written**. A row for one would put a win
on a record for turning up and divide every win rate by the wrong number. They
are counted and reported instead.

*Compound* byes and walkovers **are written**, with the absent archer scored
:data:`~extractors.archery.elimination.suspect.ABSENTEE_SCORE` - zero. A
compound record is read as totals rather than wins, so the match belongs in the
table and the zero says plainly that nobody shot on that target.

The columns are chosen so the analytics named in the brief are arithmetic over
this table rather than a second extraction:

============================== ==================================================
win/loss, match win %          count rows where ``winner`` is the athlete
round reached                  ``max(Round Order)`` over the athlete's rows;
                               ``Round`` itself says which places a
                               classification match decided
performance against seeds      the opponent's ``seed1`` / ``seed2``
close matches                  ``Margin``, and the shoot-off columns
shoot-off record               ``shoot-off`` with ``Decided By``
head-to-head                   group by the two names
knockout progression           ``Round Order`` ordered within a competition
pressure performance           medal and shoot-off rows against the same
                               athlete's ordinary rows
============================== ==================================================

Two conventions are worth stating because they are what make those sums safe.

**Archer 1 is the upper line of the bracket, not the winner.** Sorting by
outcome would make "how does this archer do as the lower seed" unanswerable.
``winner`` and ``loser`` name the result separately.

**A missing value is empty, never zero.** These documents genuinely omit
scores - one whole competition prints its brackets with none at all - and a
zero would be read as a shut-out. ``Result Type`` says which case a row is.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final, Mapping, Sequence

from core.models import ExtractedRecord, FieldSource, FieldValue
from extractors.archery.document_header import DocumentHeader
from extractors.archery.elimination.bracket import (
    Marker,
    WINNER_ADVANCED,
    WINNER_BYE,
    WINNER_SCORE,
    WINNER_SHOOT_OFF,
    WINNER_PLACED,
    WINNER_SET_POINTS,
    WINNER_STAR,
    WINNER_WALKOVER,
    Entry,
    Match,
    Score,
)
from extractors.archery.elimination.reader import (
    CategoryBracket,
    EliminationData,
    category_label,
)
from extractors.archery.elimination.decisions import Decisions
from extractors.archery.elimination.roster import ProfileRoster
from extractors.archery.elimination.suspect import ABSENTEE_SCORE, is_compound
from extractors.archery.elimination.tokens import MAX_SET_POINTS
from extractors.archery.elimination.rounds import FINAL_ORDER
from extractors.archery.headings import COMPOUND, RECURVE
from utils.helpers import sha256_text
from utils.names import search_roster

__all__ = [
    "MATCH_RECORD_TYPE",
    "PLACING_RECORD_TYPE",
    "MATCH_COLUMNS",
    "PLACING_COLUMNS",
    "AthleteIndex",
    "build_index",
    "numbering_plan",
    "drop_misplaced_numbers",
    "fill_missing_numbers",
    "mark_lower_bracket",
    "correct_event",
    "build_records",
    "SCORING_SET_POINTS",
    "SCORING_CUMULATIVE",
]

MATCH_RECORD_TYPE: Final[str] = "Eliminations"
PLACING_RECORD_TYPE: Final[str] = "Elimination Ranks"

PHASE: Final[str] = "Individual Elimination"

SCORING_SET_POINTS: Final[str] = "Set Points"
SCORING_CUMULATIVE: Final[str] = "Cumulative"

BRACKET_MAIN: Final[str] = "Main"
BRACKET_CLASSIFICATION: Final[str] = "Classification"

RESULT_MATCH: Final[str] = "Match"
RESULT_BYE: Final[str] = "Bye"
RESULT_WALKOVER: Final[str] = "Walkover"
RESULT_UNDECIDED: Final[str] = "Undecided"

#: What the Round column says for a match in the losing half of the draw
#: that did not itself decide a pair of places.
LOWER_BRACKET: Final[str] = "Lower bracket"

_MEDALS: Final[dict[int, str]] = {1: "Gold", 2: "Silver", 3: "Bronze"}

#: How each winner-decision reads in the output.
_DECIDED_BY: Final[dict[str, str]] = {
    WINNER_ADVANCED: "Advanced in bracket",
    WINNER_STAR: "Shoot-off (marked)",
    WINNER_SHOOT_OFF: "Shoot-off",
    WINNER_SCORE: "Score",
    WINNER_BYE: "Bye",
    WINNER_WALKOVER: "Walkover",
    WINNER_SET_POINTS: "Set points",
    WINNER_PLACED: "Printed placing",
}

#: The columns the operator specified, in the order and spelling they gave.
#: This block leads every row and is the shape any downstream reader should
#: expect; nothing is inserted into it or renamed inside it.
SPECIFIED_COLUMNS: Final[tuple[str, ...]] = (
    "Comp_Name",
    "Comp_Date",
    "Venue",
    "Gender",
    "Event Distance",
    "Event Level",
    "Event Name",
    "Round",
    "aai-id1",
    "archer1",
    "aai-id2",
    "archer2",
    "score 1",
    "score 2",
    "shoot-off",
    "shoot-off archer1",
    "shoot-off archer2",
    "aai-winner",
    "winner",
)

#: Working columns. These are computed and kept on the record - the
#: per-document workbook shows them, and the validator and any future analysis
#: can read them - but they are **not** written to the elimination master,
#: which carries the specified schema alone. Each one exists to answer a
#: question about the extraction rather than about the archery: which page a
#: row came from, how the winner was established, what the document actually
#: printed where the ``Round`` column now says ``3rd-4th``.
ADDITIONAL_COLUMNS: Final[tuple[str, ...]] = (
    "aai-loser",
    "loser",
    "Category",
    "Round Label",
    "Round Order",
    "Bracket",
    "Match Title",
    "Match No",
    "Match Index",
    "Match Key",
    "unit1",
    "unit2",
    "seed1",
    "seed2",
    "Match Score",
    "Margin",
    "Scoring System",
    "Set Scores",
    "Decided By",
    "Result Type",
    "Bye",
    "Phase",
    "Page",
    "Remarks",
)

MATCH_COLUMNS: Final[tuple[str, ...]] = SPECIFIED_COLUMNS + ADDITIONAL_COLUMNS

PLACING_COLUMNS: Final[tuple[str, ...]] = (
    "Comp_Name",
    "Comp_Date",
    "Venue",
    "Phase",
    "Event Name",
    "Event Level",
    "Event Distance",
    "Gender",
    "Category",
    "Position",
    "Athlete Name",
    "AAI ID",
    "Medal",
    "Page",
)

#: Columns carrying competition metadata rather than per-match data. They are
#: written once as document fields and merged onto every row, exactly as the
#: qualification extractor does.
DOCUMENT_COLUMNS: Final[tuple[str, ...]] = ("Comp_Name", "Comp_Date", "Venue")


# ---------------------------------------------------------------------------
# Putting an AAI id on a bracket name
# ---------------------------------------------------------------------------


def _rank_spans(totals: Mapping[str, float]) -> dict[str, tuple[int, int]]:
    """Where each archer can sit in a qualification ranking, as ``(first, last)``.

    A span rather than a rank because these tables print a total and nothing
    else. Archery separates equal totals by the count of tens and then of Xs,
    which is not in the data, so two archers on 653 in a field where eleven
    scored higher are 12th and 13th in some order and each spans ``(12, 13)``.
    A caller that needs certainty checks that only one candidate's span covers
    the number it is looking for.

    >>> _rank_spans({"a": 670, "b": 653, "c": 653, "d": 600})
    {'a': (1, 1), 'b': (2, 3), 'c': (2, 3), 'd': (4, 4)}
    """
    scores = list(totals.values())
    spans: dict[str, tuple[int, int]] = {}
    for archer, total in totals.items():
        better = sum(1 for other in scores if other > total)
        same = sum(1 for other in scores if other == total)
        spans[archer] = (better + 1, better + same)
    return spans


@dataclass(frozen=True, slots=True)
class Resolution:
    """The outcome of looking one bracket name up in the entry list."""

    aai_id: str
    note: str = ""
    #: The name matched several archers. A wider search cannot help with that -
    #: it can only add more of them - so the lookup stops here.
    ambiguous: bool = False
    #: The name the archer was found under, when it is not the one the bracket
    #: printed - a name with its unit run onto the end resolves to the name
    #: without it, and the shorter one is the archer's.
    name: str = ""


class AthleteIndex:
    """Finds the AAI id for an archer named in a bracket.

    Brackets print a name and a unit and no identifier, so the id has to come
    from the qualification rows of the *same document*, where it is known. The
    lookup is scoped to the category, because two archers sharing a name is
    precisely what the id exists to resolve and the category narrows the field
    before the name is compared at all.

    Matching uses :func:`utils.names.search_roster`, the same rules the rating
    engine uses to decide whether two spellings are one archer, so an id
    assigned here agrees with the rest of the project by construction. Where
    the search returns more than one candidate the id is left empty and the
    ambiguity is recorded - guessing would file a match under the wrong archer.

    **Except where the seed settles it.** The number a bracket prints in front
    of an archer in its opening column is their qualification rank, so two
    archers of the same name in one draw are still two different numbers: the
    41st Sub-Junior Championship draws a Khushi Kumari who qualified 12th and a
    Khushi Kumari who qualified 45th. Ranking the category's qualification
    totals turns that number back into an identifier.

    Ties are why the rank is a *span* rather than a number. Two archers on 653
    are separated by their count of tens, which these tables do not print, so
    each of them could be 12th or 13th and the span says so. A candidate is
    accepted when the seed falls inside its span and inside no other
    candidate's - the tie itself never decides anything.
    """

    def __init__(
        self,
        by_category: Mapping[str, Mapping[str, str]],
        roster: ProfileRoster | None = None,
        document_ids: Mapping[str, str] | None = None,
        decisions: Decisions | None = None,
        qualification_totals: Mapping[str, Mapping[str, float]] | None = None,
    ) -> None:
        self._by_category = {
            key: dict(value) for key, value in by_category.items() if value
        }
        self._all: dict[str, str] = {}
        for entries in by_category.values():
            self._all.update(entries)
        # Every id printed anywhere in the document, including the tables
        # extraction skipped. Searched before the national roster, because a
        # name that repeats across the country usually appears once here.
        self._document = dict(document_ids or {})
        self._roster = roster or ProfileRoster()
        # Identifications an operator made by hand, which outrank everything
        # below: they exist precisely because the rules could not decide.
        self._decisions = decisions or Decisions()
        # Where each archer can sit in their category's qualification ranking,
        # which is what a bracket's seed number names.
        self._spans = {
            category: _rank_spans(totals)
            for category, totals in (qualification_totals or {}).items()
        }
        self._cache: dict[tuple[str, str, int | None], Resolution] = {}

    @property
    def is_empty(self) -> bool:
        return not self._all

    def is_dropped(self, category: str, name: str) -> bool:
        """Whether an operator asked for this archer's matches to be left out."""
        bow, gender, _ = _split_category(category)
        return self._decisions.is_dropped(name, bow, gender)

    def resolve(self, category: str, name: str, seed: int | None = None) -> Resolution:
        """The archer's id, or an empty id and the reason there is none.

        *seed* is the number the bracket printed in front of this appearance -
        their qualification rank - and is used only to separate two archers who
        share a name.
        """
        key = (category, name.casefold(), seed)
        if key in self._cache:
            return self._cache[key]
        self._cache[key] = self._resolve(category, name, seed)
        return self._cache[key]

    def _resolve(self, category: str, name: str, seed: int | None = None) -> Resolution:
        bow, gender, _ = _split_category(category)
        decided = self._decisions.lookup(name, bow, gender)
        if decided:
            return Resolution(decided, "identified by hand")

        found = self._look_up(category, name, seed)
        if found.aai_id or found.ambiguous:
            return found

        # A name nobody has heard of is often a name with a unit run onto the
        # end of it - "Kongbrailatpam Punanda Sharma Manipur". The unit is
        # normally split off by the state names the document prints in its own
        # column, but an archer who is the only entrant from their state, and
        # whose every appearance is glued, leaves that column with nothing to
        # learn from. Dropping the last word and searching again recovers them,
        # and only a single, unambiguous hit is accepted - so a real last name
        # cannot be traded for the wrong archer.
        trimmed = _without_last_word(name)
        if trimmed:
            retry = self._look_up(category, trimmed)
            if retry.aai_id:
                note = retry.note or "name matched by exact"
                return Resolution(
                    retry.aai_id,
                    f"{note}, after dropping {name.split()[-1]!r}",
                    name=trimmed,
                )
        return found

    def _look_up(self, category: str, name: str, seed: int | None = None) -> Resolution:
        # The seed is a rank within one category, so it can only separate
        # archers inside that category - never across the whole document.
        spans = self._spans.get(category, {})

        # The document's own entry list first: a few hundred archers who
        # demonstrably shot here, which is a far safer field to match a bare
        # name against than a national roster of twelve thousand.
        entries = self._by_category.get(category)
        if entries:
            found = self._search(
                entries, name, scope=f"the {category} entry list", seed=seed, spans=spans
            )
            if found.aai_id or found.ambiguous:
                return found
        if self._all:
            # A bracket occasionally spells a category differently from the
            # table that fed it, so a miss inside the category is retried
            # across the document's qualification rows.
            wider = self._search(
                self._all, name, scope="this document's results", seed=seed, spans=spans
            )
            if wider.aai_id or wider.ambiguous:
                return wider

        if self._document:
            # Every id printed anywhere in the document, including the tables
            # extraction skipped and the entry list of a document that prints
            # no results at all.
            listed = self._search(self._document, name, scope="this document")
            if listed.aai_id or listed.ambiguous:
                return listed

        return self._from_roster(category, name)

    def _from_roster(self, category: str, name: str) -> Resolution:
        """Fall back to the national roster, narrowed by bow style and gender."""
        if self._roster.is_empty:
            return Resolution("", "" if not self._all else f"{name!r} is not in this document")

        bow, gender, _ = _split_category(category)
        group = self._roster.for_category(bow, gender)
        found = (
            self._search(group, name, scope=f"the {bow} {gender} roster")
            if group
            else Resolution("", f"the roster lists no {bow} {gender} archers")
        )

        if not found.aai_id and not found.ambiguous:
            # The roster records one bow style per archer and it is not always
            # the one they shot here - archers shoot both, and a profile can be
            # years old. Gender is reliable where bow style is not, so a miss
            # is retried across the same gender before it is given up on.
            wider = self._roster.for_gender(gender)
            if wider and wider != group:
                found = self._search(wider, name, scope=f"the {gender}'s roster")

        if found.aai_id and found.note:
            return Resolution(found.aai_id, f"{found.note}, from the athlete roster")
        return found

    @staticmethod
    def _search(
        roster: Mapping[str, str],
        name: str,
        *,
        scope: str,
        seed: int | None = None,
        spans: Mapping[str, tuple[int, int]] | None = None,
    ) -> Resolution:
        tier, hits = search_roster(name, dict(roster))
        if len(hits) == 1:
            return Resolution(hits[0], "" if tier == "exact" else f"name matched by {tier}")
        if len(hits) > 1 and seed is not None and spans:
            # Two archers of one name, and the bracket printed a qualification
            # rank. Only one of them can have finished there.
            fits = [
                hit
                for hit in hits
                if hit in spans and spans[hit][0] <= seed <= spans[hit][1]
            ]
            if len(fits) == 1:
                return Resolution(
                    fits[0],
                    f"{name!r} names {len(hits)} archers in {scope}; seed {seed} is the "
                    "qualification rank of exactly one of them",
                )
        if len(hits) > 1:
            names = ", ".join(f"{hit} ({roster[hit]})" for hit in hits[:4])
            return Resolution(
                "",
                f"{name!r} matches {len(hits)} archers in {scope}: {names}",
                ambiguous=True,
            )
        return Resolution("", f"{name!r} is not in {scope}")


# ---------------------------------------------------------------------------
# Building the records
# ---------------------------------------------------------------------------


def _field(value: object, page: int, *, reasoning: str = "", confidence: float = 1.0) -> FieldValue:
    return FieldValue(
        value=value,
        confidence=confidence,
        reasoning=reasoning,
        source=FieldSource(strategy="elimination-bracket", page=page),
    )


#: The share of a bracket's scores that must agree before they are allowed to
#: overrule its heading. Well short of everything, because a page carries the
#: odd misread; well clear of half, because a genuine disagreement is not a
#: near-run thing - a recurve bracket's scores are single digits and a
#: compound's are three, and the two do not overlap.
_SCORE_MAJORITY: Final[float] = 0.9


def _event_from_scores(bracket: CategoryBracket) -> tuple[str, int, int]:
    """The bow style this bracket's own scores show, with the counts behind it.

    Recurve is scored in set points - a single digit, seven at most - and
    compound out of 150. Nothing else in a bracket separates the two so
    cleanly, which makes the scores the best evidence of what was shot.
    """
    values = [
        entry.score.value
        for match in bracket.matches
        for entry in (match.a, match.b)
        if entry.score is not None and entry.score.value is not None
    ]
    if not values:
        return "", 0, 0
    cumulative = sum(1 for value in values if value > MAX_SET_POINTS)
    sets = len(values) - cumulative
    if cumulative >= len(values) * _SCORE_MAJORITY:
        return COMPOUND, cumulative, sets
    if sets >= len(values) * _SCORE_MAJORITY:
        return RECURVE, cumulative, sets
    return "", cumulative, sets


def correct_event(bracket: CategoryBracket) -> str:
    """Set the bracket's bow style from its scores, and say so if it changed.

    A page that heads none of its brackets leaves each one taking the category
    of the page before it, and the Sundernagar document does exactly that: four
    Cadet compound draws inherit a recurve heading, and their perfectly ordinary
    totals of 133 to 149 then read as impossible set points. Eighty-four
    matches, every one of them correct, presented as bad data.

    So where the scores disagree with the heading, the scores win. They are the
    record of what was shot; the heading is a label that this document did not
    print. The correction is returned as a note rather than made quietly,
    because relabelling a bracket is a claim worth being able to check.
    """
    inferred, cumulative, sets = _event_from_scores(bracket)
    if not inferred or inferred == bracket.heading.event_name:
        return ""
    was = bracket.heading.event_name
    bracket.heading = replace(bracket.heading, event_name=inferred)
    bracket.label = category_label(bracket.heading)
    return (
        f"{bracket.label}: the heading made this a {was} bracket, but "
        f"{cumulative} of {cumulative + sets} scores are cumulative totals and "
        f"{sets} are set points, so it has been read as {inferred}"
    )


def _scoring_system(bracket: CategoryBracket) -> tuple[str, str]:
    """How this category's matches are scored, and any note about it.

    The rule is the bow style: **recurve is scored in set points, compound out
    of 150.** By the time this is asked the bow style has already been checked
    against the scores by :func:`correct_event`, so what is left to report is
    the odd value that disagrees with an otherwise consistent bracket - a
    misread cell rather than a mislabelled draw.
    """
    system = (
        SCORING_CUMULATIVE
        if bracket.heading.event_name == COMPOUND
        else SCORING_SET_POINTS
    )
    values = [
        entry.score.value
        for match in bracket.matches
        for entry in (match.a, match.b)
        if entry.score is not None and entry.score.value is not None
    ]
    if not values:
        return system, ""

    highest, lowest = max(values), min(values)
    if system == SCORING_SET_POINTS and highest > MAX_SET_POINTS:
        return system, (
            f"{bracket.label} is a recurve bracket, which is scored in set points, "
            f"but a score of {highest} was read"
        )
    if system == SCORING_CUMULATIVE and lowest <= MAX_SET_POINTS:
        return system, (
            f"{bracket.label} is a compound bracket, which is scored out of 150, "
            f"but a score of {lowest} was read"
        )
    return system, ""


def _score_text(entry: Entry) -> str:
    if entry.score is None:
        return ""
    if entry.score.value is None:
        return entry.score.describe()
    return str(entry.score.value)


def _shoot_off(entry: Entry) -> str:
    return entry.score.shoot_off if entry.score and entry.score.shoot_off else ""


def _result_type(match: Match) -> str:
    if match.is_bye:
        return RESULT_BYE
    if match.is_walkover:
        return RESULT_WALKOVER
    return RESULT_MATCH if match.winner is not None else RESULT_UNDECIDED


def _ordinal(number: int) -> str:
    """``1st``, ``2nd``, ``3rd``, ``4th`` …"""
    if number % 100 in (11, 12, 13):
        return f"{number}th"
    return f"{number}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th') }"


def _settle_from_placings(match: Match, positions: Mapping[str, int]) -> None:
    """Settle a one-score placement match from the places printed beside it.

    The reader gives a match with one score read to the archer holding it -
    right when the other archer never turned up, a guess when their number
    simply did not come off the page. A placement match is where that guess
    stands alone, because nobody is reprinted to its right. But the page
    prints the finishing places beside it, and of two archers placed side by
    side the better place is the win. Checked against the PDFs on 2026-09-16,
    the guess was wrong three times in compound: Puri 2025 13th-14th and
    Vijayawada 2026 3rd-4th and 5th-6th.

    Only that guess is revisited. A real no-show (DNS) stays a walkover, and a
    winner the bracket advanced or the scores decided is left alone. The two
    places must be a pair one match decides - as :func:`_placing_pair` reads
    it - or nothing changes.
    """
    if match.winner_source != WINNER_WALKOVER:
        return
    a, b = match.a, match.b
    if a.did_not_start or b.did_not_start:
        return
    a_value = a.score.value if a.score else None
    b_value = b.score.value if b.score else None
    if (a_value is None) == (b_value is None):
        return
    if not _placing_pair(match, positions):
        return
    a_place = positions[a.name.casefold()]
    b_place = positions[b.name.casefold()]
    placed = a if a_place < b_place else b
    if placed is not match.winner:
        match.warnings.append(
            f"one score was read and the win had gone to {match.winner.name!r}; "
            f"the page places {placed.name!r} {_ordinal(min(a_place, b_place))}, "
            "so the win is theirs")
        match.winner = placed
    match.winner_source = WINNER_PLACED


def _placing_pair(match: Match, positions: Mapping[str, int]) -> str:
    """``3rd-4th`` for a match whose two archers' final positions are known."""
    ranks = [
        positions[entry.name.casefold()]
        for entry in (match.a, match.b)
        if entry.name.casefold() in positions
    ]
    if len(ranks) != 2:
        return ""
    low, high = min(ranks), max(ranks)
    # A place decider separates two adjacent places, and the better of them is
    # always odd: places are decided in pairs, so a match settles 3rd and 4th
    # or 5th and 6th, never 4th and 5th. A pair that breaks either rule means
    # the ranking column was read incompletely, and a label like "5th-7th" or
    # "8th-9th" would describe a match that never happened - so the caller
    # falls back to the order the matches were drawn in instead.
    if high - low != 1 or low % 2 == 0:
        return ""
    if low == 1:
        # The match for first place is the final, and is called that.
        return "Final"
    return f"{_ordinal(low)}-{_ordinal(high)}"


@dataclass(frozen=True, slots=True)
class _Numbering:
    """A draw whose match numbers run straight through, round by round."""

    #: Archers in the draw.
    size: int
    #: Matches in each round - half the draw, since nobody sits out.
    per_round: int
    #: Rounds played, which is ``log2(size)``.
    rounds: int


#: The smallest draw worth reading this way. Below four archers there is no
#: lower bracket to tell apart from the main one.
_MIN_DRAW: Final[int] = 4


def numbering_plan(bracket: CategoryBracket) -> _Numbering | None:
    """Whether this bracket's match numbers themselves say what each round is.

    A national ranking tournament ranks every archer in the draw - 1 to 16 in a
    sixteen-archer event - and numbers its matches straight through rather than
    restarting each round. The numbering is then the most reliable statement of
    what a match was, better than the column it was printed in: an
    eight-archer draw prints the final, the 3rd-4th, the 5th-6th and the
    7th-8th all in one column headed "Finals", which is how a bracket comes to
    look as though it had four finals::

        16 archers  M#1-8 R16, M#9-12 quarter, M#13-16 lower, M#17-18 semi,
                    M#19-24 lower, M#25 final, M#26 3rd-4th, M#27 5th-6th …
         8 archers  M#1-4 quarter, M#5-6 semi, M#7-8 lower, M#9 final,
                    M#10 3rd-4th, M#11 5th-6th, M#12 7th-8th

    The draw size comes from the **first round**, which holds ``N/2`` matches
    numbered ``1`` upwards. It cannot come from the total: a category with only
    eight real entrants in a sixteen-archer draw simply never plays the
    lower-bracket matches that would rank 9th to 16th, so its numbers stop at
    28 rather than 32 and skip blocks in the middle.

    Two rules separate this shape from a straight knockout, which must not be
    read this way:

    **A number may not appear twice.** A draw that restarts its numbering each
    round repeats them.

    **The numbers must run past where a knockout would stop.** A knockout of
    ``N`` archers plays ``N - 1`` matches, ``N`` counting the bronze, and can
    never number one higher; a placement draw plays ``N/2`` in every one of its
    ``log2(N)`` rounds - 32 matches against 16 for sixteen archers. So a number
    above ``N`` is proof of a placement draw, and its absence leaves the
    bracket on its column headings, which is the right answer for a knockout
    whether it numbers its matches straight through (the Khelo India Games) or
    restarts them each round (a national championship).

    A missing marker is tolerated. Pages lose the odd one, and the round it
    belongs to still holds the right number of matches, so the size is taken
    from the matches drawn rather than the markers printed and the gap is
    filled afterwards by :func:`fill_missing_numbers`.
    """
    numbered = [match for match in bracket.matches if match.marker]
    if not numbered:
        return None

    numbers = [match.marker.number for match in numbered]  # type: ignore[union-attr]
    if len(set(numbers)) != len(numbers):
        # The same number twice means it counts targets or restarts each round,
        # not a single run through the draw.
        return None

    first_round = min(match.round.order for match in bracket.matches)
    opening = [m for m in bracket.matches if m.round.order == first_round]
    opening_numbers = [m.marker.number for m in opening if m.marker]
    if not opening_numbers:
        return None

    # Whichever is larger: a round with a marker missing still has its matches,
    # and a round with a match missing still has its highest marker.
    counted = max(len(opening), max(opening_numbers))

    # Both of those undercount when the *last* matches of the opening round are
    # byes, because a bye is never written: a sixteen-archer draw whose M#1, M#5
    # and M#8 were byes shows five matches numbered up to 7, which reads as a
    # draw of fourteen. A draw is a power of two, so the opening round is one
    # too, and rounding up recovers the size that was actually shot. Rounding is
    # safe because it only proposes a size - the checks below still reject it if
    # the numbers do not go on to fit that shape.
    per_round = 1 << max(0, counted - 1).bit_length()
    if set(opening_numbers) - set(range(1, per_round + 1)):
        return None

    size = per_round * 2
    if size < _MIN_DRAW:
        return None

    rounds = size.bit_length() - 1
    if max(numbers) > per_round * rounds:
        return None
    if max(numbers) <= size:
        # Fits inside a knockout and its bronze match, so nothing here says
        # this draw is anything more than that.
        return None
    return _Numbering(size=size, per_round=per_round, rounds=rounds)


#: The share of a bracket's match numbers that may be discarded as misplaced
#: before the whole scheme is treated as wrong for this layout. A stray marker
#: is a reading error; a third of them in the wrong block means the document
#: does not number its matches the way this code assumes.
_MISPLACED_LIMIT: Final[float] = 0.2


def drop_misplaced_numbers(bracket: CategoryBracket) -> int:
    """Discard a match number that contradicts the round it was printed in.

    Each round of a placement draw owns a block of consecutive numbers - 1 to 8,
    then 9 to 16, and so on - so a match drawn in the last column cannot be
    M#12. Where one is, the marker was tied to the wrong pairing: these pages
    print the number above the pair it labels, and a column that runs short
    leaves one hanging over its neighbour.

    Left alone a stray number does real damage in either of two ways. If it
    duplicates one already used, the whole bracket is disqualified from
    number-based rounds and falls back to its column headings, where the
    classification matches read as semi-finals. If it does not, the match it
    sits on is labelled with a round it was never in.

    Discarding is capped: past a fifth of the bracket the assumption itself is
    what is wrong, and nothing is touched.

    Returns how many were discarded, for the record.
    """
    rounds = sorted({match.round.order for match in bracket.matches})
    opening = [m for m in bracket.matches if m.round.order == rounds[0]]
    opening_numbers = [m.marker.number for m in opening if m.marker]
    if not opening_numbers:
        return 0

    per_round = max(len(opening), max(opening_numbers))
    size = per_round * 2
    if size < _MIN_DRAW or size & (size - 1):
        return 0
    if len(rounds) > size.bit_length() - 1:
        return 0

    numbered = [m for m in bracket.matches if m.marker]
    misplaced = []
    for position, order in enumerate(rounds, start=1):
        low, high = (position - 1) * per_round + 1, position * per_round
        misplaced += [
            m
            for m in bracket.matches
            if m.round.order == order
            and m.marker is not None
            and not low <= m.marker.number <= high
        ]

    if not misplaced or len(misplaced) > len(numbered) * _MISPLACED_LIMIT:
        return 0

    for match in misplaced:
        number = match.marker.number  # type: ignore[union-attr]
        match.marker = None
        match.warnings.append(
            f"M#{number} was printed against this pairing but belongs to another "
            f"round of the draw, so it has been discarded as a misread marker"
        )
    return len(misplaced)


def fill_missing_numbers(bracket: CategoryBracket, plan: _Numbering) -> int:
    """Give an unnumbered match the number its round has left for it.

    A page occasionally loses a match number - the marker sits where the
    reading cannot tie it to a pairing, or the document simply omits it. Once
    the draw is known that is recoverable without guessing, by either of two
    rules, and a match that neither rule settles is left alone with the label
    its column gives it.

    **One blank, one number unused.** Each round owns a block of consecutive
    numbers, so if a round has a single match without a number and its block a
    single number spare, there is only one possibility.

    **The round is printed in number order.** A bracket draws a round down the
    page in the order it numbers it, so where a round holds exactly as many
    matches as its block holds numbers, the two line up position for position.
    That is checked against every number the page *did* print before anything
    is filled in: if even one of them sits somewhere other than where the
    ordering says it should, the assumption is wrong for this layout and the
    rule declines. Where it holds, two or three gaps are as recoverable as one.

    Without this second rule a round with two blanks keeps neither number, and
    the matches fall back to their column heading - which in a placement draw
    is the heading of the main bracket, so lower-bracket matches printed in the
    "Semi Final" column are counted as semi-finals and a sixteen-archer draw
    appears to have had four of them.

    Returns how many were filled in, for the record.
    """
    rounds = sorted({match.round.order for match in bracket.matches})
    used = {match.marker.number for match in bracket.matches if match.marker}
    filled = 0

    for position, order in enumerate(rounds, start=1):
        if position > plan.rounds:
            break
        block = list(
            range((position - 1) * plan.per_round + 1, position * plan.per_round + 1)
        )
        free = [number for number in block if number not in used]
        matches = [m for m in bracket.matches if m.round.order == order]
        blank = [match for match in matches if match.marker is None]
        if not blank or not free:
            continue

        if len(free) == 1 and len(blank) == 1:
            _number(blank[0], free[0])
            used.add(free[0])
            filled += 1
            continue

        if len(matches) != len(block):
            continue
        # Down the page, which is the order a round is drawn and numbered in.
        ordered = sorted(matches, key=lambda m: (m.page, m.a.top))
        printed = [
            (index, match.marker.number)
            for index, match in enumerate(ordered)
            if match.marker is not None
        ]
        if any(block[index] != number for index, number in printed):
            continue  # this layout does not print them in order; do not guess
        for index, match in enumerate(ordered):
            if match.marker is None:
                _number(match, block[index], ordered=True)
                used.add(block[index])
                filled += 1
    return filled


def _has_a_placement_half(bracket: CategoryBracket) -> bool:
    """Whether this bracket keeps its losers playing.

    Two signs, either of which is enough.

    *A placement match the document itself named* - a ``Loser of M#9`` label,
    or one the numbering placed - outside the final round. A championship's
    only classification match is its bronze, which is in the final round, so it
    shows none.

    *More matches than the draw holds archers.* A knockout of sixteen plays
    fifteen matches and a bronze; a placement draw of sixteen plays thirty-two,
    because everybody keeps going. This is the sign that survives a bad scan -
    the February 2025 tournament's ``Loser of M#`` labels are half read, so the
    first sign is missing on exactly the brackets that need this most.
    """
    if any(
        match.classification and match.round.order != FINAL_ORDER
        for match in bracket.matches
    ):
        return True

    orders = [match.round.order for match in bracket.matches]
    if not orders:
        return False
    opening = sum(1 for order in orders if order == min(orders))
    if opening < 4:
        # Too little of the draw was read to judge its size by counting it.
        return False
    return len(bracket.matches) > opening * 2


def mark_lower_bracket_by_defeat(bracket: CategoryBracket) -> int:
    """Mark placement matches by who has already lost, where numbering cannot.

    :func:`mark_lower_bracket` reads the match numbers, which is the better
    evidence where it exists. On a scanned document the numbers are half read -
    ``M4`` for ``M#4``, ``Jan-00`` for ``M#10`` - so no numbering plan can be
    formed and every classification match falls back to the heading of the
    column it shares with the main draw. Six brackets of the February 2025
    ranking tournament then show four semi-finals and eight quarter-finals.

    The draw itself says which is which, and says it without any number. **A
    main-draw match is between two archers who have not yet lost.** An NRT
    keeps its losers playing, so the "1/4 Elimination" column holds four real
    quarter-finals between undefeated archers and four placement matches
    involving archers already beaten in the first round.

    That also makes it safe for the formats with no lower bracket at all - a
    national championship sends its losers home, so nobody in a later round has
    lost and nothing is marked.

    Runs after the numbering pass and never overrides it: a match already
    marked is left alone. Where a round's winners could not be read the losers
    are unknown, so later rounds are simply not judged rather than guessed at.

    **Only where a placement half is already in evidence.** A straight knockout
    sends its losers home, so an archer who appears in a later round having
    lost is a *misreading*, not a placement match, and marking it hides a fault
    as a format feature. Two national championship brackets were relabelled
    that way before this guard existed.

    What counts as evidence is in :func:`_has_a_placement_half`.

    Returns how many were marked, for the record.
    """
    if not _has_a_placement_half(bracket):
        return 0

    beaten: set[str] = set()
    placed = 0
    for order in sorted({match.round.order for match in bracket.matches}):
        here = [match for match in bracket.matches if match.round.order == order]
        for match in here:
            if match.classification:
                continue
            if any(_beaten_key(e.name) in beaten for e in (match.a, match.b)):
                match.classification = True
                placed += 1
                match.warnings.append(
                    f"drawn in the {match.round.label!r} column, but an archer who "
                    "had already lost is in it, so it is a placement match"
                )
        for match in here:
            if match.winner is None:
                continue
            loser = match.b if match.winner is match.a else match.a
            key = _beaten_key(loser.name)
            if key:
                beaten.add(key)
    return placed


def _beaten_key(name: str) -> str:
    """A name in a form that survives the spelling drifting between columns."""
    return " ".join(sorted(str(name or "").casefold().split()))


def mark_lower_bracket(bracket: CategoryBracket, plan: _Numbering) -> int:
    """Place the matches still without a number, by what the round has left.

    A round of a placement draw begins with its main-bracket matches and
    continues with the lower-bracket ones: of the eight numbers a sixteen-archer
    draw gives its third round, 17 and 18 are the semi-finals and 19 to 24 rank
    the rest. So when both of those numbers are already printed against other
    pairings, a match in that round with no number of its own cannot be a
    semi-final, whatever the column it was drawn in is headed.

    That last clause is the point. The classification matches share a column
    with the main draw - the "Semi Final" column of an NRT holds two semi-finals
    and six place-deciders one under the other - so a match that falls back to
    its column heading is counted as a semi-final and the draw appears to have
    had four of them.

    This decides only *which half* of the draw a match is in, never which two
    places it settled: for that a number is needed, and one is not available.

    Returns how many were placed, for the record.
    """
    used = {match.marker.number for match in bracket.matches if match.marker}
    rounds = sorted({match.round.order for match in bracket.matches})
    placed = 0

    for position, order in enumerate(rounds, start=1):
        if position > plan.rounds:
            break
        start = (position - 1) * plan.per_round
        main = plan.size // (2**position)  # matches of the main draw this round
        if position == plan.rounds:
            # The last round is all place deciders, the final among them, and
            # which is which comes from the ranking rather than from here.
            continue
        if any(start + offset not in used for offset in range(1, main + 1)):
            continue  # a main-bracket number is unaccounted for; decide nothing

        for match in bracket.matches:
            if match.round.order == order and match.marker is None:
                match.classification = True
                match.warnings.append(
                    "no match number was tied to this pairing; every main-bracket "
                    f"number of its round (M#{start + 1}-M#{start + main}) is printed "
                    "against another match, so this one is in the lower bracket"
                )
                placed += 1
    return placed


def _number(match: Match, number: int, *, ordered: bool = False) -> None:
    """Attach a recovered match number, saying on the record how it was got."""
    match.marker = Marker(top=match.a.top, number=number, explicit=True, centre=0.0)
    why = (
        "its round is printed in number order and this is the position M#%d occupies"
        % number
        if ordered
        else f"it is the only match of its round without one and M#{number} the only "
        "number of that round unused"
    )
    match.warnings.append(
        f"the page did not tie a match number to this pairing; {why}, so it has "
        "been filled in"
    )


def _draw_round_name(archers: int) -> str:
    """What a main-bracket round with this many archers left is called."""
    return {2: "Final", 4: "Semi", 8: "Quarter"}.get(archers, f"R{archers}")


def _round_from_number(plan: _Numbering, number: int) -> str:
    """The round a numbered match belongs to in a full placement draw.

    Rounds are consecutive blocks of ``per_round`` matches. Inside a block the
    main bracket comes first and the lower bracket follows; in the last block
    every match decides a pair of places, the first being the final itself.
    """
    round_number = (number - 1) // plan.per_round + 1
    position = number - (round_number - 1) * plan.per_round

    if round_number == plan.rounds:
        if position == 1:
            return "Final"
        return f"{_ordinal(position * 2 - 1)}-{_ordinal(position * 2)}"

    if position <= plan.size // (2**round_number):
        return _draw_round_name(plan.size // (2 ** (round_number - 1)))
    return LOWER_BRACKET


def _round_name(
    match: Match,
    positions: Mapping[str, int],
    placing_order: Mapping[int, str],
    plan: _Numbering | None = None,
) -> str:
    """What goes in the ``Round`` column.

    The main bracket reads ``R16``, ``Quarter``, ``Semi``, ``Final``. The
    classification bracket - the matches an archer plays after losing, which a
    national ranking tournament uses to rank everyone from 1 to 16 - says which
    two places it decided instead: ``3rd-4th``, ``5th-6th``, and so on. That is
    what a reader wants from the column, and it makes a separate "is this the
    main bracket" column unnecessary.

    A bronze medal match is the 3rd-4th place final and is written that way.

    The places come from the ranking the bracket itself prints. Where a
    document prints none, a final-round classification match takes its place
    pair from its position in the column - they are drawn in order, best places
    first - and an earlier classification round, which decides a range rather
    than a pair, is marked ``Lower`` so the half of the draw is still visible.
    """
    # Where the numbering identifies the draw, it decides - it distinguishes
    # the four matches printed in one "Finals" column, which the column heading
    # cannot.
    if plan is not None and match.marker is not None:
        return _round_from_number(plan, match.marker.number)

    # The last column holds the medal match and every place decider under it,
    # so which one a match is comes from the ranking where the document prints
    # one and from the order they are drawn where it does not.
    if match.round.order == FINAL_ORDER:
        if match.classification or placing_order.get(id(match), "Final") != "Final":
            return _placing_pair(match, positions) or placing_order.get(
                id(match), LOWER_BRACKET
            )
        return match.round.name

    if not match.classification:
        return match.round.name

    # Every other classification match is lower bracket. An earlier round there
    # decides no pair of places - it only narrows a range - so naming it after
    # a range would say less than the words do, and naming it after its own two
    # archers' eventual finishes would be wrong outright.
    return LOWER_BRACKET


def _infer_placing_rounds(bracket: CategoryBracket) -> dict[int, str]:
    """What each match in the last column decided, from the order they are drawn.

    A bracket's last column holds the final and every place decider below it,
    one under the other, in order: the medal match first, then 3rd-4th, then
    5th-6th. That order is what identifies them when the document prints no
    final ranking to read them from - and it is why a championship whose last
    column holds two matches has a final and a bronze match rather than two
    finals.
    """
    finals = [
        match for match in bracket.matches if match.round.order == FINAL_ORDER
    ]
    return {
        id(match): "Final" if index == 0 else f"{_ordinal(index * 2 + 1)}-{_ordinal(index * 2 + 2)}"
        for index, match in enumerate(finals)
    }


def _match_title(match: Match, positions: Mapping[str, int]) -> str:
    """``Gold Medal Match`` / ``Bronze Medal Match`` where the ranking says so.

    Derived from the final placings the bracket itself prints rather than from
    the round label, because the label is the same for both medal matches - one
    column headed "Finals" holds the gold match and the bronze match one above
    the other.
    """
    if not match.round.is_medal or match.winner is None:
        return ""
    position = positions.get(match.winner.name.casefold())
    if position == 1:
        return "Gold Medal Match"
    if position == 3:
        return "Bronze Medal Match"
    if position is not None and position > 3:
        return f"{_ordinal(position)}-{_ordinal(position + 1)} Placing Match"
    return "Bronze Medal Match" if match.classification else "Gold Medal Match"


def _count_check(label: str, bracket: CategoryBracket) -> list[str]:
    """Check the number of matches read against the number of archers drawn.

    The count is not free to be anything. Two shapes cover this corpus:

    *Straight knockout.* Every match eliminates one archer, so a draw of ``A``
    archers produces ``A - 1`` contested matches.

    *Full placement, which is what a national ranking tournament runs.* Nobody
    goes home: the losers keep playing for the places below, so every archer
    plays one match per round and a draw of 16 produces 32 matches over four
    rounds - which is the arithmetic behind "an athlete plays 4 matches".

    Anything between the two is a draw with a partial lower bracket, which is
    also common - a 5th-8th classification and nothing below it. So the check
    reports where the count falls outside those bounds, or where an archer has
    played more rounds than the draw has, rather than insisting on one shape.
    """
    contested = [
        match
        for match in bracket.matches
        if not match.is_bye and not match.is_walkover
    ]
    if not contested:
        return []

    archers = {
        entry.name.casefold()
        for match in bracket.matches
        for entry in (match.a, match.b)
        if entry.is_athlete
    }
    rounds = {match.round.order for match in contested}
    smallest, largest = len(archers) - 1, len(archers) * len(rounds) // 2

    notes: list[str] = []
    if not smallest <= len(contested) <= largest:
        notes.append(
            f"{label}: {len(contested)} match(es) read for {len(archers)} archer(s) "
            f"over {len(rounds)} round(s) - a straight knockout would give "
            f"{smallest} and a full placement draw {largest}, so something has been "
            "read twice or missed"
        )

    played: dict[str, int] = {}
    for match in contested:
        for entry in (match.a, match.b):
            if entry.is_athlete:
                played[entry.name.casefold()] = played.get(entry.name.casefold(), 0) + 1
    too_many = {name: count for name, count in played.items() if count > len(rounds)}
    if too_many:
        worst = max(too_many.items(), key=lambda item: item[1])
        notes.append(
            f"{label}: {len(too_many)} archer(s) appear in more matches than the draw "
            f"has rounds ({worst[0]} in {worst[1]} of {len(rounds)})"
        )
    return notes


#: A compound total below this was not shot by anybody. Standing opposite an
#: absentee's zero it means the surviving number is no more trustworthy than
#: the missing one, so the operator drops the whole match rather than record a
#: 28-0 that nobody played. Real compound totals in this corpus run 120-150;
#: 100 sits well clear of the lowest of them and well above the 25-30 seen in
#: the rows this rule is for.
_MIN_CREDIBLE_TOTAL: Final[int] = 100


def _is_absentee_against_nonsense(match: Match) -> bool:
    """Whether a compound match pairs a zero with a total nobody could shoot.

    The operator's rule of 2026-08-20: *remove matches where one score is 0 and
    the other is less than 100.* It applies to compound only - a recurve 0 is
    an ordinary set score, and reading this rule across the bows would delete
    most first rounds in the corpus.

    Three matches in the corpus are of this shape, all of them uncontested
    matches the bye rule newly keeps: ``TANIA RANI 28 v Anjali Sharma 0``,
    ``Anshu 0 v Riya Dagar 25``, ``Tejal Rajendra Salve 30 v Sazia Quraishi 0``.
    """
    values = []
    for entry in (match.a, match.b):
        if entry.score is None or entry.score.value is None:
            return False
        values.append(entry.score.value)
    low, high = sorted(values)
    return low == 0 and high < _MIN_CREDIBLE_TOTAL


def _score_the_absentee(match: Match) -> bool:
    """Give a compound match's absent archer a zero. Says whether it can be written.

    The absentee is a real entrant who did not shoot - marked ``AB`` or ``DNS``
    on the chart, or simply left blank beside an opponent who has a total. They
    keep their name and their status; only the empty score becomes zero, which
    is what the operator wants recorded.

    Two cases are refused, and both return ``False`` so the caller drops the
    match as it always did:

    *Nobody is there.* A line in the draw whose other side is a literal ``BYE``
    rather than a person. Writing it would invent an opponent.

    *Nobody shot.* Neither side has a total, so there is no result to anchor
    the zero to - a zero for both would read as a match that was played 0-0.

    Note the test is on the score's **value**, not on whether it has a ``Score``
    at all: an archer marked ``AB`` already carries one, holding the status and
    no number.
    """

    def shot(entry: Entry) -> bool:
        return entry.score is not None and entry.score.value is not None

    if not (match.a.is_athlete and match.b.is_athlete):
        return False
    if not (shot(match.a) or shot(match.b)):
        return False

    for entry in (match.a, match.b):
        if shot(entry):
            continue
        entry.score = Score(
            raw=str(ABSENTEE_SCORE),
            value=ABSENTEE_SCORE,
            shoot_off=None,
            starred=False,
            status=entry.score.status if entry.score else "",
        )
    return True


def _match_key(comp: str, category: str, match: Match) -> str:
    round_code, first, second = match.key()
    return sha256_text(comp, category, round_code, first, second)[:16]


def build_records(
    data: EliminationData,
    header: DocumentHeader,
    *,
    index: AthleteIndex | None = None,
    start_index: int = 0,
) -> tuple[list[ExtractedRecord], list[str]]:
    """Turn what was read into output records.

    Returns the records and any notes worth reporting - an archer whose name
    could not be tied to an id, a match whose winner disagrees with its scores.
    """
    lookup = index or AthleteIndex({})
    records: list[ExtractedRecord] = []
    notes: list[str] = []
    position = start_index

    for label, bracket in data.categories.items():
        # The bow style comes from the scores where the two disagree: a page
        # that heads none of its brackets leaves them wearing the category of
        # the page before.
        event_note = correct_event(bracket)
        if event_note:
            notes.append(event_note)
        heading = bracket.heading
        scoring, scoring_note = _scoring_system(bracket)
        if scoring_note:
            notes.append(scoring_note)
        positions = {p.name.casefold(): p.position for p in bracket.placings}
        # Before anything reads the winners: the lower bracket is marked from
        # who lost, so a winner settled here has to be settled first.
        for match in bracket.matches:
            _settle_from_placings(match, positions)
        placing_rounds = _infer_placing_rounds(bracket)
        drop_misplaced_numbers(bracket)
        plan = numbering_plan(bracket)
        if plan is not None:
            fill_missing_numbers(bracket, plan)
            mark_lower_bracket(bracket, plan)
        # Whatever the numbering could not settle, the draw still can: an
        # archer who has lost is not in the main bracket any more.
        mark_lower_bracket_by_defeat(bracket)
        compound = is_compound(bracket)
        counters: dict[str, int] = {}
        byes = walkovers = dropped = unplayable = 0

        for match in bracket.matches:
            # Neither a bye nor a walkover was shot. A bye is a line in the
            # draw with nobody in it; a walkover is an archer marked DNS or
            # absent, and their opponent advanced without drawing a bow.
            #
            # For recurve, a row for either would put a win on a record for
            # turning up and divide every win rate by the wrong number, so it
            # is counted and dropped. For compound the operator keeps it, with
            # the absentee scored zero - see the module docstring.
            if match.is_bye or match.is_walkover:
                if match.is_bye:
                    byes += 1
                else:
                    walkovers += 1
                if not compound or not _score_the_absentee(match):
                    continue
            # A compound zero opposite a total nobody could have shot: the
            # surviving number is as unreliable as the missing one, so the
            # match goes rather than record a result that was never played.
            if compound and _is_absentee_against_nonsense(match):
                unplayable += 1
                continue
            # An operator can also take a match out by name, for an archer
            # nothing identifies and whose row they do not want carried.
            if lookup.is_dropped(label, match.a.name) or lookup.is_dropped(
                label, match.b.name
            ):
                dropped += 1
                continue
            counters[match.round.code] = counters.get(match.round.code, 0) + 1
            record = ExtractedRecord(record_type=MATCH_RECORD_TYPE, index=position)
            position += 1

            ids = {}
            for entry in (match.a, match.b):
                if not entry.is_athlete:
                    ids[id(entry)] = ""
                    continue
                if entry.aai_id:
                    ids[id(entry)] = entry.aai_id
                    continue
                resolved = lookup.resolve(label, entry.name, entry.seed)
                ids[id(entry)] = resolved.aai_id
                if resolved.name:
                    # The archer was found under a shorter name than the
                    # bracket printed, which means the extra words were never
                    # part of it. Record the name the identifier belongs to.
                    entry.name = resolved.name
                if resolved.note and not resolved.aai_id:
                    notes.append(f"{label}: {resolved.note}")

            winner, loser = match.winner, match.loser
            values: dict[str, object] = {
                "Comp_Name": header.comp_name,
                "Comp_Date": header.comp_date,
                "Venue": header.venue,
                "Gender": heading.gender,
                "Event Distance": heading.event_distance,
                "Event Level": heading.event_level,
                "Event Name": heading.event_name,
                "Round": _round_name(match, positions, placing_rounds, plan),
                "aai-id1": ids[id(match.a)],
                "archer1": match.a.name,
                "aai-id2": ids[id(match.b)],
                "archer2": match.b.name,
                "score 1": _score_text(match.a),
                "score 2": _score_text(match.b),
                "shoot-off": "Yes" if match.went_to_shoot_off else "No",
                "shoot-off archer1": _shoot_off(match.a),
                "shoot-off archer2": _shoot_off(match.b),
                "aai-winner": ids.get(id(winner), "") if winner else "",
                "winner": winner.name if winner else "",
                "aai-loser": ids.get(id(loser), "") if loser else "",
                "loser": loser.name if loser else "",
                "Category": label,
                "Round Label": match.round.label,
                "Round Order": match.round.order,
                "Bracket": BRACKET_CLASSIFICATION if match.classification else BRACKET_MAIN,
                "Match Title": _match_title(match, positions),
                "Match No": match.marker.number if match.marker else "",
                "Match Index": counters[match.round.code],
                "Match Key": _match_key(header.comp_name, label, match),
                "unit1": match.a.unit,
                "unit2": match.b.unit,
                "seed1": match.a.seed if match.a.seed is not None else "",
                "seed2": match.b.seed if match.b.seed is not None else "",
                "Match Score": _match_score(winner, loser),
                "Margin": _margin(winner, loser),
                "Scoring System": scoring,
                # No document in this corpus prints a set-by-set or end-by-end
                # breakdown; the column exists so one that does needs no schema
                # change, and stays empty rather than being invented.
                "Set Scores": "",
                "Decided By": _DECIDED_BY.get(match.winner_source, ""),
                "Result Type": _result_type(match),
                "Bye": "Yes" if match.is_bye else "",
                "Phase": PHASE,
                "Page": match.page,
                "Remarks": "; ".join(match.warnings),
            }
            for column in MATCH_COLUMNS:
                record.set(column, _field(values[column], match.page))
            record.warnings.extend(match.warnings)
            records.append(record)
            notes.extend(f"{label}: {warning}" for warning in match.warnings)

        if byes or walkovers:
            unshot = ", ".join(
                part
                for part in (
                    f"{byes} bye(s)" if byes else "",
                    f"{walkovers} walkover(s) where an archer did not start" if walkovers else "",
                )
                if part
            )
            notes.append(f"{label}: {unshot} in the draw were not written as matches")
        if dropped:
            notes.append(
                f"{label}: {dropped} match(es) left out at the operator's request, "
                "recorded in the identifications workbook"
            )
        if unplayable:
            notes.append(
                f"{label}: {unplayable} compound match(es) not written - a zero "
                f"against a total under {_MIN_CREDIBLE_TOTAL}, which neither "
                "archer can have shot"
            )
        notes.extend(_count_check(label, bracket))

        for placing in bracket.placings:
            record = ExtractedRecord(record_type=PLACING_RECORD_TYPE, index=position)
            position += 1
            aai_id = placing.aai_id or lookup.resolve(label, placing.name).aai_id
            placing_values: dict[str, object] = {
                "Comp_Name": header.comp_name,
                "Comp_Date": header.comp_date,
                "Venue": header.venue,
                "Phase": PHASE,
                "Event Name": heading.event_name,
                "Event Level": heading.event_level,
                "Event Distance": heading.event_distance,
                "Gender": heading.gender,
                "Category": label,
                "Position": placing.position,
                "Athlete Name": placing.name,
                "AAI ID": aai_id,
                "Medal": _MEDALS.get(placing.position, ""),
                "Page": placing.page,
            }
            for column in PLACING_COLUMNS:
                record.set(column, _field(placing_values[column], placing.page))
            records.append(record)

    return records, notes


def _match_score(winner: Entry | None, loser: Entry | None) -> str:
    """The result as it is spoken: ``6-2``, ``149-147``, ``5(10)-5(9)``."""
    if winner is None or loser is None:
        return ""
    if winner.score is None or loser.score is None:
        return ""
    return f"{winner.score.describe()}-{loser.score.describe()}"


def _margin(winner: Entry | None, loser: Entry | None) -> object:
    if winner is None or loser is None:
        return ""
    if winner.score is None or loser.score is None:
        return ""
    if winner.score.value is None or loser.score.value is None:
        return ""
    return winner.score.value - loser.score.value


def _shoot_off_text(match: Match) -> str:
    """The shoot-off arrows as ``10-9``, from the winner's side first."""
    if not match.went_to_shoot_off:
        return ""
    winner, loser = match.winner, match.loser
    if winner is None or loser is None:
        return "; ".join(
            f"{entry.name} {entry.score.shoot_off}"
            for entry in (match.a, match.b)
            if entry.score and entry.score.shoot_off
        )
    return f"{_shoot_off(winner) or '-'}-{_shoot_off(loser) or '-'}"


#: A name must keep this many words after its last one is dropped. Below it the
#: query is a single given name, which matches half a roster.
_MIN_WORDS_AFTER_TRIM: Final[int] = 2


def _without_last_word(name: str) -> str:
    """*name* less its final word, or ``""`` when too little would remain.

    >>> _without_last_word("Kongbrailatpam Punanda Sharma Manipur")
    'Kongbrailatpam Punanda Sharma'
    >>> _without_last_word("Devansh Singh")
    ''
    """
    words = str(name or "").split()
    if len(words) <= _MIN_WORDS_AFTER_TRIM:
        return ""
    return " ".join(words[:-1])


def _split_category(label: str) -> tuple[str, str, str]:
    """``"Recurve Men Senior"`` into its bow style, gender and age category."""
    parts = str(label or "").split()
    bow = parts[0] if parts else ""
    gender = parts[1] if len(parts) > 1 else ""
    level = " ".join(parts[2:]) if len(parts) > 2 else ""
    return bow, gender, level


def build_index(
    records: Sequence[ExtractedRecord],
    roster: ProfileRoster | None = None,
    document_ids: Mapping[str, str] | None = None,
    decisions: Decisions | None = None,
) -> AthleteIndex:
    """Index the qualification records of the same document by category.

    The category label is built exactly as :func:`.reader.category_label` builds
    it, so a bracket and the table that fed it land under the same key.

    *roster* is the national athlete list, consulted only when the document
    itself cannot answer - which is the case for the several documents in this
    corpus that are brackets from cover to cover.
    """
    by_category: dict[str, dict[str, str]] = {}
    # The qualification total each archer scored, which ranks the category and
    # so gives every bracket seed a name. An archer with rows for more than one
    # round keeps their best, which is what these tables rank on.
    totals: dict[str, dict[str, float]] = {}
    for record in records:
        aai_id = record.value("AAI_ID")
        name = record.value("Name")
        if not aai_id or not name:
            continue
        gender = str(record.value("Gender") or "")
        label = (
            f"{record.value('Event Name')} "
            f"{'Men' if gender.casefold().startswith('m') else 'Women'} "
            f"{record.value('Event Level')}"
        )
        by_category.setdefault(label, {})[str(aai_id)] = str(name)
        total = record.value("Total")
        if isinstance(total, (int, float)) and not isinstance(total, bool):
            best = totals.setdefault(label, {})
            if float(total) > best.get(str(aai_id), float("-inf")):
                best[str(aai_id)] = float(total)
    return AthleteIndex(by_category, roster, document_ids, decisions, totals)
