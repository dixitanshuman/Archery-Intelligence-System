"""Deciding whether two spellings name the same athlete.

This lives in ``utils`` rather than in a phase package because three layers now
need it and none of them may import another: ``analysis`` groups scores by
athlete, ``reporting`` finds squad members in a competition, and
``extractors.archery.elimination`` has to put an AAI id on a bracket name, since
brackets print names and units but no identifiers. A second copy of these rules
would drift, and two athletes would then be the same person in one phase and
different people in another. :mod:`analysis.identity` re-exports this module
unchanged, so existing imports keep working.

An AAI id should identify one archer. In the national data 250 of 2,426 ids
carry more than one spelling of a name, and almost all of them are the same
person written differently::

    mayank kumar / mayankkumar                    spacing
    mahendar mawar / mahendra mawar               transposed letters
    smaran sarvesh / l.r. smaran sarvesh          dropped prefix
    padhiyar maitriben arvindbhai
        / maitriben arvindbhai padhiyar           reordered name parts
    chinmayi tirunagari / t. chinmayi             surname reduced to an initial

A handful are not::

    prabal pratap / harsh kumar                   two different archers

The distinction matters because scores are grouped by id: mixing two archers
produces an average belonging to neither. Treating every variant as a different
person is just as wrong - it would discard several hundred legitimate results.

So names are compared structurally rather than by string distance alone. Two
spellings are the same athlete when their name parts correspond, allowing for
reordering, missing parts and initials, and only otherwise are they treated as
different people. Every split this module decides on is reported by the caller,
never applied silently.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

__all__ = ["name_tokens", "same_person", "search_roster", "MatchTier"]

_NON_WORD = re.compile(r"[^a-z0-9]+")

#: Honorifics and noise that carry no identity.
_NOISE = {"mr", "ms", "mrs", "km", "kum", "shri", "smt", "dr"}

#: Similarity at or above this counts as the same token, absorbing the
#: single-letter slips that dominate this data ("mahendar" / "mahendra").
_TOKEN_SIMILARITY = 0.85

#: Whole-string similarity that overrides token analysis, for spellings that
#: differ only in where the spaces fall.
_WHOLE_SIMILARITY = 0.92


def name_tokens(name: str) -> list[str]:
    """Lowercase word parts of *name*, with punctuation and honorifics removed."""
    parts = _NON_WORD.sub(" ", str(name or "").casefold()).split()
    return [p for p in parts if p not in _NOISE]


def _squash(name: str) -> str:
    return _NON_WORD.sub("", str(name or "").casefold())


def _tokens_agree(left: str, right: str) -> bool:
    """Whether two name parts can be the same part.

    An initial matches any part starting with that letter, which is what makes
    ``t. chinmayi`` and ``chinmayi tirunagari`` compare equal.
    """
    if left == right:
        return True
    if len(left) == 1 or len(right) == 1:
        return left[0] == right[0]
    if left.startswith(right) or right.startswith(left):
        return True
    return SequenceMatcher(None, left, right).ratio() >= _TOKEN_SIMILARITY


def same_person(left: str, right: str) -> bool:
    """Whether two spellings plausibly name the same athlete.

    Errs towards *same*: a wrongly split athlete loses real results, while a
    wrongly merged one is caught by the conflict report the caller writes.
    """
    left_squashed, right_squashed = _squash(left), _squash(right)
    if not left_squashed or not right_squashed:
        return True  # nothing to disagree with
    if left_squashed == right_squashed:
        return True
    if left_squashed in right_squashed or right_squashed in left_squashed:
        return True
    if SequenceMatcher(None, left_squashed, right_squashed).ratio() >= _WHOLE_SIMILARITY:
        return True

    left_tokens, right_tokens = name_tokens(left), name_tokens(right)
    if not left_tokens or not right_tokens:
        return True

    # Every part of the shorter name must find a distinct partner in the longer
    # one. Order is ignored, so a reordered name still matches; a name with an
    # extra middle name still matches; two unrelated names do not.
    shorter, longer = sorted((left_tokens, right_tokens), key=len)
    remaining = list(longer)
    for token in shorter:
        for index, candidate in enumerate(remaining):
            if _tokens_agree(token, candidate):
                del remaining[index]
                break
        else:
            return False
    return True


# ---------------------------------------------------------------------------
# Searching a roster
# ---------------------------------------------------------------------------

#: How a candidate was matched, tightest first. The search stops at the first
#: tier that yields anything, so a loose rule can never dilute a tight one.
MatchTier = ("exact", "contains-all-parts", "contains-all-parts-fuzzy")

#: Per-token similarity accepted by the fuzzy tier. Tight enough to separate
#: real names: "ishan" and "vihaan" score about 0.73 and stay apart.
_SEARCH_TOKEN_SIMILARITY = 0.85


def _unique_tokens(name: str) -> list[str]:
    """Name parts with repeats collapsed, preserving order.

    Squad lists often repeat a single-word name to fill a surname column -
    "Akshita Akshita", "Mannat Mannat" - which must compare equal to the plain
    "Akshita" on the roster.
    """
    seen: list[str] = []
    for token in name_tokens(name):
        if token not in seen:
            seen.append(token)
    return seen


def _contains_all(wanted: list[str], candidate: list[str], threshold: float | None) -> bool:
    """Whether every wanted part has a distinct partner in *candidate*."""
    remaining = list(candidate)
    for token in wanted:
        for index, other in enumerate(remaining):
            same = other == token or (
                threshold is not None and SequenceMatcher(None, token, other).ratio() >= threshold
            )
            if same:
                del remaining[index]
                break
        else:
            return False
    return True


def search_roster(query: str, roster: dict[str, str]) -> tuple[str, list[str]]:
    """Find the roster entries that could be *query*.

    *roster* maps an identifier to a name. Returns the tier that produced the
    result and the identifiers it matched - none, one, or several.

    Unlike :func:`same_person`, this searches thousands of names, so it is
    deliberately stricter. Two rules from that function are dropped here because
    they are safe when comparing one pair and dangerous when scanning a roster:

    *Initials are not expanded.* Matching a bare "A." to any name starting with
    A makes "Mihir Apar" collide with "A.M. Anand".

    *Whole-string similarity is not used.* At any threshold loose enough to be
    useful it also pairs "Ishan Khatri" with "Vihaan Khatri", who is a different,
    ten-years-younger archer.

    What remains is exact match, then "every part of the requested name appears
    in the candidate" - which still handles reordering ("Mahek Pathan" finding
    "PATHAN MAHEK JAKIRKHAN"), dropped middle names ("Mihir Apar" finding
    "Mihir Nitin Apar") and, on the last tier, small misspellings.

    The fuzzy tier catches inserted and dropped letters ("Tamanna" for "Tamnna")
    but not transposed ones: difflib scores "cherela" against "cherale" at 0.71,
    no better than it scores two genuinely different names, so no threshold can
    accept one without accepting the other. A transposition therefore returns no
    match, and the caller asks - which is the right outcome, since the
    alternative is a silent wrong answer.
    """
    wanted = _unique_tokens(query)
    if not wanted:
        return "empty-query", []

    prepared = {key: _unique_tokens(name) for key, name in roster.items()}
    target = " ".join(wanted)

    # The same letters, differently spaced. A scan breaks a name where the
    # printing does not - "Tarun Deep Rai" for "Tarundeep Rai", "Veerpa lk aur"
    # for "Veerpal Kaur", "PradhumanYadav" for "Pradhuman Yadav" - and every
    # tier below is token-based, so none of them can see past it: "tarun" is
    # not a token of "tarundeep".
    #
    # It is placed second because it is nearly as strict as an exact match:
    # every letter must agree, in order, and only the spaces may differ. Where
    # two roster entries collapse to the same letters it returns both, and the
    # caller leaves the id blank exactly as it would for any other ambiguity.
    letters = target.replace(" ", "")

    tiers = (
        ("exact", lambda parts: " ".join(parts) == target),
        ("exact-ignoring-spaces", lambda parts: "".join(parts) == letters),
        ("contains-all-parts", lambda parts: _contains_all(wanted, parts, None)),
        (
            "contains-all-parts-fuzzy",
            lambda parts: _contains_all(wanted, parts, _SEARCH_TOKEN_SIMILARITY),
        ),
    )

    for tier, matches in tiers:
        hits = [key for key, parts in prepared.items() if parts and matches(parts)]
        if hits:
            return tier, hits
    return "no-match", []
