"""Reading the small pieces a bracket is built from.

A bracket cell is short and its meaning comes from its shape, so each shape is
given its own reader here rather than being pattern-matched inline. Every real
form in this corpus is covered, and each one is in the tests:

============== ====================================================
``6``          set points, or a compound total when it is large
``5,9``        five set points, decided by a shoot-off arrow of 9
``5,9*``       the same, and this archer won the shoot-off
``5,X``        shoot-off arrow was an X (an inner ten)
``149(10)``    compound total 149, shoot-off arrow 10
``147(10*)``   the same, star inside the bracket instead of outside
``DNS``        did not start - the opponent advances
``BYE``        no opponent was drawn
``#REF!``      a broken formula printed straight out of the source
============== ====================================================

The star is the only mark that says who won a tied match, so it is read
wherever it is placed. ``#REF!`` is kept as an explicit status rather than
discarded: it is a defect in the source document, and a report that silently
dropped it would leave a hole nobody could account for.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

__all__ = [
    "Score",
    "STATUS_OK",
    "STATUS_DNS",
    "STATUS_BYE",
    "STATUS_BROKEN",
    "parse_score",
    "is_integer",
    "as_integer",
    "as_target_label",
    "looks_like_name",
    "is_bye_text",
    "strip_loser_prefix",
    "PLACING",
    "parse_placing",
    "MATCH_MARKER",
    "looks_like_corrupted_marker",
    "parse_match_marker",
    "split_leading_score",
    "split_leading_seed",
    "split_trailing_score",
    "split_trailing_placing",
    "HEADER_WORDS",
    "is_heading_cell",
    "is_official_line",
    "MAX_SET_POINTS",
]

STATUS_OK: Final[str] = ""
STATUS_DNS: Final[str] = "dns"
STATUS_BYE: Final[str] = "bye"
STATUS_BROKEN: Final[str] = "broken"

#: Above this a value cannot be set points and must be a cumulative total.
#: Seven is the highest possible set score (three set wins and a tie).
MAX_SET_POINTS: Final[int] = 7

#: The plausible range of a cumulative match total. A compound match is 15
#: arrows out of 150; shortened formats in this corpus run to 120.
MIN_CUMULATIVE_SCORE: Final[int] = 60
MAX_CUMULATIVE_SCORE: Final[int] = 150


@dataclass(frozen=True, slots=True)
class Score:
    """One archer's result in one match, exactly as the bracket printed it."""

    raw: str
    value: int | None = None
    #: The shoot-off arrow, as printed: ``"10"``, ``"9"``, ``"X"``.
    shoot_off: str | None = None
    #: The document marked this archer as the winner of the shoot-off.
    starred: bool = False
    status: str = STATUS_OK

    @property
    def is_present(self) -> bool:
        return self.value is not None

    @property
    def went_to_shoot_off(self) -> bool:
        return self.shoot_off is not None

    @property
    def shoot_off_value(self) -> int | None:
        """The shoot-off arrow as a number, counting X as 10.

        X beats 10 on closeness to centre, not on value, and the bracket does
        not print the measurement - so a shoot-off of X against 10 cannot be
        decided from the numbers and is settled by the star instead.
        """
        if self.shoot_off is None:
            return None
        if self.shoot_off.upper() == "X":
            return 10
        return int(self.shoot_off) if self.shoot_off.isdigit() else None

    def describe(self) -> str:
        """The score as a person would write it, for a report or a question."""
        if self.status == STATUS_BYE:
            return "bye"
        if self.status == STATUS_DNS:
            return self.raw.upper() or "DNS"
        if self.value is None:
            return self.raw
        text = str(self.value)
        if self.shoot_off:
            text += f"({self.shoot_off})"
        return text


#: ``149``, ``5,9``, ``5,9*``, ``149(10)``, ``147(10*)``, ``5(X)``, ``5,10,X``.
#:
#: A shoot-off can itself be tied, and the archers shoot again: ``5,10,X`` is
#: five set points, a first tie arrow of 10 that settled nothing, and a second
#: of X that did. Every arrow is printed, so the notation repeats - and the one
#: that decided the match is the last. Python keeps the final repetition of a
#: repeated group, so ``comma`` holds exactly that.
_SCORE = re.compile(
    r"""^
    (?P<value>\d{1,3})
    (?:
        \s*\(\s*(?P<paren>\d{1,2}|X)\s*(?P<inner_star>\*?)\s*\)
      | (?:\s*,\s*(?P<comma>\d{1,2}|X))+
    )?
    (?P<star>\*?)
    $""",
    re.IGNORECASE | re.VERBOSE,
)

#: Did-not-start and its relatives. All mean the same thing for a bracket: the
#: archer was drawn but did not shoot, so the opponent advances unbeaten. ``AB``
#: and ``ABS`` are how these documents write "absent"; ``DQF`` is how they write
#: disqualified.
#:
#: These belong here rather than on a list of words that are not names, because
#: they are printed *in the score column*. Read as text, an outcome word joins
#: the fragment of the column to its right and takes over the name of the archer
#: standing there - which loses a real entrant and leaves the round unpairable.
#: Read as a score it closes its own column, exactly as ``6`` would.
_DNS = re.compile(
    r"^(DNS|DNF|DSQ|DQ|DQF|DISQUALIFIED|RET|RETIRED|WITHDRAWN|WD"
    r"|AB|ABS|ABSENT|ABD|W/?O|-{1,3})$",
    re.IGNORECASE,
)

#: A target written as a label rather than a bare number - ``T-5``, ``T.6``,
#: ``T7``. Recognising it matters twice over: read as text it becomes an
#: archer's name, and read as a plain number it is mistaken for the seed.
_TARGET_LABEL = re.compile(r"^T\s*[-._]?\s*(\d{1,3})$", re.IGNORECASE)

#: ``bye``, ``BYE``, and the ``byeee`` one document prints in a unit column.
_BYE = re.compile(r"^bye+$", re.IGNORECASE)

#: An Excel error printed into the PDF. Two documents carry these.
_BROKEN = re.compile(r"^#(REF|N/?A|VALUE|DIV/0|NAME)[!?]?$", re.IGNORECASE)

_INTEGER = re.compile(r"^\d{1,3}$")

#: ``1ST``, ``12th``, ``3rd`` - a final position in the ranking column.
PLACING: Final[re.Pattern[str]] = re.compile(r"^(\d{1,2})\s*(ST|ND|RD|TH)$", re.IGNORECASE)

#: The same, with the digits read as the letters a scanner mistakes them for.
#: The scanned document in this corpus returns "5th" as "Sth" and "1st" as
#: "Ist", which stops the row being recognised as a final position - and a
#: ranking row that is not recognised is read as one more archer in the last
#: column, which then holds an odd number and yields no matches at all.
#:
#: Confined to a full ordinal: the letters only count when what follows them is
#: "st", "nd", "rd" or "th" and the whole cell is nothing else, so no name of
#: three or four letters can be caught by it.
_SCANNED_DIGITS: Final[dict[str, str]] = {
    "S": "5", "I": "1", "L": "1", "O": "0", "Z": "2", "B": "8", "G": "6", "T": "7",
}
_SCANNED_PLACING: Final[re.Pattern[str]] = re.compile(
    r"^([\dSILOZBGT]{1,2})\s*(ST|ND|RD|TH)$", re.IGNORECASE
)

#: ``M#9``, ``M# 9``, ``M9``. The number is often glued to the hash.
MATCH_MARKER: Final[re.Pattern[str]] = re.compile(r"^M\s*#?\s*(\d{1,3})$", re.IGNORECASE)

#: A match label the source spreadsheet turned into a date before the PDF was
#: made: page 42 of the February 2025 ranking tournament runs ``M#9``,
#: ``Jan-00``, ``M#11``, ``M#12``, so ``Jan-00`` is where ``M#10`` belongs. A
#: cell holding a small number in a ``mmm-yy`` format renders this way, and
#: every serial from 1 to 31 renders *identically* - so the number cannot be
#: read back out of it. What matters is that it is a label and not a name:
#: left alone it clusters onto the archer beneath it and yields an archer
#: called "Jan-00 ROHIT KUMAR". The missing number is filled in afterwards from
#: the match's position, which is what ``fill_missing_numbers`` is for.
_CORRUPTED_MARKER: Final[re.Pattern[str]] = re.compile(
    r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-\d{2}$", re.IGNORECASE
)

#: ``Loser of M#5``, ``Loser of M# 5``, and the same run into the athlete's
#: name with no space, which is how the text layer renders it.
#: The match number is optional because a scan does not always give it: page
#: 31 of the February 2025 ranking tournament reads ``Loser of M#s`` and
#: ``Loser of Mw``. Without this the whole label is taken for an archer's name,
#: and "Loser of M#s" goes into the data as a competitor who identifies nobody.
#: With it, the label is stripped and what remains - a stray letter - fails
#: :func:`looks_like_name`, so the slot is left empty rather than filled with
#: nonsense.
_LOSER_OF = re.compile(
    r"^\s*Loser\s*of\s*(?:M\s*#?\s*)?(\d{1,3})?\s*", re.IGNORECASE
)

#: Words that mark a cell as part of a column heading rather than data.
HEADER_WORDS: Final[re.Pattern[str]] = re.compile(
    r"^(T\.?\s*No\.?|Athlete\s*Name|Name|State\s*/?\s*U[tT]?\.?|State|Unit|Rank|Score|Socre"
    r"|Point|Points|Set|Sets|AAI\s*ID|S\.?\s*No\.?|Medal)$",
    re.IGNORECASE,
)

#: The individual words a column heading is built from. Headings run together
#: in the text layer - ``T.No Rank``, ``Rank Score T.No``, ``State/Ut`` - so a
#: cell is recognised as a heading by every one of its words being one of
#: these, rather than by matching the cell as a whole.
_HEADING_VOCABULARY: Final[frozenset[str]] = frozenset(
    {
        "t", "no", "tno", "t.no", "no.", "t.no.", "rank", "score", "socre",
        "scores", "point", "points", "set", "sets", "athlete", "name", "state",
        "unit", "ut", "u.t", "aai", "id", "s.no", "sno", "s", "medal", "sr",
        "position", "pos", "final", "of",
    }
)

_HEADING_SPLIT: Final[re.Pattern[str]] = re.compile(r"[\s/\\,]+")

#: The shortest a truncated heading may be, and the shortest word it may be
#: truncated from. A column too narrow for its own name wraps it, and the half
#: left behind is letters in a cell like any other: Indora heads its score
#: columns ``Scor`` with the ``e`` on the line below. Four characters of a word
#: of five or more is specific enough that no name in this corpus reaches it,
#: while still catching ``Scor``, ``Athl`` and ``Stat``.
_TRUNCATION_FLOOR: Final[int] = 4
_TRUNCATED_FROM: Final[int] = 5


def _is_heading_word(word: str) -> bool:
    """Whether one word of a cell belongs to a column heading."""
    cleaned = word.casefold().strip(".")
    if cleaned in _HEADING_VOCABULARY:
        return True
    if len(cleaned) < _TRUNCATION_FLOOR:
        return False
    return any(
        len(known) >= _TRUNCATED_FROM and known.startswith(cleaned)
        for known in _HEADING_VOCABULARY
    )


def is_heading_cell(text: str) -> bool:
    """Whether a cell is part of a column-heading row rather than data.

    >>> is_heading_cell("Rank Score T.No")
    True
    >>> is_heading_cell("Scor")
    True
    >>> is_heading_cell("Sahil Rajesh jadhav")
    False
    """
    words = [w for w in _HEADING_SPLIT.split(str(text or "").strip()) if w]
    if not words:
        return False
    return all(_is_heading_word(word) for word in words)


def is_integer(text: str) -> bool:
    """Whether *text* is a bare small integer, as seeds and targets are."""
    return bool(_INTEGER.match(text.strip()))


def as_integer(text: str) -> int | None:
    """*text* as an integer, or ``None`` when it is not one."""
    stripped = text.strip()
    return int(stripped) if _INTEGER.match(stripped) else None


def as_target_label(text: str) -> int | None:
    """The target number a label such as ``T-5`` names, or ``None``.

    >>> as_target_label("T-5")
    5
    >>> as_target_label("T20")
    20
    >>> as_target_label("Tejal")
    """
    match = _TARGET_LABEL.match(text.strip())
    return int(match.group(1)) if match else None


def is_bye_text(text: str) -> bool:
    """Whether *text* names a bye rather than an archer."""
    return bool(_BYE.match(text.strip()))


def parse_score(text: str) -> Score | None:
    """Read one score cell, or ``None`` when the cell is not a score.

    >>> parse_score("6").value
    6
    >>> parse_score("5,9*").shoot_off, parse_score("5,9*").starred
    ('9', True)
    >>> parse_score("147(10*)").starred
    True
    >>> parse_score("DNS").status
    'dns'
    >>> parse_score("Haryana") is None
    True
    """
    stripped = " ".join(str(text or "").split())
    if not stripped:
        return None

    if _BYE.match(stripped):
        return Score(raw=stripped, status=STATUS_BYE)
    if _DNS.match(stripped):
        return Score(raw=stripped, status=STATUS_DNS)
    if _BROKEN.match(stripped):
        return Score(raw=stripped, status=STATUS_BROKEN)

    match = _SCORE.match(stripped.replace(" ", ""))
    if not match:
        return None

    shoot_off = match.group("paren") or match.group("comma")
    starred = bool(match.group("star") or match.group("inner_star"))
    return Score(
        raw=stripped,
        value=int(match.group("value")),
        shoot_off=shoot_off.upper() if shoot_off else None,
        starred=starred,
    )


#: A score printed hard against the name that follows it - ``146(10)Purva``.
#: Only the shoot-off forms are recognised, never a bare number: a lone digit
#: in front of a name is the archer's seed, which belongs to the name's own
#: entry, and reading it as the previous column's score would lose it.
_LEADING_SCORE: Final[re.Pattern[str]] = re.compile(
    r"^(\d{1,3}(?:\(\s*(?:\d{1,2}|X)\s*\*?\s*\)|\s*,\s*(?:\d{1,2}|X))\*?)(?=[A-Za-z])",
    re.IGNORECASE,
)


def split_leading_score(text: str) -> tuple[str, str]:
    """Split a score run onto the front of a name, as ``("146(10)", "Purva")``.

    The column a bracket feeds reprints the archer's previous score beside
    their name, and where the two are set with no gap the text layer hands them
    over as one word. Left joined, the score becomes part of the name and the
    archer matches nothing - no AAI id, and their matches cannot be joined to
    their scores.

    >>> split_leading_score("146(10)Purva")
    ('146(10)', 'Purva')
    >>> split_leading_score("9Kumud")
    ('', '9Kumud')
    """
    raw = str(text or "")
    match = _LEADING_SCORE.match(raw.strip())
    if not match:
        return "", raw
    return match.group(1), raw.strip()[match.end() :]


#: A score printed hard against the *end* of a name - ``Dhamangaonkar149``.
#: A bare number is accepted here, unlike at the front: a name never ends in
#: digits, while the number in front of one is routinely the archer's seed.
_TRAILING_SCORE: Final[re.Pattern[str]] = re.compile(
    r"(?<=[A-Za-z])(\d{1,3}(?:\(\s*(?:\d{1,2}|X)\s*\*?\s*\))?\*?)$",
    re.IGNORECASE,
)

#: A lone ``1`` closing a name is the scanner's reading of the letter it looks
#: like, not a score. ``DRISHTI`` comes back as ``DRISHT1``, and splitting that
#: costs far more than the score it appears to find: the name loses its last
#: letter, and the unit that follows it - now preceded by a number - is read as
#: the *next* column's archer, lands a column to the right and joins the entry
#: drawn beside it. One page of this corpus loses three archers that way.
#:
#: Only a bare ``1`` is held back. A set score carries its shoot-off with it
#: (``Kirar5(9)``) and a cumulative total has three digits, so both still split.
_LETTER_ONE: Final[re.Pattern[str]] = re.compile(r"^1$")


def split_trailing_score(text: str) -> tuple[str, str]:
    """Split a score run off the end of a name, as ``("Dhamangaonkar", "149")``.

    The mirror of :func:`split_leading_score`, and the same defect seen from
    the other side: where a name and its score are set with no gap the text
    layer returns one word. Two things are lost at once - the archer's name
    matches nothing so they take no identifier, and their score goes missing
    from the score column, since it is sitting inside the name.

    >>> split_trailing_score("Dhamangaonkar149")
    ('Dhamangaonkar', '149')
    >>> split_trailing_score("DRISHT1")
    ('DRISHT1', '')
    >>> split_trailing_score("Kumud")
    ('Kumud', '')
    >>> split_trailing_score("149")
    ('149', '')
    """
    raw = str(text or "").strip()
    match = _TRAILING_SCORE.search(raw)
    if not match or _LETTER_ONE.match(match.group(1)):
        return raw, ""
    return raw[: match.start()], match.group(1)


#: A finishing position printed hard against the word before it - the ranking
#: column writes "Madhya Pradesh8th". Read as one word the ordinal disappears,
#: the row stops looking like a placing, and it is counted as an archer.
_TRAILING_PLACING: Final[re.Pattern[str]] = re.compile(
    r"(?<=[A-Za-z])(\d{1,2}(?:ST|ND|RD|TH))$", re.IGNORECASE
)


def split_trailing_placing(text: str) -> tuple[str, str]:
    """Split a finishing position off the end of a word.

    >>> split_trailing_placing("Pradesh8th")
    ('Pradesh', '8th')
    >>> split_trailing_placing("Haryana")
    ('Haryana', '')
    >>> split_trailing_placing("8th")
    ('8th', '')
    """
    raw = str(text or "").strip()
    match = _TRAILING_PLACING.search(raw)
    if not match:
        return raw, ""
    return raw[: match.start()], match.group(1)


#: A seeding number with the name printed straight after it, no space between
#: them. The ordinal suffixes are excluded so that "32ndNTPC" - a competition
#: name that has lost its spaces - is not read as seed 32. They have to be
#: lower case to be excluded, which leaves "19Stuti" splittable.
_LEADING_SEED: Final[re.Pattern[str]] = re.compile(r"^(\d{1,2})(?=[A-Za-z])")

#: What separates a finishing position from a seed with a name against it. An
#: ordinal ends at its suffix - "1ST", "10TH" - while a name carries on past
#: it, so the two are told apart by what follows rather than by the letters
#: themselves. Written in lower case and still followed by more, the suffix
#: belongs to a competition's name: the "32nd" of "32ndNTPC".
_ORDINAL_TAIL: Final[re.Pattern[str]] = re.compile(r"^(?:st|nd|rd|th)$", re.IGNORECASE)
_GLUED_ORDINAL: Final[re.Pattern[str]] = re.compile(r"^(?:st|nd|rd|th)(?![a-z])")


def split_leading_seed(text: str) -> tuple[str, str]:
    """Split a seeding number off the front of a name.

    >>> split_leading_seed("32PRANAV")
    ('32', 'PRANAV')
    >>> split_leading_seed("10DHANYASRI")
    ('10', 'DHANYASRI')
    >>> split_leading_seed("19Stuti")
    ('19', 'Stuti')
    >>> split_leading_seed("1ST")
    ('', '1ST')
    >>> split_leading_seed("10TH")
    ('', '10TH')
    >>> split_leading_seed("32ndNTPC")
    ('', '32ndNTPC')
    >>> split_leading_seed("1/16")
    ('', '1/16')
    >>> split_leading_seed("PARAS")
    ('', 'PARAS')
    """
    raw = str(text or "").strip()
    match = _LEADING_SEED.match(raw)
    if not match:
        return "", raw
    rest = raw[match.end() :]
    if _ORDINAL_TAIL.match(rest) or _GLUED_ORDINAL.match(rest):
        return "", raw
    return match.group(1), rest


def parse_placing(text: str) -> int | None:
    """The final position an ordinal names, or ``None``.

    >>> parse_placing("13TH")
    13
    >>> parse_placing("Sth")
    5
    >>> parse_placing("13")
    """
    stripped = text.strip()
    match = PLACING.match(stripped)
    if match:
        return int(match.group(1))

    scanned = _SCANNED_PLACING.match(stripped)
    if not scanned:
        return None
    digits = "".join(
        _SCANNED_DIGITS.get(character.upper(), character) for character in scanned.group(1)
    )
    if not digits.isdigit():
        return None
    # The suffix has to be the one that number takes. Without this the reading
    # is far too willing: "Ind" becomes 1, "List" becomes 11, and an ordinary
    # word in the middle of a bracket turns its entry into a final position and
    # deletes the archer. A number and a suffix that disagree are two letters
    # that happen to look like digits, not a placing.
    return int(digits) if _ordinal_suffix(int(digits)) == scanned.group(2).casefold() else None


def _ordinal_suffix(number: int) -> str:
    """The suffix *number* is written with: 1st, 2nd, 3rd, 4th, 11th, 21st."""
    if 11 <= number % 100 <= 13:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")


def parse_match_marker(text: str) -> int | None:
    """The match number a marker names, or ``None``.

    >>> parse_match_marker("M# 21")
    21
    """
    match = MATCH_MARKER.match(text.strip())
    return int(match.group(1)) if match else None


def looks_like_corrupted_marker(text: str) -> bool:
    """Whether *text* is a match label the source turned into a date.

    >>> looks_like_corrupted_marker("Jan-00")
    True
    >>> looks_like_corrupted_marker("M#10")
    False
    >>> looks_like_corrupted_marker("Jankiraman")
    False
    """
    return bool(_CORRUPTED_MARKER.match(str(text or "").strip()))


def strip_loser_prefix(text: str) -> tuple[str, int | None]:
    """Split a ``Loser of M#n`` prefix off a cell, returning the rest and *n*.

    The classification bracket - the matches that decide 5th to 8th place, and
    9th to 16th in a larger draw - labels each entrant by the match they lost
    rather than by a seed. The text layer runs the label straight into the name
    (``Loser of M#5Ujjwal Dhama``), so the two have to be separated before the
    name can be read.

    >>> strip_loser_prefix("Loser of M#5Ujjwal Dhama")
    ('Ujjwal Dhama', 5)
    >>> strip_loser_prefix("Ujjwal Dhama")
    ('Ujjwal Dhama', None)
    """
    raw = " ".join(str(text or "").split())
    match = _LOSER_OF.match(raw)
    if not match:
        return raw, None
    number = match.group(1)
    return raw[match.end() :].strip(), (int(number) if number else None)


#: A name needs letters. Two is enough - ``Vm`` is a real surname here - but a
#: single letter is an initial stranded by the text layer, not a name.
_MIN_NAME_LETTERS: Final[int] = 2

#: Words a bracket prints where an archer would otherwise stand. They label the
#: match rather than name an entrant, and read as archers they add a phantom
#: competitor to the column and stop it pairing.
_NOT_AN_ATHLETE: Final[frozenset[str]] = frozenset(
    {
        "gold", "silver", "bronze", "medal", "medals", "winner", "winners",
        "loser", "losers", "runner", "champion", "tbd", "tba", "vacant",
        "position", "place",
        # The parts a "Loser of M# 9" label is built from. The number is
        # normally taken off by strip_loser_prefix and the rest with it, but
        # where the number is drawn far enough away to be split into the next
        # column the words are left standing on their own - and "Loser of M#"
        # then reads as an archer, who goes on to be recorded as having played
        # themselves. Listing the parts costs nothing: a name is rejected only
        # when *every* word of it is in this set.
        "of", "m", "m#", "#",
    }
)
# Outcome words - DNS, DQF, WITHDRAWN - are deliberately *not* listed here.
# They are score cells, recognised by :data:`_DNS`, and ``parse_score`` already
# stops them being read as names further down this function.


#: Roles printed at the foot of a bracket sheet, where the officials sign it.
#: The line pairs a real person with their job - "RAVINDER SHARMA / COMPETATION
#: DIRECTOR" - so the name half reads as an archer and adds a seventeenth
#: entrant to a sixteen-archer column. The job half is what gives it away.
_OFFICIAL_ROLES: Final[frozenset[str]] = frozenset(
    {
        "director", "incharge", "in-charge", "secretary", "president",
        "chairman", "chairperson", "judge", "judges", "delegate", "referee",
        "convener", "convenor", "organising", "organizing", "signature",
        "coach", "official", "officials", "competation", "competition",
    }
)


def is_official_line(text: str) -> bool:
    """Whether *text* names somebody's role on the organising side.

    >>> is_official_line("COMPETATION DIRECTOR")
    True
    >>> is_official_line("Bommadevara Dhiraj")
    False
    """
    words = _HEADING_SPLIT.split(str(text or "").strip())
    return any(word.casefold().strip(".") in _OFFICIAL_ROLES for word in words if word)


def looks_like_name(text: str) -> bool:
    """Whether a cell reads as an athlete's name (or a bye standing in for one).

    >>> looks_like_name("Sukhchain Singh")
    True
    >>> looks_like_name("147(10*)")
    False
    >>> looks_like_name("T.No.")
    False
    >>> looks_like_name("GOLD")
    False
    """
    stripped = " ".join(str(text or "").split())
    if not stripped:
        return False
    if is_bye_text(stripped):
        return True
    if HEADER_WORDS.match(stripped):
        return False
    # A footnote, not an entrant: several documents explain their notation at
    # the foot of the bracket - "* CLOSE TO CENTRE" - inside the last column,
    # where it would otherwise stand as a ninth archer in an eight-archer round.
    if stripped.startswith("*"):
        return False
    if all(word.casefold().strip(".") in _NOT_AN_ATHLETE for word in stripped.split()):
        return False
    if PLACING.match(stripped) or MATCH_MARKER.match(stripped):
        return False
    if parse_score(stripped) is not None:
        return False
    letters = sum(1 for char in stripped if char.isalpha())
    return letters >= _MIN_NAME_LETTERS
