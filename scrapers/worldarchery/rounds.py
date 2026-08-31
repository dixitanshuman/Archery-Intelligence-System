"""Name the elimination round a World Archery match belongs to.

The feed gives each match a ``Phase`` number, and **that number does not mean
the same thing in every year**. Rio 2016 labels its round of 64 ``Phase 32``;
every competition from about 2018 labels the same round ``Phase 24``. A reader
that takes the phase at face value mislabels the older half of the archive - and
mislabelled rounds survive every downstream check, because R32 and R64 are both
perfectly plausible values.

That is a numbering difference, though, not an unknowable one: both spellings
appear in :data:`PHASE_HINT`, and once they are both mapped the phase is the
most reliable thing on the match. So the phase decides.

**Counting the matches in a round does not work**, which is worth recording
because it is the obvious approach and it fails quietly. A round of 64 is 32
matches and a semi-final round is 2, so counting looks sound until a small-field
competition arrives: the World Games run **two matches in every phase**, from
the round of 128 down to the semi-finals. Counting labels all five of those
rounds "Semi", and the resulting bracket says an archer played five semi-finals
and no quarter-final.

The count is still used for two things it is good at:

* naming a round whose phase is one this table has never seen, and
* catching a round that holds *more* matches than its name can allow - ten
  matches under phase 2 is not a semi-final round, whatever the phase says.

A round may come in *under* its nominal size, and that is left alone: byes and
withdrawals genuinely shrink a round, and seven matches in the round of 16 is
ordinary.

Round names are the domestic vocabulary from ``elimination_rounds``, so the two
datasets stack without translation. ``R128`` is the one value international
needs that the domestic corpus never produced - no national bracket runs that
deep.
"""

from __future__ import annotations

__all__ = ["FINAL_PHASE", "BRONZE_PHASE", "round_for", "PHASE_HINT"]

#: The two phases holding a single match each.
FINAL_PHASE = 0
BRONZE_PHASE = 1

FINAL = "Final"
BRONZE = "3rd-4th"
UNPLACED = "Lower bracket"

#: What each phase means. Two phases map to R64, and two to R128, because the
#: feed changed its numbering partway through the archive and still serves both
#: spellings for their own years. Normalising them here is what makes the phase
#: trustworthy enough to decide.
PHASE_HINT: dict[int, str] = {
    FINAL_PHASE: FINAL,
    BRONZE_PHASE: BRONZE,
    2: "Semi",
    4: "Quarter",
    8: "R16",
    16: "R32",
    24: "R64",
    32: "R64",
    48: "R128",
    64: "R128",
}

#: The most matches a round of each name can hold.
_NOMINAL: dict[str, int] = {
    FINAL: 1, BRONZE: 1, "Semi": 2, "Quarter": 4,
    "R16": 8, "R32": 16, "R64": 32, "R128": 64,
}

#: Matches in the round -> what that round is called. Used only where the phase
#: is unrecognised.
_BY_COUNT: dict[int, str] = {
    64: "R128", 32: "R64", 16: "R32", 8: "R16", 4: "Quarter", 2: "Semi",
}


def round_for(phase: int | None, matches_in_phase: int) -> str:
    """Name the round holding *matches_in_phase* matches at *phase*.

    >>> round_for(0, 1)
    'Final'
    >>> round_for(1, 1)
    '3rd-4th'
    >>> round_for(2, 2)
    'Semi'

    The round of 64 is spelled two ways by the feed and both arrive at the same
    answer:

    >>> round_for(32, 32)   # Rio 2016
    'R64'
    >>> round_for(24, 32)   # every competition since
    'R64'

    A small-field competition runs the same number of matches in every phase,
    and the phase is what tells those rounds apart:

    >>> round_for(4, 2), round_for(8, 2), round_for(16, 2)
    ('Quarter', 'R16', 'R32')

    Byes leave a round short of its nominal size, which changes nothing:

    >>> round_for(8, 7)
    'R16'

    A round too large for its name is recorded rather than misnamed:

    >>> round_for(2, 10)
    'Lower bracket'

    As is one whose phase means nothing here and whose size says nothing either:

    >>> round_for(None, 5)
    'Lower bracket'
    """
    hint = PHASE_HINT.get(phase if phase is not None else -1)
    if hint is not None:
        nominal = _NOMINAL.get(hint)
        if nominal is not None and matches_in_phase > nominal:
            # Ten matches cannot be a semi-final round however it is numbered.
            return UNPLACED
        return hint

    # An unrecognised phase. The count is the only evidence left, and where it
    # is not a bracket size either the match is recorded rather than placed -
    # the same answer the domestic extractor gives a classification round it
    # cannot name.
    return _BY_COUNT.get(matches_in_phase, UNPLACED)
