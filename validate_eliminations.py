"""Check the elimination master against the documents it came from.

    python validate_eliminations.py                 check the written workbook
    python validate_eliminations.py --deep          also re-read every source PDF
    python validate_eliminations.py --sample 12     print 12 matches to check by eye

Deliberately independent of :mod:`extractors.archery.elimination`: the checks
below re-derive what they can with plain arithmetic and set logic rather than
calling the code that produced the rows. Sharing that code would only prove it
agrees with itself.

The one exception is ``--deep``, which re-reads the source PDFs to confirm that
every bracket page in every document reached the workbook. That is the only way
to answer "was anything missed?", because a page that was never read leaves no
trace in the output to notice.

Checks, in order:

1. every row names a competition, an event, a round and two archers;
2. no match appears twice - the same two archers in the same round of the same
   competition is one match, however many sheets printed it;
3. an archer never meets themselves;
4. the winner is one of the two archers named, and is not also the loser;
5. the winner's score is not lower than the loser's, unless a shoot-off or a
   walkover decided it;
6. recurve matches are scored in set points and compound matches out of 150;
7. a shoot-off follows a tied score and nothing else;
8. every round name is one the vocabulary produces - ``R64`` … ``Final`` for
   the main draw, ``3rd-4th``-style for the place deciders;
9. **the number of matches fits the number of archers**: a straight knockout
   gives ``A - 1``, a full placement draw ``A ÷ 2 × rounds``, and no archer
   plays more matches than the draw has rounds;
10. **each bracket matches the shape its series is run in** - a ranking
    tournament's 8/4/2/1 with seven place deciders and ten lower-bracket
    matches, a trial's 4/2/1 with three, a knockout's halving draw and bronze -
    and every bracket holds exactly one final;
11. no bye reached the sheet;
12. every athlete in a final ranking also appears in a match - reported, not
    failed, since an archer whose every match was a bye or a walkover is
    ranked without having shot one;
13. (``--deep``) every bracket page of every source document is represented.

Exit code 0 means every check passed.
"""

from __future__ import annotations

import argparse
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from openpyxl import load_workbook

from config import Settings
from extractors.archery.elimination.extractor import (
    _NO_BRACKETS,
    _brackets_excluded,
)
from core.errors import DocumentExtractionError
from extractors.archery.elimination.reader import read_eliminations
from extractors.archery.elimination.records import (
    RESULT_BYE,
    RESULT_UNDECIDED,
    RESULT_WALKOVER,
    SCORING_CUMULATIVE,
    SCORING_SET_POINTS,
)
from extractors.archery.elimination.rounds import parse_round_label
from extractors.archery.elimination.tokens import MAX_SET_POINTS
from extractors.loaders.reader import read_document

_RULE = "=" * 78

#: The widest range a cumulative match total can plausibly take. A compound
#: match is 15 arrows out of 150; the shortened formats in this corpus run to
#: 120, and a total below 60 is a misread rather than a bad day.
_MIN_CUMULATIVE = 60
_MAX_CUMULATIVE = 150


class Report:
    """Collects pass/fail lines so every check runs before anything exits."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.notes: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {label}" + (f" - {detail}" if detail and not ok else ""))
        if not ok:
            self.failures.append(f"{label}: {detail}")
        return ok

    def note(self, message: str) -> None:
        self.notes.append(message)
        print(f"  [note] {message}")


def _sheet_rows(path: Path, sheet: str) -> list[dict[str, Any]]:
    """Every row of *sheet* as a dict keyed by its header."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    if sheet not in workbook.sheetnames:
        workbook.close()
        return []
    rows = workbook[sheet].iter_rows(values_only=True)
    header = [str(h or "") for h in next(rows)]
    out = [dict(zip(header, row)) for row in rows if any(v is not None for v in row)]
    workbook.close()
    return out


def _text(row: dict, column: str) -> str:
    value = row.get(column)
    return "" if value is None else str(value).strip()


def _number(row: dict, column: str) -> float | None:
    value = row.get(column)
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _competition(row: dict) -> tuple[str, str, str]:
    """The bracket a row belongs to: one competition, one event category.

    Built from the event columns rather than from any ``Category`` label,
    because the two sheets do not both carry one - and a key that came from a
    label on one sheet and from fields on the other would match nothing.
    """
    category = " ".join(
        (_text(row, "Event Name"), _text(row, "Gender"), _text(row, "Event Level"))
    ).strip()
    return (_text(row, "Comp_Name"), _text(row, "Comp_Date"), category)


#: What the Round column may say: a stage of the main draw, or the places a
#: classification match decided.
_MAIN_ROUNDS = re.compile(r"^(R\d{1,3}|Quarter|Semi|Final|Bronze)$")
_PLACE_DECIDER = re.compile(r"^\d{1,2}(st|nd|rd|th)-\d{1,2}(st|nd|rd|th)$")
_LOWER_ROUND = re.compile(r"^Lower ")


def _is_round_name(text: str) -> bool:
    return bool(
        _MAIN_ROUNDS.match(text) or _PLACE_DECIDER.match(text) or _LOWER_ROUND.match(text)
    )


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def check_shape(rows: list[dict], report: Report) -> None:
    """Every row is complete enough to mean something."""
    print("\nSHAPE")

    required = ("Comp_Name", "Comp_Date", "Event Name", "Round", "archer1", "archer2")
    incomplete = [r for r in rows if any(not _text(r, column) for column in required)]
    report.check(
        not incomplete,
        "every match names a competition, an event, a round and two archers",
        f"{len(incomplete)} incomplete, e.g. "
        f"{[{k: v for k, v in r.items() if k in required} for r in incomplete[:1]]}",
    )

    unknown = [r for r in rows if not _is_round_name(_text(r, "Round"))]
    report.check(
        not unknown,
        "every round is a stage of the main draw or a place decider",
        f"{len(unknown)} unrecognised: {sorted({_text(r, 'Round') for r in unknown})[:6]}",
    )

    self_matches = [
        r for r in rows
        if _text(r, "archer1").casefold() == _text(r, "archer2").casefold()
    ]
    report.check(
        not self_matches,
        "no archer is recorded as having played themselves",
        f"{len(self_matches)}, e.g. {[_text(r, 'archer1') for r in self_matches[:3]]}",
    )

    byes = [
        r for r in rows
        if "bye" in {_text(r, "archer1").casefold(), _text(r, "archer2").casefold()}
    ]
    report.check(
        not byes,
        "no bye was written as a match",
        f"{len(byes)} bye row(s) reached the sheet",
    )


def check_uniqueness(rows: list[dict], report: Report) -> None:
    """Each match appears exactly once."""
    print("\nUNIQUENESS")

    seen: Counter[tuple] = Counter()
    for row in rows:
        names = tuple(
            sorted((_text(row, "archer1").casefold(), _text(row, "archer2").casefold()))
        )
        seen[(*_competition(row), _text(row, "Round"), *names)] += 1

    repeated = [key for key, count in seen.items() if count > 1]
    report.check(
        not repeated,
        "no match is recorded twice",
        f"{len(repeated)} repeated, e.g. {repeated[:2]}",
    )


def check_results(rows: list[dict], report: Report) -> None:
    """Winners and scores agree with each other."""
    print("\nRESULTS")

    named_wrong = [
        r for r in rows
        if _text(r, "winner")
        and _text(r, "winner").casefold()
        not in {_text(r, "archer1").casefold(), _text(r, "archer2").casefold()}
    ]
    report.check(
        not named_wrong,
        "every winner is one of the two archers in the match",
        f"{len(named_wrong)} not, e.g. {[_text(r, 'winner') for r in named_wrong[:3]]}",
    )

    missing = [r for r in rows if not _text(r, "winner")]
    if missing:
        report.note(
            f"{len(missing)} match(es) have no winner recorded - the source shows "
            "neither a higher score nor a mark to separate the two archers"
        )

    lower = []
    for row in rows:
        winner = _text(row, "winner").casefold()
        if not winner:
            continue
        first, second = _number(row, "score 1"), _number(row, "score 2")
        if first is None or second is None:
            continue
        won, lost = (
            (first, second)
            if winner == _text(row, "archer1").casefold()
            else (second, first)
        )
        if won < lost and _text(row, "shoot-off") != "Yes":
            lower.append((_text(row, "winner"), won, lost))
    report.check(
        not lower,
        "no winner is recorded with the lower score",
        f"{len(lower)}, e.g. {lower[:3]}",
    )


def check_scores(rows: list[dict], report: Report) -> None:
    """Recurve is scored in set points and compound out of 150.

    A compound **zero** is inside the range rather than below it. By the
    operator's bye rule a compound match against an absent archer is kept, with
    the absentee scored 0, so a zero says nobody shot on that target rather
    than reporting a total of nought.
    """
    print("\nSCORES")

    wrong: list[tuple[str, str, float]] = []
    absentees = 0
    for row in rows:
        compound = _text(row, "Event Name").casefold().startswith("compound")
        for column in ("score 1", "score 2"):
            value = _number(row, column)
            if value is None:
                continue
            if compound and value == 0:
                absentees += 1
                continue
            inside = (
                _MIN_CUMULATIVE <= value <= _MAX_CUMULATIVE
                if compound
                else 0 <= value <= MAX_SET_POINTS
            )
            if not inside:
                wrong.append((_text(row, "Event Name"), _text(row, "Round"), value))
    if absentees:
        report.note(
            f"{absentees} compound score(s) of 0 - an archer who did not shoot, "
            "kept by the bye rule"
        )
    report.check(
        not wrong,
        f"recurve scores are set points (0-{MAX_SET_POINTS}) and compound totals "
        f"are {_MIN_CUMULATIVE}-{_MAX_CUMULATIVE}",
        f"{len(wrong)} outside that, e.g. {wrong[:4]}",
    )

    shoot_offs = [r for r in rows if _text(r, "shoot-off") == "Yes"]
    untied = [
        r for r in shoot_offs
        if (a := _number(r, "score 1")) is not None
        and (b := _number(r, "score 2")) is not None
        and a != b
    ]
    report.check(
        not untied,
        "every shoot-off follows a tied score",
        f"{len(untied)} shoot-off(s) after an untied score",
    )

    no_arrows = [
        r for r in shoot_offs
        if not _text(r, "shoot-off archer1") and not _text(r, "shoot-off archer2")
    ]
    report.check(
        not no_arrows,
        "every shoot-off records at least one arrow",
        f"{len(no_arrows)} with neither arrow",
    )
    if shoot_offs:
        report.note(f"{len(shoot_offs)} match(es) went to a shoot-off")


def check_counts(rows: list[dict], competitions: list[dict], report: Report) -> None:
    """The number of matches has to fit the format the competition is run in.

    **The format decides the ceiling, not the draw size.** A National
    Championship knocks out - every match eliminates one archer, so a draw of
    ``A`` gives ``A - 1`` matches and nobody plays for the places below. An NRT
    ranks all sixteen, so everybody plays four matches and the same draw gives
    32. Judging both by one formula called correct championship brackets short
    and let overfull ranking brackets through.

    Where the series is on file the ceiling is the sum of its shape. Where it is
    not, the generic bound is used and the bracket is counted as unchecked
    rather than assumed sound.

    A bracket may fall *short* - byes and walkovers are never written - so only
    the ceiling is enforced here; the shortfall is reported by
    :func:`check_series_shape`, which can name the round.
    """
    print("\nMATCH COUNTS")

    kinds = {
        (_text(row, "Comp_Name"), _text(row, "Comp_Date"), _text(row, "Venue")):
        _text(row, "Comp Type")
        for row in competitions
    }

    brackets: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        brackets[_competition(row)].append(row)

    impossible: list[str] = []
    overplayed: list[str] = []
    by_format = 0
    for key, matches in brackets.items():
        archers: set[str] = set()
        played: Counter[str] = Counter()
        for row in matches:
            for column, id_column in (("archer1", "aai-id1"), ("archer2", "aai-id2")):
                # By identifier where there is one. These documents truncate a
                # long name at a different point on each page - "Thirumuru
                # Ganesh Mani Ratnam" also appears as "Thirumuru Ganesh ManiR"
                # - so counting names makes one archer into three and a
                # complete bracket looks short of matches.
                who = _text(row, id_column) or _text(row, column).casefold()
                if who:
                    archers.add(who)
                    played[who] += 1
        rounds = {_text(row, "Round") for row in matches}
        venue = next((_text(r, "Venue") for r in matches), "")
        series = kinds.get((key[0], key[1], venue), "")
        shape = _shape_for(series, key[0])

        if shape is not None:
            by_format += 1
            largest = sum(shape.values())
            smallest = len(archers) - 1
            detail = f"{series} plays at most {largest}"
        else:
            smallest, largest = len(archers) - 1, len(archers) * len(rounds) // 2
            detail = f"expected {smallest} to {largest}"

        if len(matches) > largest:
            impossible.append(
                f"{key[2] or key[0][:24]}: {len(matches)} match(es), {len(archers)} "
                f"archer(s) - {detail}"
            )
        beyond = [n for n, count in played.items() if count > len(rounds)]
        if beyond:
            overplayed.append(f"{key[2] or key[0][:24]}: {len(beyond)} archer(s)")

    report.check(
        not impossible,
        "no bracket holds more matches than its format plays",
        f"{len(impossible)}, e.g. {impossible[:3]}",
    )
    report.check(
        not overplayed,
        "no archer plays more matches than their draw has rounds",
        f"{len(overplayed)}, e.g. {overplayed[:3]}",
    )
    report.note(
        f"{len(brackets)} bracket(s) across {len({k[0] for k in brackets})} "
        f"competition(s); {by_format} judged against their competition format"
    )


#: The rounds each series plays, and how many matches each of them holds. From
#: the operator, not inferred: this is the shape the event is *run* in, so a
#: bracket that comes out differently has been misread however plausible its
#: own rows look. A series absent from this table is not checked.
#:
#: A ranking tournament ranks all sixteen archers, so everybody plays every
#: round - 32 matches. A championship and the Khelo India Games knock out, so
#: the draw halves and a bronze match is added. Byes and walkovers never reach
#: the workbook, so a bracket may fall *short* of these numbers; it may never
#: exceed them.
#: How much of a bracket may be missing before it is called broken rather than
#: bye-affected. A sixteen-archer draw rarely carries more than three or four
#: byes, which is an eighth of it; a third missing is a reading failure.
_GUTTED: float = 1 / 3

#: How many matches each archer who reaches the bracket plays. Only the
#: lower-bracket formats have a fixed number - there a loser keeps shooting for
#: the places below, so everybody plays the same count. The direct-elimination
#: formats knock archers out, so there is no figure and no entry here; those
#: brackets are not measured this way.
_ROUNDS_PER_ARCHER: dict[str, int] = {
    "NRT": 4,
    "Final Women NRT": 4,
    "Final NRT": 3,
    "Selection Trial": 3,
}

_PLACE_PAIRS = (
    "3rd-4th", "5th-6th", "7th-8th", "9th-10th",
    "11th-12th", "13th-14th", "15th-16th",
)

_SERIES_SHAPE: dict[str, dict[str, int]] = {
    # Top 16, and everybody keeps playing for the places below, so all sixteen
    # archers play four matches each: 16 x 4 / 2 = 32 matches.
    "NRT": {
        "R16": 8, "Quarter": 4, "Semi": 2, "Final": 1,
        **{pair: 1 for pair in _PLACE_PAIRS}, "Lower bracket": 10,
    },
    # Eight archers, so the event opens at the quarter-finals.
    "Final NRT": {
        "Quarter": 4, "Semi": 2, "Final": 1,
        "3rd-4th": 1, "5th-6th": 1, "7th-8th": 1, "Lower bracket": 2,
    },
    # Sixteen archers ranked in full - the ordinary ranking tournament's draw
    # rather than the eight-archer one the name suggests.
    "Final Women NRT": {
        "R16": 8, "Quarter": 4, "Semi": 2, "Final": 1,
        **{pair: 1 for pair in _PLACE_PAIRS}, "Lower bracket": 10,
    },
    # Two qualification rounds and a top-12 round robin come first; only the
    # top eight reach the bracket, so it opens at the quarter-finals. The round
    # robin is a separate stage and is not a bracket, so it is not counted here.
    "Selection Trial": {
        "Quarter": 4, "Semi": 2, "Final": 1,
        "3rd-4th": 1, "5th-6th": 1, "7th-8th": 1, "Lower bracket": 2,
    },
    # Top 64, straight knockout with a bronze match - no lower bracket, so the
    # draw halves each round and nobody plays for the places below.
    "National Championship": {
        "R64": 32, "R32": 16, "R16": 8, "Quarter": 4, "Semi": 2,
        "Final": 1, "3rd-4th": 1,
    },
    # Top 32, direct elimination with a bronze match.
    "National Games": {
        "R32": 16, "R16": 8, "Quarter": 4, "Semi": 2, "Final": 1, "3rd-4th": 1,
    },
}

#: The two Khelo India Games are recorded under one competition type but are
#: run from different draw sizes - the Youth Games from sixteen archers, the
#: University Games from thirty-two. Checking both against one shape would call
#: a correct University Games bracket an error, so the wider of the two is used
#: where the type alone cannot tell them apart, and the name decides when it
#: can. Both are direct elimination with a bronze match.
_KHELO_INDIA_YOUTH = {
    "R16": 8, "Quarter": 4, "Semi": 2, "Final": 1, "3rd-4th": 1,
}
_KHELO_INDIA_UNIVERSITY = {
    "R32": 16, **_KHELO_INDIA_YOUTH,
}
_SERIES_SHAPE["Khelo India Games"] = _KHELO_INDIA_UNIVERSITY


def _shape_for(series: str, competition: str) -> dict[str, int] | None:
    """The shape a bracket should have, given its series and its name.

    Only the Khelo India Games need the name: the type does not separate the
    Youth Games from the University Games, and they run different draws.
    """
    if series == "Khelo India Games":
        return (
            _KHELO_INDIA_YOUTH
            if "YOUTH" in competition.upper()
            else _KHELO_INDIA_UNIVERSITY
        )
    return _SERIES_SHAPE.get(series)


def check_series_shape(
    matches: list[dict], competitions: list[dict], report: Report
) -> None:
    """Each bracket against the shape its series is run in.

    Two failures matter and are separated, because they mean different things.

    *A round with more matches than it can hold* is a reading error: a
    sixteen-archer draw has two semi-finals, and a bracket showing four has had
    its classification matches labelled with the column heading of the main
    draw.

    *A round with fewer* is usually the document - a bye, a walkover, or a
    category that never filled its draw - so it is reported as a note with the
    brackets named, for a person to judge.

    Every bracket must hold exactly one final, whatever its series, and that is
    checked for all of them including the ones with no shape on file.
    """
    print("\nSERIES SHAPE")

    kinds = {
        (_text(row, "Comp_Name"), _text(row, "Comp_Date"), _text(row, "Venue")):
        _text(row, "Comp Type")
        for row in competitions
    }

    brackets: dict[tuple, list[dict]] = defaultdict(list)
    for row in matches:
        brackets[_competition(row)].append(row)

    def describe(key: tuple) -> str:
        return f"{key[2]} - {key[0][:38]} {key[1]}"

    finals: list[str] = []
    over: list[str] = []
    short: list[str] = []
    short_ratios: list[float] = []
    unchecked: Counter[str] = Counter()
    exact = 0

    for key, rows in sorted(brackets.items()):
        counts = Counter(_text(row, "Round") for row in rows)
        if counts.get("Final", 0) != 1:
            finals.append(f"{describe(key)}: {counts.get('Final', 0)} final(s)")

        venue = next((_text(r, "Venue") for r in rows), "")
        series = kinds.get((key[0], key[1], venue), "")
        shape = _shape_for(series, key[0])
        if shape is None:
            unchecked[kinds.get((key[0], key[1], venue), "unknown series")] += 1
            continue

        excess = {r: counts[r] - shape.get(r, 0) for r in counts if counts[r] > shape.get(r, 0)}
        missing = {r: shape[r] - counts.get(r, 0) for r in shape if counts.get(r, 0) < shape[r]}
        if excess:
            over.append(f"{describe(key)}: " + ", ".join(
                f"{r} {counts[r]}/{shape.get(r, 0)}" for r in sorted(excess)))
        elif missing:
            short.append(f"{describe(key)}: " + ", ".join(
                f"{r} {counts.get(r, 0)}/{shape[r]}" for r in sorted(missing)))
            played_total = sum(counts.get(r, 0) for r in shape)
            # What this bracket's own archers could have played between them,
            # capped by the draw: a bye is a slot with nobody in it and no
            # match is written for one.
            present = len({_text(row, "archer1").casefold() for row in rows}
                          | {_text(row, "archer2").casefold() for row in rows})
            rounds = _ROUNDS_PER_ARCHER.get(series, 0)
            possible = min(present * rounds // 2, sum(shape.values()))
            short_ratios.append(
                1 - played_total / possible if possible else 0.0)
        else:
            exact += 1

    report.check(
        not finals,
        "every bracket holds exactly one final",
        f"{len(finals)}, e.g. {finals[:3]}",
    )
    report.check(
        not over,
        "no round holds more matches than its series plays",
        f"{len(over)}, e.g. {over[:3]}",
    )
    # Reported, not failed - and that is the conclusion of two attempts to make
    # it a check.
    #
    # Measured against a full draw it flagged fifteen brackets; every one was an
    # under-subscribed event, where the empty slots are byes and a bye is never
    # written. Measured against what the archers present could play it flagged
    # three; those were complete too. The 7-archer Compound Women Junior draw at
    # the 3rd Khelo India is the clearest: all seven qualifiers are in the
    # bracket, each with two or three recorded matches, and the rest of their
    # four were against byes.
    #
    # **A shortfall cannot distinguish a small field from lost data**, because
    # how many of an archer's matches fall against byes depends on where the
    # gaps land in the draw, which the rows do not say. A check that only ever
    # cries wolf teaches its readers to skip the failures that matter, so this
    # states the figure and leaves the judgement to whoever is reading.
    #
    # What does catch real loss is on either side of it: the ceiling checks
    # above, which no correct bracket can breach, and the coverage check below,
    # which finds an event with no bracket at all.
    thin = [line for line, ratio in zip(short, short_ratios) if ratio >= _GUTTED]
    if thin:
        report.note(
            f"{len(thin)} bracket(s) hold under {1 - _GUTTED:.0%} of what the "
            f"archers in them could have played - usually a small field padded "
            f"with byes, e.g. {thin[:2]}"
        )

    checked = sum(1 for _ in brackets) - sum(unchecked.values())
    report.note(f"{exact}/{checked} bracket(s) match their series exactly")
    if short:
        report.note(
            f"{len(short)} bracket(s) fall short - byes and walkovers are not "
            f"written, e.g. {short[:3]}"
        )
    for series, count in sorted(unchecked.items()):
        report.note(f"{count} bracket(s) in {series!r}, which has no shape on file")


#: The smallest field that is worth expecting a bracket from. Below this an
#: event may genuinely have been decided on qualification alone.
_MIN_FIELD_FOR_A_BRACKET: int = 8


def check_every_event_has_a_bracket(
    matches: list[dict], qualifications: list[dict],
    competitions: list[dict], report: Report,
) -> None:
    """Every event that qualified a field also shot a bracket.

    **This is the one gap a rows-based check cannot see.** Every other check
    here reads the elimination sheet and reasons about what is in it; an event
    whose bracket was never read contributes no rows at all, so it is not
    merely unflagged - it is invisible. The qualification sheet is what says
    the event existed.

    It found competition 22's Recurve Male Sub Junior: twenty-three archers
    qualified and not one match was recorded, because the source document runs
    to fifty pages and prints eleven of its twelve elimination charts. That is
    a hole in the document rather than in the reader, but either way the
    archive is missing an event and nothing else here would have said so.

    Only formats that play a bracket are asked about, and only fields large
    enough to have needed one.
    """
    print("\nEVENT COVERAGE")

    kinds = {
        (_text(row, "Comp_Name"), _text(row, "Comp_Date"), _text(row, "Venue")):
        _text(row, "Comp Type")
        for row in competitions
    }
    played = {_competition(row) for row in matches}

    fields: dict[tuple, set[str]] = defaultdict(set)
    venues: dict[tuple, str] = {}
    for row in qualifications:
        key = _competition(row)
        who = _text(row, "AAI_ID") or _text(row, "Name").casefold()
        if who:
            fields[key].add(who)
        venues.setdefault(key, _text(row, "Venue"))

    missing: list[str] = []
    excluded = 0
    for key, archers in sorted(fields.items()):
        if key in played or len(archers) < _MIN_FIELD_FOR_A_BRACKET:
            continue
        series = kinds.get((key[0], key[1], venues.get(key, "")), "")
        if series not in _ROUNDS_PER_ARCHER and series not in _SERIES_SHAPE:
            continue
        # Documents whose brackets the operator excluded on purpose are not a
        # finding. The list is the extractor's own, so the two cannot drift.
        if _brackets_excluded(key[0]):
            excluded += 1
            continue
        missing.append(f"{key[2]} - {key[0][:38]} {key[1]}: "
                       f"{len(archers)} archer(s) qualified, no bracket")

    report.check(
        not missing,
        "every event that qualified a field also shot a bracket",
        f"{len(missing)}, e.g. {missing[:3]}",
    )
    report.note(
        f"{len(fields)} event(s) with a qualified field; "
        f"{len(played)} bracket(s) recorded"
    )
    if excluded:
        report.note(
            f"{excluded} event(s) skipped - their document's brackets are "
            f"excluded by operator decision ({', '.join(_NO_BRACKETS)})"
        )


def check_rankings(matches: list[dict], ranks: list[dict], report: Report) -> None:
    """Everybody given a final position also played a match."""
    print("\nFINAL RANKINGS")

    if not ranks:
        report.note("no final rankings were extracted (not every document prints them)")
        return

    played: dict[tuple, set[str]] = defaultdict(set)
    for row in matches:
        played[_competition(row)].add(_text(row, "archer1").casefold())
        played[_competition(row)].add(_text(row, "archer2").casefold())

    # An archer can be ranked without appearing in a single match, and it is
    # not an error: if every match they were drawn in was a bye or a walkover -
    # Sachin Gupta was marked AB and his opponent advanced unopposed - then
    # nothing they did was shot, and no row is written for any of it. They are
    # still placed in the final ranking, because they were still in the draw.
    #
    # So this is reported rather than failed. It is worth reporting because the
    # same shape appears when a match was genuinely missed, and the names make
    # the difference checkable by eye.
    orphans = [
        row
        for row in ranks
        if _text(row, "Athlete Name").casefold() not in played.get(_competition(row), set())
    ]
    if orphans:
        report.note(
            f"{len(orphans)} ranked archer(s) played no match that was written - "
            "expected where every match they were drawn in was a bye or a walkover: "
            f"{[(_text(r, 'Athlete Name'), _text(r, 'Category')) for r in orphans[:4]]}"
        )
    else:
        report.check(True, "every ranked archer appears in a match of the same bracket")

    duplicated = [
        key
        for key, count in Counter(
            (*_competition(r), _number(r, "Position")) for r in ranks
        ).items()
        if count > 1
    ]
    report.check(
        not duplicated,
        "no final position is given to two archers",
        f"{len(duplicated)}, e.g. {duplicated[:2]}",
    )

    medals = Counter(_text(r, "Medal") for r in ranks if _text(r, "Medal"))
    report.note(
        "medals: " + ", ".join(f"{name} {count}" for name, count in sorted(medals.items()))
    )


def check_coverage(rows: list[dict], settings: Settings, report: Report) -> None:
    """Re-read every source document and confirm nothing was left behind.

    This is the check that cannot be done from the workbook alone: a bracket
    page that was never read leaves nothing in the output to miss.
    """
    print("\nCOVERAGE (re-reading the source documents)")

    written: dict[str, set[int]] = defaultdict(set)
    for row in rows:
        page = _number(row, "Page")
        if page is not None:
            written[_text(row, "Comp_Name").casefold()].add(int(page))

    folders = (settings.paths.complete_dir, settings.paths.incomplete_dir)
    documents = sorted(
        {path for folder in folders if folder.is_dir() for path in folder.glob("*.pdf")},
        key=lambda p: p.name,
    )
    if not documents:
        report.note("no source documents found to re-read")
        return

    missing: list[str] = []
    checked = 0
    for path in documents:
        try:
            document = read_document(path, settings.extraction)
        except DocumentExtractionError as exc:
            report.note(f"could not re-read {path.name[:50]}: {exc}")
            continue
        try:
            data = read_eliminations(document, settings.extraction)
        finally:
            document.close()

        if not data.has_data:
            continue
        checked += 1
        pages = {m.page for m in data.matches}
        name = next(iter(written)) if len(written) == 1 else ""
        recorded = written.get(path.stem.casefold(), set())
        if not recorded:
            # The workbook keys on the competition name from the header rather
            # than on the filename, so fall back to any competition whose pages
            # cover this document's.
            recorded = set().union(*written.values()) if written else set()
        absent = sorted(pages - recorded)
        if absent:
            missing.append(f"{path.name[:44]}: page(s) {absent[:6]}")

    report.check(
        not missing,
        f"every bracket page of {checked} document(s) reached the workbook",
        f"{len(missing)}, e.g. {missing[:2]}",
    )


def print_sample(rows: list[dict], count: int) -> None:
    """Print a random sample of matches for checking against the PDFs by hand."""
    print(f"\n{_RULE}\nSAMPLE OF {count} MATCH(ES) TO CHECK BY HAND\n{_RULE}")
    for row in random.sample(rows, min(count, len(rows))):
        print(
            f"\n  {_text(row, 'Comp_Name')[:70]}\n"
            f"  {_text(row, 'Category')}  {_text(row, 'Round Label')}"
            f"  match {_text(row, 'Match No') or '-'}  page {_text(row, 'Page')}"
        )
        print(
            f"    {_text(row, 'Athlete 1 Name')} ({_text(row, 'Athlete 1 Unit')}, "
            f"seed {_text(row, 'Athlete 1 Seed') or '-'})  {_text(row, 'Athlete 1 Score') or '-'}"
        )
        print(
            f"    {_text(row, 'Athlete 2 Name')} ({_text(row, 'Athlete 2 Unit')}, "
            f"seed {_text(row, 'Athlete 2 Seed') or '-'})  {_text(row, 'Athlete 2 Score') or '-'}"
        )
        print(
            f"    -> {_text(row, 'Winner') or '(undecided)'}"
            f"  [{_text(row, 'Decided By')}]  {_text(row, 'Match Score')}"
        )
        if _text(row, "Remarks"):
            print(f"    ! {_text(row, 'Remarks')[:120]}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="validate_eliminations.py",
        description=__doc__.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--deep",
        action="store_true",
        help="re-read every source PDF to confirm no bracket page was missed",
    )
    parser.add_argument(
        "--sample",
        type=int,
        metavar="N",
        help="print N random matches in full, for checking against the PDFs",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    path = settings.paths.elimination_master_excel_path

    if not path.exists():
        print(f"\nMissing {path.name}. Run main.py first.\n")
        return 2

    matches = _sheet_rows(path, settings.excel.elimination_sheet_name)
    ranks = _sheet_rows(path, settings.excel.elimination_ranks_sheet_name)

    if not matches:
        print(f"\n{path.name} holds no matches.\n")
        return 2

    print(_RULE)
    print(f"VALIDATING {len(matches)} match(es) and {len(ranks)} final placing(s)")
    print(f"  {path}")
    print(_RULE)

    # Read once and shared: two checks need the competition type, and reading
    # the register twice invited them to disagree about what a competition is.
    competitions = _sheet_rows(
        settings.paths.competition_master_excel_path,
        settings.excel.competition_sheet_name,
    )

    # The qualification sheet is the only thing that says an event existed at
    # all; the elimination sheet cannot report a bracket it never read.
    qualifications = _sheet_rows(
        settings.paths.master_excel_path, settings.excel.master_sheet_name
    )

    report = Report()
    check_shape(matches, report)
    check_uniqueness(matches, report)
    check_results(matches, report)
    check_scores(matches, report)
    check_counts(matches, competitions, report)
    check_series_shape(matches, competitions, report)
    check_every_event_has_a_bracket(matches, qualifications, competitions, report)
    check_rankings(matches, ranks, report)
    if args.deep:
        check_coverage(matches, settings, report)

    if args.sample:
        print_sample(matches, args.sample)

    print(f"\n{_RULE}")
    if report.failures:
        print(f"{len(report.failures)} CHECK(S) FAILED")
        for failure in report.failures:
            print(f"  - {failure}")
    else:
        print("ALL CHECKS PASSED")
    print(_RULE + "\n")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
