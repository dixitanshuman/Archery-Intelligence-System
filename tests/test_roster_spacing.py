"""Finding an archer whose name is spaced differently from the roster's.

Every tier of :func:`search_roster` compares *tokens*, so none of them can see
past a space in the wrong place: "tarun" is not a token of "tarundeep", and
``Tarun Deep Rai`` therefore matched nothing while ``Tarundeep Rai`` sat in the
roster. A scan breaks names this way constantly - ``Veerpa lk aur``, ``Di vyans
hCh au dh ary`` - and a document's own typing does too, in the other direction:
``PradhumanYadav``, ``PUJAKUMARI``.

The tier added for it is nearly as strict as an exact match. Every letter must
agree, in order; only the spaces may differ. That is what makes it safe to run
across twelve thousand roster names, where the looser tiers below it are
deliberately held back.
"""

from __future__ import annotations

import pytest

from utils.names import search_roster

ROSTER = {
    "AAI-1": "Tarundeep Rai",
    "AAI-2": "Veerpal Kaur",
    "AAI-3": "Pradhuman Yadav",
    "AAI-4": "Puja Kumari",
    "AAI-5": "Divyansh Chaudhary",
    "AAI-6": "Ramesh Kumar",
    "AAI-7": "Bommadevara Dhiraj",
}


class TestSpacingIsNotIdentity:
    @pytest.mark.parametrize(
        "printed, found",
        [
            ("Tarun Deep Rai", "AAI-1"),          # a space inserted
            ("Veerpa lk aur", "AAI-2"),           # spaces in the wrong places
            ("PradhumanYadav", "AAI-3"),          # a space missing
            ("PUJAKUMARI", "AAI-4"),              # no spaces at all
            ("Di vyans hCh au dh ary", "AAI-5"),  # a scan's worst
            ("Bomma d evara Dhi ra j", "AAI-7"),
        ],
    )
    def test_the_same_letters_find_the_archer(self, printed: str, found: str) -> None:
        tier, hits = search_roster(printed, ROSTER)
        assert hits == [found]
        assert tier == "exact-ignoring-spaces"

    def test_an_exact_name_still_matches_exactly(self) -> None:
        """The new tier must not shadow the one above it."""
        tier, hits = search_roster("Tarundeep Rai", ROSTER)
        assert tier == "exact"
        assert hits == ["AAI-1"]


class TestItStaysStrict:
    def test_a_different_name_is_still_refused(self) -> None:
        """The case this project learned the hard way: Rakesh is not Ramesh."""
        _, hits = search_roster("Rakesh Kumar", ROSTER)
        assert hits == []

    def test_a_transposition_is_not_a_spacing_difference(self) -> None:
        """It may still be found, but not by this tier.

        ``Tarudneep`` has two letters swapped, so its letters do not agree with
        ``Tarundeep`` and the spacing tier declines it. The fuzzy tier below
        accepts it on its own terms, which is pre-existing behaviour and not
        this tier's to make or unmake - what matters here is that the strict
        tier stayed strict.
        """
        tier, _ = search_roster("Tarudneep Rai", ROSTER)
        assert tier != "exact-ignoring-spaces"

    def test_two_roster_entries_on_the_same_letters_stay_ambiguous(self) -> None:
        """Ambiguity is reported, not resolved - the caller leaves the id blank."""
        roster = {"AAI-8": "Ram Esh", "AAI-9": "Ramesh"}
        _, hits = search_roster("R Amesh", roster)
        assert sorted(hits) == ["AAI-8", "AAI-9"]
