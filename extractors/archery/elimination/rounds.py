"""What a bracket column is called, and where it sits in the progression.

Every bracket page names its columns in a header line, and the vocabulary
varies from document to document while meaning the same thing. Measured across
the corpus, one stage is written all of these ways::

    1/8 EL      1/8 ELIMINATION     1/8 Elimination     1\\8 Elimination
    Semi Final  SEMIFINALS          Semi-Final          Semi - Final    Semi
    Final       FINALS              GOLD MEDAL MATCH    Gold Medal Match

So the label is normalised to a :class:`Round` carrying three things: the
printed label (kept verbatim, because a reader checking the PDF wants to see
what it says), a stable code for grouping, and an order number.

**The order number is what makes progression analysis possible.** "How far did
this archer get" is a comparison, and comparing "1/16" with "Semi Final" needs
them on one scale. Larger means later, so the deepest round an athlete reached
is ``max(order)`` over their matches, and "lost in the quarter-final" is a
number rather than a string test.

The fractions are World Archery's own notation: ``1/8`` is the round that
leaves eight archers standing, so it is shot by sixteen. That is why ``1/8``
comes *after* ``1/16`` in the order below and not before.

Anything unrecognised keeps its printed label, gets the code ``Unknown`` and
order ``0``, and is reported rather than guessed at - a wrong stage would put a
first-round exit in the medal matches.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

__all__ = [
    "Round",
    "FINAL_ORDER",
    "ROUND_UNKNOWN",
    "parse_round_label",
    "looks_like_round_label",
    "ROUND_LABEL_PATTERN",
]


@dataclass(frozen=True, slots=True)
class Round:
    """One stage of an elimination bracket."""

    #: Stable identity for grouping: ``1/16``, ``1/4``, ``Semifinal``, ``Final``.
    code: str
    #: Exactly what the document printed, for anyone checking against the PDF.
    label: str
    #: Position in the progression. Larger is later; 0 means unrecognised.
    order: int
    #: True for the two matches that decide medals.
    is_medal: bool = False
    #: How the round is written in the output: ``R64``, ``R16``, ``Quarter``,
    #: ``Semi``, ``Final``, ``Bronze``. The fractions are World Archery's own
    #: notation and are kept in ``code`` for grouping, but ``1/8`` reads as
    #: "eighth-final" and is easily taken for the round of eight, which it is
    #: not - it is the round of sixteen. ``R16`` cannot be misread.
    name: str = ""

    @property
    def is_known(self) -> bool:
        return self.order > 0


ROUND_UNKNOWN: Final[Round] = Round(code="Unknown", label="", order=0, name="Unknown")

#: Order numbers. Gaps are deliberate: a document using a draw size this corpus
#: has not shown yet slots in without renumbering the ones already written.
_FRACTION_ORDER: Final[dict[int, int]] = {
    128: 10,
    96: 15,
    64: 20,
    48: 25,
    32: 30,
    24: 35,
    16: 40,
    8: 50,
    4: 60,  # the quarter-final, however it is spelt
    2: 70,  # the semi-final
    1: 80,  # the final
}

_SEMIFINAL_ORDER: Final[int] = _FRACTION_ORDER[2]
FINAL_ORDER: Final[int] = _FRACTION_ORDER[1]
_FINAL_ORDER: Final[int] = FINAL_ORDER

#: ``1/8 EL``, ``1/16 ELIMINATION``, ``1\\8 Elimination``. The backslash form is
#: a real spelling in this corpus, not a typo on our side.
_FRACTION = re.compile(r"\b1\s*[/\\]\s*(\d{1,3})\b")

#: Word forms, longest first so "Quarter Final" cannot be read as "Final".
_WORD_ROUNDS: Final[tuple[tuple[re.Pattern[str], str, int, bool], ...]] = (
    (re.compile(r"\bgold\b.*\bmatch\b|\bgold\s*medal\b", re.I), "Final", _FINAL_ORDER, True),
    (re.compile(r"\bbronze\b", re.I), "Bronze", _FINAL_ORDER, True),
    (re.compile(r"\bquarter\s*-?\s*finals?\b", re.I), "1/4", _FRACTION_ORDER[4], False),
    (re.compile(r"\bsemi\s*-?\s*finals?\b|\bsemifinals?\b", re.I), "Semifinal", _SEMIFINAL_ORDER, False),
    # Bare "Semi" is a column header in several documents. Tested after the
    # spelt-out forms so it only catches what they missed.
    (re.compile(r"^\s*semis?\s*$", re.I), "Semifinal", _SEMIFINAL_ORDER, False),
    (re.compile(r"\bfinals?\b", re.I), "Final", _FINAL_ORDER, True),
)

#: How each round is written in the output. A ``1/N`` round is shot by ``2N``
#: archers, so the "1/8 elimination" is the round of sixteen.
_NAMES: Final[dict[str, str]] = {
    "1/4": "Quarter",
    "Semifinal": "Semi",
    "Final": "Final",
    "Bronze": "Bronze",
    "Unknown": "Unknown",
}


def _display_name(code: str) -> str:
    """``R16`` / ``Quarter`` / ``Semi`` / ``Final`` for a round code."""
    if code in _NAMES:
        return _NAMES[code]
    if code.startswith("1/"):
        return f"R{int(code[2:]) * 2}"
    return code

#: Recognises a header cell as naming a round at all. Used to find the header
#: line on a page before any of it is interpreted.
ROUND_LABEL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(1\s*[/\\]\s*\d{1,3}|quarter\s*-?\s*finals?|semi\s*-?\s*finals?|semifinals?"
    r"|\bfinals?\b|\bgold\b|\bbronze\b|\belimination\b|\bel\b)",
    re.I,
)


def looks_like_round_label(text: str) -> bool:
    """Whether *text* could be a bracket column heading.

    Deliberately loose - it only decides which line to interpret, and
    :func:`parse_round_label` makes the real decision.
    """
    stripped = text.strip()
    if not stripped or len(stripped) > 40:
        return False
    return bool(ROUND_LABEL_PATTERN.search(stripped))


def parse_round_label(text: str) -> Round:
    """Interpret one bracket column heading.

    >>> parse_round_label("1/16 ELIMINATION").code
    '1/16'
    >>> parse_round_label("1/8 EL").name
    'R16'
    >>> parse_round_label("Semi - Final").order == parse_round_label("SEMIFINALS").order
    True
    >>> parse_round_label("GOLD MEDAL MATCH").is_medal
    True
    >>> parse_round_label("Round of nothing").is_known
    False
    """
    label = " ".join(str(text or "").split())
    if not label:
        return ROUND_UNKNOWN

    # The fraction is tested first because "1/2 EL" and "Semi Final" name the
    # same stage, and a document that prints both must produce one code.
    if match := _FRACTION.search(label):
        denominator = int(match.group(1))
        order = _FRACTION_ORDER.get(denominator, 0)
        if denominator == 1:
            return _round("Final", label, _FINAL_ORDER, is_medal=True)
        if denominator == 2:
            return _round("Semifinal", label, _SEMIFINAL_ORDER)
        if order:
            return _round(f"1/{denominator}", label, order)
        return _round("Unknown", label, 0)

    for pattern, code, order, is_medal in _WORD_ROUNDS:
        if pattern.search(label):
            return _round(code, label, order, is_medal=is_medal)

    return _round("Unknown", label, 0)


def _round(code: str, label: str, order: int, *, is_medal: bool = False) -> Round:
    return Round(
        code=code, label=label, order=order, is_medal=is_medal, name=_display_name(code)
    )
