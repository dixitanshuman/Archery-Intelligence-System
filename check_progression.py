"""Verify each bracket against itself, by following the archers through it.

A bracket states the same fact twice: a match says who won, and the next round
says who turned up. Reading both and checking they agree needs nothing from
outside the document - no roster, no expected count - so it catches the errors
a count cannot see. A pairing read across a match boundary keeps the column's
arithmetic intact but puts an archer in the next round who lost, or never
played.

Two findings are separated because they mean different things.

*Contradiction* - an archer competes in a round after **losing** the round
before. The document cannot mean that, so something was read wrong: the
pairing, the scores, or the winner.

*Unseen* - an archer competes in a round they did not play. Usually a bye or a
walkover, which this corpus does not write down, so it is reported quietly.

The chain runs up the main draw only. In the formats that carry a lower bracket
the losers keep playing, but those matches are labelled ``Lower bracket`` or by
the placing they decide, and are not part of this chain.
"""

from __future__ import annotations

import collections
import sys

from openpyxl import load_workbook

from validate_eliminations import _shape_for

MATCHES = "Results/Master_Results_Elimination.xlsx"
COMPETITIONS = "Results/Master_Competitions.xlsx"

#: The main draw, largest round first. A format plays the tail of this list.
_CHAIN = ("R64", "R32", "R16", "Quarter", "Semi", "Final")


def _rows(path: str, sheet: str) -> list[dict]:
    book = load_workbook(path, read_only=True, data_only=True)
    table = book[sheet]
    stream = table.iter_rows(values_only=True)
    header = [str(cell).strip() for cell in next(stream)]
    out = [dict(zip(header, row)) for row in stream]
    book.close()
    return out


def _text(row: dict, field: str) -> str:
    return str(row.get(field) or "").strip()


def _key(row: dict) -> tuple[str, str, str]:
    return (_text(row, "Comp_Name"), _text(row, "Comp_Date"), _text(row, "Venue"))


def _is(one: str, other: str) -> bool:
    """Whether two names inside one bracket are the same archer.

    Deliberately *not* :func:`utils.names.same_person`. That is tuned for
    searching a twelve-thousand-name roster, where an initial has to be allowed
    to stand for a name - and inside a single bracket it is far too loose:
    it reads ``Sandiya`` and ``K. S. Vhenisa Sree`` as one person, and this
    check then accuses an archer of playing on after losing a match that was
    somebody else's. Two of the contradictions it reported were its own.

    Within one bracket of one document the same archer is spelled the same way
    or very nearly, so the test is an exact match on the set of name parts,
    with one allowance: a name the page truncated is a subset of the full one
    (``BANAVATH PRIYA`` of ``BANAVATH PRIYA VAISHNAVI``). Anything looser
    invents contradictions; anything stricter reports a truncation as an archer
    who never played, which is a note rather than a failure.
    """
    first = {part for part in one.casefold().split() if part}
    second = {part for part in other.casefold().split() if part}
    if not first or not second:
        return False
    return first <= second or second <= first


def _known(name: str) -> bool:
    """Whether a name is worth following. A blank or a bye is not an archer."""
    return bool(name) and name.upper() not in {"BYE", "NONE", "-", "AB", "DNS"}


def _seen_as(rows: list[dict]) -> tuple[list[str], list[str]]:
    """The winners and the losers of one round, by name."""
    winners: list[str] = []
    losers: list[str] = []
    for row in rows:
        a, b = _text(row, "archer1"), _text(row, "archer2")
        winner = _text(row, "winner")
        if not winner:
            # No winner recorded: neither archer can be contradicted by it, so
            # both count as having come through. Saying otherwise would report
            # the missing winner twice.
            winners.extend(x for x in (a, b) if _known(x))
            continue
        winners.append(winner)
        for other in (a, b):
            if _known(other) and not _is(other, winner):
                losers.append(other)
    return winners, losers


def main() -> int:
    types = {_key(r): _text(r, "Comp Type") for r in _rows(COMPETITIONS, "Competitions")}
    matches = _rows(sys.argv[1] if len(sys.argv) > 1 else MATCHES, "Matches")

    brackets: dict[tuple, dict[str, list[dict]]] = collections.defaultdict(
        lambda: collections.defaultdict(list)
    )
    for row in matches:
        category = " ".join(
            _text(row, field) for field in ("Event Name", "Gender", "Event Level")
        )
        brackets[(_key(row), category)][_text(row, "Round")].append(row)

    contradictions: list[str] = []
    unseen = 0
    checked = 0

    for (comp, category), rounds in sorted(brackets.items()):
        shape = _shape_for(types.get(comp, ""), comp[0])
        played = [r for r in _CHAIN if shape is None or r in shape]
        for earlier, later in zip(played, played[1:]):
            if earlier not in rounds or later not in rounds:
                continue
            checked += 1
            winners, losers = _seen_as(rounds[earlier])
            for row in rounds[later]:
                for who in (_text(row, "archer1"), _text(row, "archer2")):
                    if not _known(who):
                        continue
                    if any(_is(who, w) for w in winners):
                        continue
                    if any(_is(who, l) for l in losers):
                        contradictions.append(
                            f"  {comp[0][:42]:44s} {comp[1]:11s} {category:26s} "
                            f"{who[:24]:26s} lost in {earlier}, competes in {later}"
                        )
                    else:
                        unseen += 1

    print("BRACKET PROGRESSION")
    print(f"  {checked} round-to-round transition(s) checked "
          f"across {len(brackets)} bracket(s)")
    print(f"  [{'FAIL' if contradictions else 'PASS'}] "
          f"no archer competes in a round after losing the one before"
          + (f" - {len(contradictions)}" if contradictions else ""))
    for line in contradictions[:40]:
        print(line)
    if len(contradictions) > 40:
        print(f"      ... and {len(contradictions) - 40} more")
    print(f"  [note] {unseen} archer(s) appear in a round they did not play - "
          f"expected where they had a bye or a walkover")
    return 1 if contradictions else 0


if __name__ == "__main__":
    raise SystemExit(main())
