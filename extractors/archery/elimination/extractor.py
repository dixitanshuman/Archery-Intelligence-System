"""The elimination phase, and the questions it asks rather than guessing.

This is the entry point the pipeline calls after the qualification extractor
has finished with the same document. It reuses that phase's work rather than
repeating it: the competition header is passed in already parsed, and the
qualification records are what give a bracket name its AAI id.

**Nothing ambiguous is written.** A bracket column whose archers cannot be
paired, a heading that names no recognisable category, a page that reports more
match numbers than matches - each of those becomes a question naming the file
and the page, and the document stays in ``Incomplete`` until it is answered.
The alternative is a match filed under the wrong archer or a bracket that is
half there, and neither announces itself in a spreadsheet of nine thousand rows.

A question also carries a **picture of the page**. The operator is being asked
about one page of a sixty-page PDF, and rendering it to
``Logs/state/elimination_pages`` turns "which one is page 37?" into a file they
can open. Rendering is best effort: if it fails the question is still asked,
just without the picture.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final, Mapping, Sequence

from config import ExtractionConfig
from core.models import (
    ClarificationRequest,
    ExtractedRecord,
    Severity,
    ValidationIssue,
)
from extractors.archery.document_header import DocumentHeader, parse_document_header
from extractors.archery.elimination.bracket import (
    Placing,
    WINNER_SCORE,
    WINNER_SET_POINTS,
    WINNER_SHOOT_OFF,
    WINNER_WALKOVER,
    Entry,
    Match,
)
from extractors.archery.elimination.reader import EliminationData, read_eliminations
from extractors.archery.elimination.rounds import FINAL_ORDER, parse_round_label
from extractors.archery.elimination.suspect import find_suspect_scores
from extractors.archery.elimination.tokens import Score
from extractors.archery.elimination.decisions import Decisions, load_decisions
from extractors.archery.elimination.roster import (
    ProfileRoster,
    load_profile_roster,
    read_document_ids,
)
from extractors.archery.elimination.records import (
    MATCH_RECORD_TYPE,
    AthleteIndex,
    numbering_plan,
    build_index,
    build_records,
)
from extractors.loaders.base import LoadedDocument
from utils.helpers import Timer
from utils.helpers import sha256_text
from utils.names import same_person
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path, safe_stem

logger = get_logger(__name__)

__all__ = ["EliminationOutcome", "EliminationExtractor", "extract_eliminations"]

#: Answers that mean "yes, carry on without this page".
_AFFIRMATIVE: Final[frozenset[str]] = frozenset({"yes", "y", "true", "1", "skip"})

#: Where page pictures are written when a question needs one.
SNAPSHOT_FOLDER: Final[str] = "elimination_pages"

#: Rendering scale for those pictures. 2.0 is about 150 dpi - readable on
#: screen without producing a megabyte per page.
_SNAPSHOT_SCALE: Final[float] = 2.0

#: Documents whose brackets are not to be read at all, by operator decision.
#:
#: The assessment trial shoots each category three times - ``ELIMINATION
#: ROUND-1``, ``-2``, ``-3`` - and prints the results of those rounds in a form
#: that cannot be trusted: whole columns carry a bare 1 and 0 in place of the
#: arrow scores, and the same archer is placed first three times over.
#:
#: The university games are typeset with the letters of a word spaced apart -
#: ``Un iv ersity , So la pur``, ``P u n y a s h l o k`` - and print the medal
#: names inside the bracket, so the last columns hold ``Gold``, ``Silver`` and
#: half-formed universities where the archers should be.
#:
#: In both cases the operator judged the elimination half unusable. Their
#: qualification tables are sound and are still read.
#:
#: Matched on the start of the file name, and deliberately narrow: this is a
#: statement about particular documents, not about a kind of competition.
_NO_BRACKETS: Final[tuple[str, ...]] = (
    "Assessment Trail",
    "KHELO INDIA UNIVERSITY GAMES",
)


def _brackets_excluded(name: str) -> bool:
    """Whether this document's brackets are excluded by operator decision."""
    return any(name.startswith(prefix) for prefix in _NO_BRACKETS)


@dataclass(slots=True)
class EliminationOutcome:
    """What the elimination phase produced for one document."""

    records: list[ExtractedRecord] = field(default_factory=list)
    clarifications: list[ClarificationRequest] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    data: EliminationData | None = None
    duration_seconds: float = 0.0
    #: Set when the document simply has no brackets, which is not a failure.
    absent: bool = True
    #: Draw sizes recognised from the match numbering, for the competition row.
    draw_sizes: list[int] = field(default_factory=list)

    @property
    def match_count(self) -> int:
        return sum(1 for r in self.records if r.record_type == MATCH_RECORD_TYPE)

    @property
    def needs_operator(self) -> bool:
        return bool(self.clarifications)

    def summary(self) -> str:
        if self.absent:
            return "no elimination brackets found"
        pages = len(self.data.pages_read) if self.data else 0
        categories = len(self.data.categories) if self.data else 0
        return (
            f"{self.match_count} elimination match(es) from {pages} bracket page(s) "
            f"across {categories} category/categories"
        )


class EliminationExtractor:
    """Reads the elimination brackets of one already-loaded document."""

    name = "archery-eliminations"

    def __init__(
        self,
        *,
        snapshot_dir: Path | None = None,
        roster: ProfileRoster | None = None,
        roster_path: Path | None = None,
        decisions_path: Path | None = None,
    ) -> None:
        self._snapshot_dir = snapshot_dir
        # The roster is twelve thousand rows and most documents never need it,
        # so it is read on first use and then kept for the rest of the run.
        self._roster = roster
        self._roster_path = roster_path
        self._decisions_path = decisions_path
        self._decisions: Decisions | None = None

    @property
    def roster(self) -> ProfileRoster:
        """The national athlete list, read the first time it is asked for."""
        if self._roster is None:
            self._roster = (
                load_profile_roster(self._roster_path)
                if self._roster_path is not None
                else ProfileRoster()
            )
        return self._roster

    @property
    def decisions(self) -> Decisions:
        """Identifications an operator made by hand, read on first use."""
        if self._decisions is None:
            self._decisions = (
                load_decisions(self._decisions_path)
                if self._decisions_path is not None
                else Decisions()
            )
        return self._decisions

    def extract(
        self,
        document: LoadedDocument,
        *,
        config: ExtractionConfig,
        header: DocumentHeader | None = None,
        qualification_records: Sequence[ExtractedRecord] = (),
        answers: Mapping[str, str] | None = None,
    ) -> EliminationOutcome:
        """Read every bracket, or ask about the first page that will not read."""
        outcome = EliminationOutcome()
        supplied = dict(answers or {})

        with Timer() as timer:
            if _brackets_excluded(document.display_name):
                logger.info(
                    "%s: elimination brackets excluded by operator decision; "
                    "qualification only",
                    document.display_name,
                )
                outcome.duration_seconds = timer.seconds
                return outcome

            data = read_eliminations(document, config)
            outcome.data = data

            if not data.has_data:
                self._note_absence(document, data, outcome)
                outcome.duration_seconds = timer.seconds
                return outcome

            outcome.absent = False

            if header is None:
                header, issues = parse_document_header(document)
                if header is None:
                    outcome.issues.append(
                        ValidationIssue(
                            code="elimination_no_header",
                            message=(
                                "brackets were found but the competition header could "
                                f"not be read: {issues[0].reason if issues else 'unknown'}"
                            ),
                            severity=Severity.ERROR,
                            record_type=MATCH_RECORD_TYPE,
                        )
                    )
                    outcome.duration_seconds = timer.seconds
                    return outcome

            self._apply_page_matches(document, data)
            self._apply_corrections(document, data)

            unresolved = self._ask_about_problems(document, data, supplied, outcome)
            unresolved += self._ask_about_scores(document, data, supplied, outcome)

            # Read from the document itself, so an archer the qualification
            # tables missed is still identified from whatever table does
            # list them.
            index = build_index(
                qualification_records,
                self.roster,
                read_document_ids(document),
                self.decisions,
            )
            records, notes = build_records(
                data, header, index=index, start_index=0
            )
            outcome.records = records
            outcome.draw_sizes = sorted(
                {
                    plan.size
                    for bracket in data.categories.values()
                    if (plan := numbering_plan(bracket)) is not None
                }
            )
            self._record_notes(data, notes, index, outcome, unresolved)

        outcome.duration_seconds = timer.seconds
        return outcome

    # -- questions ---------------------------------------------------------

    def _ask_about_problems(
        self,
        document: LoadedDocument,
        data: EliminationData,
        answers: Mapping[str, str],
        outcome: EliminationOutcome,
    ) -> int:
        """Raise a question per unreadable page. Returns how many stay open."""
        open_questions = 0
        for problem in data.problems:
            picture = self._snapshot(document, problem.page)
            request = ClarificationRequest(
                question=(
                    f"{document.display_name} page {problem.page}: the elimination "
                    f"bracket for {problem.category or 'this page'} could not be read "
                    f"with confidence - {problem.detail}. Extract the rest of the "
                    "document and record this page as unread?"
                ),
                field_name=f"elimination_page_{problem.page}",
                context=(
                    f"page {problem.page}"
                    + (f"; picture: {picture}" if picture else "")
                    + f"; category: {problem.category}"
                ),
                options=("yes", "no"),
                record_type=MATCH_RECORD_TYPE,
                source_file=document.display_name,
                source_sha256=document.sha256,
            )
            answer = answers.get(request.key, "").strip().casefold()
            if answer in _AFFIRMATIVE:
                outcome.issues.append(
                    ValidationIssue(
                        code="elimination_page_skipped",
                        message=f"{problem.describe()} (accepted by the operator)",
                        severity=Severity.WARNING,
                        record_type=MATCH_RECORD_TYPE,
                    )
                )
                continue
            outcome.clarifications.append(request)
            open_questions += 1
        return open_questions

    def _apply_page_matches(
        self, document: LoadedDocument, data: EliminationData
    ) -> int:
        """Replace a page's matches with the ones the operator wrote out.

        A score correction repairs a number and a decision repairs an identity.
        Neither repairs a *pairing*, and on the scanned document in this corpus
        that is what fails: two archers' lines merge, so one row carries both
        their names and the two matches behind it are gone. Nothing recovers
        that from the page - it has to be read by a person.

        The whole page is replaced rather than individual rows, because a page
        half-corrected is worse than either state: restated matches would sit
        beside the mis-paired ones they contradict, and both would be counted.

        The category comes from what was read there, so a page has to have been
        read as *something* for its correction to land. That holds for every
        page this exists for - they were read badly, not missed.
        """
        restated = self.decisions.restated_pages(document.display_name)
        if not restated:
            return 0

        written = 0
        for label, bracket in data.categories.items():
            pages = {m.page for m in bracket.matches} & restated
            if not pages:
                continue
            kept = [m for m in bracket.matches if m.page not in pages]
            added: list[Match] = []
            for page in sorted(pages):
                rows = self.decisions.page_matches(document.display_name, page)
                for position, row in enumerate(rows):
                    added.append(_match_from(row, page, position))
            dropped = len(bracket.matches) - len(kept)
            # Put them back where they were drawn, not on the end. What a match
            # in the last column decided is read from the order those matches
            # come in - the medal match, then 3rd-4th, then 5th-6th - so a
            # restated final appended after a later page's finals is labelled
            # by its position in the list rather than on the page. Page 23's
            # gold match came out as "9th-10th" that way.
            bracket.matches = sorted(
                kept + added, key=lambda m: (m.page, m.band, m.a.top)
            )
            _rebuild_placings(bracket, label)
            written += len(added)
            logger.info(
                "%s page %s: %d match(es) read were replaced by %d written by hand",
                label,
                ", ".join(str(p) for p in sorted(pages)),
                dropped,
                len(added),
            )
        return written

    def _apply_corrections(
        self, document: LoadedDocument, data: EliminationData
    ) -> int:
        """Put the operator's hand-corrected scores into *data*.

        Applied before anything is asked or written, so the rest of the phase -
        the out-of-range question, the winner, the records - all see the score
        the operator says was shot rather than the one the sheet printed.
        """
        corrections = self.decisions.corrections
        if not corrections:
            return 0

        applied = 0
        corrected: list[Match] = []
        for bracket in data.categories.values():
            for match in bracket.matches:
                for entry, other in ((match.a, match.b), (match.b, match.a)):
                    for correction in corrections:
                        if not correction.applies_to(
                            document.display_name, match.page, entry.name, other.name
                        ):
                            continue
                        raw = str(correction.score if correction.score is not None else "")
                        entry.score = Score(
                            raw=raw or (entry.score.raw if entry.score else ""),
                            value=(
                                correction.score
                                if correction.score is not None
                                else (entry.score.value if entry.score else None)
                            ),
                            shoot_off=correction.shoot_off or None,
                            starred=entry.score.starred if entry.score else False,
                        )
                        applied += 1
                        corrected.append(match)
                        break
        for match in corrected:
            _redecide_winner(match)
        if applied:
            logger.info(
                "%s: %d score(s) corrected by hand", document.display_name, applied
            )
        return applied

    def _ask_about_scores(
        self,
        document: LoadedDocument,
        data: EliminationData,
        answers: Mapping[str, str],
        outcome: EliminationOutcome,
    ) -> int:
        """Put every impossible score to the operator. Returns how many stay open.

        A compound total of 248, or a recurve set score of 9, was never shot.
        The real number is not on the page in any form, so it cannot be read
        again more carefully - which leaves two honest outcomes, and only a
        person can choose between them: drop the match as unrecoverable, or
        keep it as printed because the value is right and the range is wrong.

        Answering ``delete`` removes the match, and a number puts that number
        in the score's place - the operator can see the sheet and sometimes the
        surrounding bracket does say what was shot, which the extractor has no
        way to work out for itself. Anything else keeps it as printed. An
        unanswered question holds the document, exactly as an unreadable page
        does, so a bad score is never written on the quiet.
        """
        open_questions = 0
        for suspect in list(find_suspect_scores(data)):
            picture = self._snapshot(document, suspect.page)
            request = ClarificationRequest(
                question=(
                    f"{document.display_name} page {suspect.page}: "
                    f"{suspect.describe()}. That score cannot be right and the real "
                    "one is not recoverable from the page. Delete this match?"
                ),
                field_name=f"elimination_score_{suspect.page}_{_match_key(suspect)}",
                context=(
                    f"page {suspect.page}"
                    + (f"; picture: {picture}" if picture else "")
                    + f"; category: {suspect.category}"
                ),
                options=("delete", "keep", "<the correct score>"),
                record_type=MATCH_RECORD_TYPE,
                source_file=document.display_name,
                source_sha256=document.sha256,
            )
            answer = answers.get(request.key, "").strip().casefold()
            if answer.isdigit():
                corrected = int(answer)
                suspect.entry.score = replace(
                    suspect.entry.score or Score(raw=answer),
                    raw=answer,
                    value=corrected,
                )
                outcome.issues.append(
                    ValidationIssue(
                        code="elimination_score_corrected",
                        message=(
                            f"page {suspect.page}: {suspect.describe()} - read as "
                            f"{corrected} at the operator's request"
                        ),
                        severity=Severity.WARNING,
                        record_type=MATCH_RECORD_TYPE,
                    )
                )
                continue
            if answer == "delete":
                bracket = data.categories.get(suspect.category)
                if bracket is not None and suspect.match in bracket.matches:
                    bracket.matches.remove(suspect.match)
                outcome.issues.append(
                    ValidationIssue(
                        code="elimination_score_deleted",
                        message=(
                            f"page {suspect.page}: {suspect.describe()} - the match was "
                            "deleted at the operator's request"
                        ),
                        severity=Severity.WARNING,
                        record_type=MATCH_RECORD_TYPE,
                    )
                )
                continue
            if answer:
                outcome.issues.append(
                    ValidationIssue(
                        code="elimination_score_kept",
                        message=(
                            f"page {suspect.page}: {suspect.describe()} - kept as "
                            "printed at the operator's request"
                        ),
                        severity=Severity.WARNING,
                        record_type=MATCH_RECORD_TYPE,
                    )
                )
                continue
            outcome.clarifications.append(request)
            open_questions += 1
        return open_questions

    def _note_absence(
        self,
        document: LoadedDocument,
        data: EliminationData,
        outcome: EliminationOutcome,
    ) -> None:
        """Record why a document produced no brackets.

        Most documents that produce none genuinely have none. A document whose
        bracket *headers* were found but yielded nothing is a different case
        and is worth an explicit warning, because it is the shape a parsing
        failure would take.
        """
        if data.pages_read:
            outcome.issues.append(
                ValidationIssue(
                    code="elimination_pages_empty",
                    message=(
                        f"bracket headers were found on page(s) "
                        f"{', '.join(str(p) for p in data.pages_read)} but no match "
                        "could be read from them"
                    ),
                    severity=Severity.WARNING,
                    record_type=MATCH_RECORD_TYPE,
                )
            )
        logger.debug("No elimination brackets in %s", document.display_name)

    def _record_notes(
        self,
        data: EliminationData,
        notes: Sequence[str],
        index: AthleteIndex,
        outcome: EliminationOutcome,
        unresolved: int,
    ) -> None:
        """Turn everything worth knowing into warnings on the result."""
        for name, reason in data.skipped.items():
            outcome.issues.append(
                ValidationIssue(
                    code="elimination_category_skipped",
                    message=f"bracket for {name!r} not extracted: {reason}",
                    severity=Severity.INFO,
                    record_type=MATCH_RECORD_TYPE,
                )
            )

        for page, detail in data.unreadable_headings:
            outcome.issues.append(
                ValidationIssue(
                    code="elimination_heading_unreadable",
                    message=f"page {page}: {detail}",
                    severity=Severity.WARNING,
                    record_type=MATCH_RECORD_TYPE,
                )
            )

        if index.is_empty and outcome.records:
            outcome.issues.append(
                ValidationIssue(
                    code="elimination_no_entry_list",
                    message=(
                        "this document has no qualification rows, so no AAI id could "
                        "be put on any bracket name; the matches are recorded by name"
                    ),
                    severity=Severity.WARNING,
                    record_type=MATCH_RECORD_TYPE,
                )
            )

        for note in _deduplicate(notes):
            outcome.issues.append(
                ValidationIssue(
                    code="elimination_note",
                    message=note,
                    severity=Severity.WARNING,
                    record_type=MATCH_RECORD_TYPE,
                )
            )

        if unresolved:
            logger.info(
                "%d elimination page(s) await an answer in %s",
                unresolved,
                "this document",
                extra={"event": "elimination.questions"},
            )

    # -- page pictures -----------------------------------------------------

    def _snapshot(self, document: LoadedDocument, page: int) -> str:
        """Render one page to PNG for the operator, or return an empty string.

        Uses pypdfium2, which the OCR fallback already depends on, so this adds
        no new package. Any failure is swallowed: a missing picture must never
        be the reason a question is not asked.
        """
        if self._snapshot_dir is None:
            return ""
        try:
            import pypdfium2  # noqa: PLC0415 - optional, and only on this path

            folder = ensure_dir(self._snapshot_dir / SNAPSHOT_FOLDER)
            target = folder / f"{safe_stem(document.display_name, 60)}_p{page}.png"
            pdf = pypdfium2.PdfDocument(str(long_path(document.path)))
            try:
                image = pdf[page - 1].render(scale=_SNAPSHOT_SCALE).to_pil()
                image.save(str(long_path(target)))
            finally:
                pdf.close()
            return str(target)
        except Exception as exc:  # noqa: BLE001 - never block a question
            logger.debug("Could not render page %d: %s", page, exc)
            return ""


def _deduplicate(notes: Sequence[str]) -> list[str]:
    """Keep the order but drop repeats - one missing archer, one warning."""
    seen: dict[str, None] = {}
    for note in notes:
        seen.setdefault(note, None)
    return list(seen)


def extract_eliminations(
    document: LoadedDocument,
    *,
    config: ExtractionConfig,
    header: DocumentHeader | None = None,
    qualification_records: Sequence[ExtractedRecord] = (),
    answers: Mapping[str, str] | None = None,
    snapshot_dir: Path | None = None,
    roster: ProfileRoster | None = None,
) -> EliminationOutcome:
    """Convenience wrapper around :class:`EliminationExtractor`."""
    return EliminationExtractor(snapshot_dir=snapshot_dir, roster=roster).extract(
        document,
        config=config,
        header=header,
        qualification_records=qualification_records,
        answers=answers,
    )


def _rebuild_placings(bracket, label: str) -> None:
    """Work a restated bracket's final placings out from its own matches.

    Restating a page repairs its *matches*; the ranking column beside them is
    read separately and can still be wrong. On page 7 the OCR read ``Monika
    saren 8th`` as ``5th``, so two archers were recorded 5th and nobody 8th.

    The matches now say what the ranking says. A ranking tournament's last
    column decides 1st-2nd, then 3rd-4th, then 5th-6th and so on down the
    page, so the *n*-th of those matches gives its winner place 2n-1 and its
    loser place 2n. That is the same order :func:`_infer_placing_rounds` reads
    the round labels from, applied to the archers instead.

    Refused unless it comes out whole - every match decided, no archer placed
    twice, and the positions a clean run of 1..2n. A partial derivation would
    be worse than the read ranking it replaces, so in that case the page's own
    is kept and the validator goes on reporting it.
    """
    finals = [m for m in bracket.matches if m.round.order == FINAL_ORDER]
    if not finals:
        return

    derived: list[Placing] = []
    for index, match in enumerate(finals):
        if match.winner is None:
            return
        loser = match.b if match.winner is match.a else match.a
        if not match.winner.name or not loser.name:
            return
        derived.append(Placing(position=index * 2 + 1, name=match.winner.name,
                               aai_id=match.winner.aai_id, page=match.page))
        derived.append(Placing(position=index * 2 + 2, name=loser.name,
                               aai_id=loser.aai_id, page=match.page))

    names = [p.name.casefold() for p in derived]
    if len(set(names)) != len(names):
        return
    if sorted(p.position for p in derived) != list(range(1, len(derived) + 1)):
        return
    if len(derived) < len(bracket.placings):
        # Fewer places than the page itself printed. A draw whose last matches
        # were byes decides no place through a match - the Vijayawada junior
        # compound women had eight entrants in a sixteen draw, so 7th and 8th
        # are walkovers - and replacing eight read placings with six derived
        # ones would delete two archers' results to tidy up the rest.
        return

    was = len(bracket.placings)
    bracket.placings = derived
    logger.info(
        "%s: %d final placing(s) replaced by %d worked out from the matches",
        label,
        was,
        len(derived),
    )


def _match_from(row, page: int, position: int) -> Match:
    """Build one match from a hand-written row.

    The winner is taken from the operator where they gave one and from the
    scores otherwise, which is the same order of preference the reader uses -
    a stated result outranks a comparison.
    """
    def side(name: str, unit: str, score: str) -> Entry:
        value: int | None = None
        head = score.split("(")[0].strip()
        if head.lstrip("-").isdigit():
            value = int(head)
        # The position in the sheet stands in for where the match sits on the
        # page, which is what orders the last column's place deciders.
        return Entry(
            band=0, top=float(position), bottom=float(position), page=page,
            name=name, unit=unit,
            aai_id="", seed=None, target=None,
            score=(
                Score(raw=score, value=value, shoot_off=_arrow(score),
                      starred=score.endswith("*"), status="")
                if score else None
            ),
            loser_of=None, name_x0=0.0, raw=f"{name} {unit} {score}".strip(),
        )

    a = side(row.archer1, row.unit1, row.score1)
    b = side(row.archer2, row.unit2, row.score2)
    match = Match(
        page=page,
        band=0,
        round=parse_round_label(row.round_name),
        a=a,
        b=b,
        classification=row.is_placement,
    )
    if row.winner:
        match.winner = a if same_person(row.winner, a.name) else b
        match.winner_source = WINNER_SCORE
    elif a.score and b.score and a.score.value is not None and b.score.value is not None:
        if a.score.value != b.score.value:
            match.winner = a if a.score.value > b.score.value else b
            match.winner_source = WINNER_SCORE
    match.warnings.append("this match was written out by hand from the page")
    return match


def _arrow(score: str) -> str | None:
    """The shoot-off arrow inside a score like ``5(9)``, if there is one."""
    if "(" not in score or ")" not in score:
        return None
    inside = score[score.index("(") + 1 : score.index(")")].strip()
    return inside or None


def _redecide_winner(match: Match) -> None:
    """Settle a corrected match's winner again from the scores it now carries.

    The winner is worked out while the page is read, which is before a hand
    correction is applied, so a correction that changes which archer scored
    more leaves the old winner behind. Page 42 of the February 2025 ranking
    tournament is the case: the operator swapped a transposed 4 and 6, and the
    row kept naming the archer who now holds the 4.

    Only a winner that came *from the scores* is revisited. Where the document
    stated the result some other way - the archer reprinted in the next column,
    a star, a bye - that statement outranks the scores and is left alone; those
    are exactly the cases the reader already trusts over a printed number.

    A **walkover** is revisited too, but only once both archers have a score.
    A walkover means one of them did not shoot, and that was read from the
    missing number; supplying it says they did. On page 42 the final was read
    as a walkover to Chetan because Bishal changmai's 4 never made it off the
    scan, and correcting the pair to 6-4 has to take the walkover with it.
    """
    a, b = match.a.score, match.b.score
    if a is None or b is None or a.value is None or b.value is None:
        return
    revisit = (WINNER_SCORE, WINNER_SHOOT_OFF, WINNER_WALKOVER, WINNER_SET_POINTS)
    if match.winner_source not in revisit:
        return
    if a.value == b.value:
        return
    match.winner = match.a if a.value > b.value else match.b
    match.winner_source = WINNER_SCORE


def _match_key(suspect) -> str:
    """A stable identifier for one match, so its answer survives a re-run."""
    round_code, first, second = suspect.match.key()
    return sha256_text(round_code, first, second)[:12]
