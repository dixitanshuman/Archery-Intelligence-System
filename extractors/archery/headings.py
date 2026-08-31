"""Event heading interpretation.

An event heading such as ``SUB-JUNIOR RECURVE GIRLS`` determines four output
columns: Gender, Event Name, Event Level and Event Distance.

Matching is deliberately token-based rather than a simple substring search,
because the obvious approach is wrong in two ways that would corrupt every row:

* ``WOMEN`` contains ``MEN`` - a naive check reports every women's event as Male.
* ``SUB-JUNIOR`` contains ``JUNIOR`` - a naive check reports every sub-junior
  event as Junior, and so assigns 70m where 60m is correct.

Anything the rules do not cover - an Indian Round event, a para classification,
a Cadet category - returns a reason rather than a guess, which the extractor
turns into a question.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

__all__ = [
    "EventHeading",
    "HeadingIssue",
    "looks_like_heading",
    "parse_heading",
    "with_event",
    "with_gender",
    "with_level",
]

MALE, FEMALE = "Male", "Female"
RECURVE, COMPOUND = "Recurve", "Compound"
SENIOR, JUNIOR, SUB_JUNIOR = "Senior", "Junior", "Sub Junior"


@dataclass(frozen=True, slots=True)
class EventHeading:
    """A fully interpreted event heading."""

    raw: str
    gender: str
    event_name: str
    event_level: str
    event_distance: str


@dataclass(frozen=True, slots=True)
class HeadingIssue:
    """Why a heading could not be interpreted."""

    raw: str
    reason: str


@dataclass(frozen=True, slots=True)
class SkippedSection:
    """A section that is out of scope rather than unreadable.

    Team events are the case that matters here. Their tables list several
    archers against one team score, which does not fit an output row of one
    athlete with two individual distance scores. Extracting from them would
    invent per-athlete results, so the section is skipped - and, unlike a
    genuine ambiguity, it is not worth stopping the file to ask about.
    """

    raw: str
    reason: str


_TEAM = re.compile(r"\bTEAM\b|\bMIXED\b", re.IGNORECASE)


def is_out_of_scope(text: str) -> bool:
    """Whether a heading names a team or mixed-team event."""
    return bool(_TEAM.search(text))


#: Keywords that OCR may run into their neighbours.
_GLUED_KEYWORDS = (
    r"(SUB\s*JUNIOR|JUNIOR|SENIOR|CADET|RECURVE|COMPOUND|WOMEN|MEN|BOYS|GIRLS|MIXED|TEAM)"
)


def _undouble(text: str) -> str:
    """Collapse ``CCOOMMPPOOUUNNDD MMEENN`` back to ``COMPOUND MEN``.

    Some documents draw their headings twice, one copy offset a hair from the
    other to fake a bold weight. The page looks normal; the text layer holds
    every letter twice, and the heading then matches nothing. In the 38th
    National Games document this hid ``COMPOUND MEN`` on the page carrying 45
    men's results, so those rows were read under the neighbouring women's
    heading - 40 of them reached the master filed as Female.

    The test is deliberately strict. A token is collapsed only when *every*
    character is paired with an identical twin and it is at least six long, so
    ``COMPOUND``, ``WOMEN`` and the ``GG SS BB`` of a medal table are all left
    exactly as they are. A token that is merely long or merely has a double
    letter in it is not touched.
    """
    out: list[str] = []
    for token in text.split():
        doubled = (
            len(token) >= 6
            and len(token) % 2 == 0
            and all(token[i] == token[i + 1] for i in range(0, len(token), 2))
        )
        out.append(token[::2] if doubled else token)
    return " ".join(out)


def _normalise(text: str) -> str:
    """Upper-case and collapse punctuation so token tests are reliable.

    ``SUB-JUNIOR``, ``SUB JUNIOR`` and ``Sub_Junior`` all normalise alike, and
    ``U-18``/``U18``/``UNDER 18`` collapse to a common form.
    """
    upper = re.sub(r"[^A-Z0-9]+", " ", text.upper()).strip()
    # Applied before the token tests below, so a heading drawn twice is read
    # once. Harmless on ordinary text, which is never fully paired.
    upper = _undouble(upper)
    # OCR often runs adjacent words together ("SENIORRECURVEWOMEN"), which would
    # defeat every token test below. Re-separate the words that matter.
    # WOMEN precedes MEN in the alternation so the longer match wins.
    upper = re.sub(_GLUED_KEYWORDS, r" \1 ", upper)
    upper = re.sub(r"\bUNDER\s+(\d{2})\b", r"U\1", upper)
    upper = re.sub(r"\bU\s+(\d{2})\b", r"U\1", upper)
    return f" {upper} "


# Gender: WOMEN and GIRLS are tested first so the MEN inside WOMEN cannot win.
_FEMALE_TOKENS = (" WOMEN ", " GIRLS ", " WOMENS ", " GIRL ")
_MALE_TOKENS = (" MEN ", " BOYS ", " MENS ", " BOY ")

# Level: SUB JUNIOR is tested before JUNIOR for the same reason.
#: Cadet is World Archery's U18 category and maps to Sub Junior (confirmed).
#: The abbreviated forms are how elimination brackets label their categories -
#: "JR. RECURVE MEN", "SUB JR. COMPOUND WOMEN" - where the qualification tables
#: of the same document spell the word out. Without them a whole bracket falls
#: through to the "no age category means Senior" rule and is filed under the
#: wrong age, which would then be averaged against the wrong benchmark.
_SUB_JUNIOR_TOKENS = (
    " SUB JUNIOR ", " SUBJUNIOR ", " U18 ", " CADET ", " SUB JR ", " SUBJR ",
)
_JUNIOR_TOKENS = (" JUNIOR ", " U21 ", " JR ")
_SENIOR_TOKENS = (" SENIOR ", " SR ")

#: Bow styles outside the rules. Present in this corpus (Indian Round events,
#: para classifications) and deliberately not guessed at.
_UNSUPPORTED_BOW = (
    (" INDIAN ROUND ", "an Indian Round event"),
    (" INDIANROUND ", "an Indian Round event"),
    (" BAREBOW ", "a Barebow event"),
    (" W1 ", "a para W1 classification"),
)

#: Age categories outside the rules.
_UNSUPPORTED_LEVEL = (
    (" MASTER ", "a Master category"),
    (" VETERAN ", "a Veteran category"),
)

#: Age tokens that make a heading's category explicit. A heading carrying none
#: of these is "age-less", and its level is resolved by order of appearance.
_EXPLICIT_AGE_TOKENS = _SUB_JUNIOR_TOKENS + _JUNIOR_TOKENS + _SENIOR_TOKENS


def has_explicit_age(text: str) -> bool:
    """Whether a heading states its age category outright."""
    normalised = _normalise(text)
    return any(token in normalised for token in _EXPLICIT_AGE_TOKENS)


#: Words that carry no meaning of their own in a heading.
_FILLER = frozenset({"INDIVIDUAL", "EVENT", "CATEGORY", "OPEN"})

_BOW_WORDS = frozenset({"RECURVE", "COMPOUND"})
_GENDER_WORDS = frozenset({"MEN", "WOMEN", "MENS", "WOMENS", "BOYS", "GIRLS", "BOY", "GIRL"})


def is_bare_event(text: str) -> bool:
    """Whether a heading is nothing but a bow style and a gender.

    ``RECURVE MEN`` and ``COMPOUND (WOMEN)`` are bare; by the operator's rule
    those are Senior even when the document name settles nothing.

    ``RANKING - COMPOUND MEN`` is not bare. The extra word is what distinguishes
    one such table from another in documents that use the same heading for
    several age categories, so those are worth asking about rather than
    assuming.
    """
    words = _normalise(text).split()
    return all(
        word in _BOW_WORDS or word in _GENDER_WORDS or word in _FILLER for word in words
    )


#: Competitions whose age category is in the name of the series rather than in
#: a word this function would otherwise recognise. One entry per series, matched
#: on the full name: the Khelo India **Youth** Games are a Sub Junior
#: competition, but "youth" on its own must not carry that meaning - the
#: selection trial "for the Asia Cup WRT Stage 2 & World Archery Youth
#: Championship" is a Junior and Cadet event, and a bare word test would file
#: its whole draw under the wrong age.
_SERIES_AGE: Final[tuple[tuple[str, str], ...]] = (
    ("KHELO INDIA YOUTH GAMES", SUB_JUNIOR),
)


def age_from_text(text: str) -> str | None:
    """The single age category named in *text*, or ``None``.

    Used on the competition title, which often states the category the whole
    document belongs to: a "41st NTPC Sub-Junior ... Championship" heads its
    tables just "RECURVE GIRLS", and those are Sub Junior events, not the
    Senior/Junior the ordinal fallback would infer.

    Returns ``None`` when no category is named *or* when several are - titles
    such as "Junior & Sub-Junior Archers" cover both, so they say nothing about
    any individual table. A title that names no category at all leaves the
    ordinary rule standing, which is that a bare bow-and-gender heading is a
    Senior event.

    >>> age_from_text("KHELO INDIA YOUTH GAMES - 2025 held at Bhagalpur")
    'Sub Junior'
    >>> age_from_text("FINAL NTPC NATIONAL RANKING ARCHERY TOURNAMENT") is None
    True
    """
    normalised = _normalise(text)
    for series, level in _SERIES_AGE:
        if series in normalised:
            return level
    # Collapse "SUB JUNIOR" first, or the " JUNIOR " test would also match it.
    work = normalised.replace(" SUB JUNIOR ", " SUBJUNIOR ").replace(
        "SUB JUNIOR", "SUBJUNIOR"
    )

    levels: set[str] = set()
    if any(token in work for token in (" SUBJUNIOR ", " U18 ", " CADET ")):
        levels.add(SUB_JUNIOR)
    if any(token in work for token in (" JUNIOR ", " U21 ")):
        levels.add(JUNIOR)
    if " SENIOR " in work:
        levels.add(SENIOR)

    return levels.pop() if len(levels) == 1 else None


def level_by_ordinal(ordinal: int) -> str | None:
    """Age category implied by a heading's position among its repeats.

    Some documents reuse one age-less heading for several categories - the
    Jagatpura ranking tournament heads three different tables "RANKING -
    COMPOUND MEN". By the operator's rule the first such section is Senior, the
    second Junior and the third Sub Junior. A fourth has no defined meaning and
    returns ``None`` so the caller can ask rather than guess.
    """
    return {1: SENIOR, 2: JUNIOR, 3: SUB_JUNIOR}.get(ordinal)


def with_level(heading: EventHeading, event_level: str) -> EventHeading:
    """Return *heading* re-levelled, recomputing the implied distance."""
    return EventHeading(
        raw=heading.raw,
        gender=heading.gender,
        event_name=heading.event_name,
        event_level=event_level,
        event_distance=_distance(heading.event_name, event_level),
    )

def with_event(
    heading: EventHeading,
    *,
    event_name: str | None = None,
    gender: str | None = None,
    event_level: str | None = None,
) -> EventHeading:
    """Return *heading* with any of its fields replaced, distance recomputed.

    **The distance is derived, not carried.** It follows from the bow style and
    the age category - compound shoots 50m, recurve 60m as a sub junior and 70m
    otherwise - so a heading whose bow style or level is corrected has a
    distance that no longer belongs to it.

    Reaching for :func:`dataclasses.replace` instead is what put a compound sub
    junior bracket at 70m: the page inherited a recurve heading, its own scores
    corrected the bow style, and the 70m the recurve reading implied stayed
    behind. In the database that became a second event holding all the matches
    and none of the qualifiers, because an event is identified by its distance
    among other things.
    """
    name = event_name if event_name is not None else heading.event_name
    level = event_level if event_level is not None else heading.event_level
    return EventHeading(
        raw=heading.raw,
        gender=gender if gender is not None else heading.gender,
        event_name=name,
        event_level=level,
        event_distance=_distance(name, level),
    )


def with_gender(heading: EventHeading, gender: str) -> EventHeading:
    """Return *heading* re-gendered, keeping everything else.

    Only reached when a document's heading is demonstrably wrong about which
    event it heads - one competition heads its sub-junior girls' ranking page
    "Sub Junior Recurve Boys", and every archer under it is female. Gender does
    not affect the implied distance, so unlike :func:`with_level` there is
    nothing to recompute.
    """
    return EventHeading(
        raw=heading.raw,
        gender=gender,
        event_name=heading.event_name,
        event_level=heading.event_level,
        event_distance=heading.event_distance,
    )


#: Used to spot which lines on a page are event headings at all.
_HEADING_HINT = re.compile(
    r"\b(RECURVE|COMPOUND|INDIAN\s*ROUND|BAREBOW)\b", re.IGNORECASE
)
_GENDER_HINT = re.compile(r"\b(MEN|WOMEN|BOYS|GIRLS|MIXED)\b", re.IGNORECASE)


def looks_like_heading(text: str) -> bool:
    """Whether *text* is plausibly an event heading.

    Requires a bow style and a gender word, and rejects long lines: a data row
    can mention a bow style in a name or unit, but a heading is short.
    """
    stripped = text.strip()
    if not stripped or len(stripped) > 90:
        return False
    # Tested on the normalised form so an OCR heading whose words are run
    # together is still recognised.
    normalised = _normalise(stripped)
    if not _HEADING_HINT.search(normalised):
        return False
    if _GENDER_HINT.search(normalised):
        return True
    # A team heading names no gender - "RECURVE MIX TEAM" has neither MEN nor
    # WOMEN in it - so the gender test alone leaves it unrecognised. That is not
    # harmless: an unrecognised heading does not close the section above it, so
    # the team table's rows are read as a continuation of the previous
    # individual event. In the Khelo India Youth Games document that put 22 mixed
    # team rows, men and women together, into COMPOUND GIRLS.
    #
    # Recognising it here does not extract it. `parse_heading` returns a
    # SkippedSection for anything out of scope, which is what closes the section
    # and drops the rows - the outcome the heading always deserved.
    return is_out_of_scope(normalised)


def parse_heading(text: str) -> EventHeading | HeadingIssue | SkippedSection:
    """Interpret an event heading, or explain why it cannot be interpreted."""
    normalised = _normalise(text)
    raw = " ".join(text.split())

    if is_out_of_scope(raw):
        return SkippedSection(raw, "team and mixed-team events are not individual results")

    gender = _classify(normalised, _FEMALE_TOKENS, FEMALE) or _classify(
        normalised, _MALE_TOKENS, MALE
    )
    if gender is None:
        return HeadingIssue(raw, "no Men/Women/Boys/Girls token could be identified")

    # Bow styles outside the rules are skipped rather than queried. The rules
    # define Recurve and Compound; a championship that also runs Indian Round
    # events should still yield its Recurve and Compound results rather than
    # stopping the whole file. Skipped sections are reported as warnings so the
    # omission is visible rather than silent.
    for token, description in _UNSUPPORTED_BOW:
        if token in normalised:
            return SkippedSection(
                raw,
                f"it names {description}, which the extraction rules do not cover "
                "(they define Recurve and Compound only)",
            )

    if " RECURVE " in normalised:
        event_name = RECURVE
    elif " COMPOUND " in normalised:
        event_name = COMPOUND
    else:
        return HeadingIssue(raw, "neither Recurve nor Compound could be identified")

    for token, description in _UNSUPPORTED_LEVEL:
        if token in normalised:
            return HeadingIssue(
                raw,
                f"it names {description}, which the extraction rules do not cover",
            )

    # Order matters: sub-junior before junior.
    if any(token in normalised for token in _SUB_JUNIOR_TOKENS):
        event_level = SUB_JUNIOR
    elif any(token in normalised for token in _JUNIOR_TOKENS):
        event_level = JUNIOR
    elif any(token in normalised for token in _SENIOR_TOKENS):
        event_level = SENIOR
    else:
        event_level = SENIOR  # "no age category" -> Senior, per the rules.

    return EventHeading(
        raw=raw,
        gender=gender,
        event_name=event_name,
        event_level=event_level,
        event_distance=_distance(event_name, event_level),
    )


def _classify(normalised: str, tokens: tuple[str, ...], value: str) -> str | None:
    return value if any(token in normalised for token in tokens) else None


def _distance(event_name: str, event_level: str) -> str:
    """Shooting distance implied by bow style and age category."""
    if event_name == COMPOUND:
        return "50m"
    return "60m" if event_level == SUB_JUNIOR else "70m"

#: A category written as an age plus two letters, which one document prints
#: inside its brackets instead of heading the page: ``CADET CB`` is Cadet
#: Compound Boys, ``CADET RG`` Cadet Recurve Girls. It names the bracket, so
#: the reader takes the category from it - and the bracket reader has to know
#: it is a label rather than an archer, or the column it sits in gains an
#: entrant that never shot.
SHORTHAND_CATEGORY: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?P<age>CADET|SUB\s*JUNIOR|JUNIOR|SENIOR)\s+(?P<bow>[CR])(?P<gender>[BG])\s*$",
    re.IGNORECASE,
)


def is_shorthand_category(text: str) -> bool:
    """Whether *text* is a category written in the two-letter shorthand.

    >>> is_shorthand_category("CADET CB")
    True
    >>> is_shorthand_category("M# 1 CADET CB")
    False
    >>> is_shorthand_category("Bommadevara Dhiraj")
    False
    """
    return bool(SHORTHAND_CATEGORY.match(str(text or "")))
