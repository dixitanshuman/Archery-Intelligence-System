"""Two things printed into a name that stop it identifying anybody.

Both were visible in one senior women's bracket: the gold medallist's record
read ``Ishita(cid:9)``, and two of the eight final places were filed under
``T-42 Ishita`` and ``T-46 Pallavi Chouhan`` with no AAI id at all. A name that
matches no roster entry takes no id, and an archer without an id is invisible
to every question the database is meant to answer.

``(cid:9)`` is what pdfminer writes for a glyph the PDF's font gives no Unicode
for - here a tab the source spreadsheet padded a cell with. ``T-42`` is the
target the archer shot on, printed in the same cell as their name by some
layouts.

Both are stripped, and both strips have to leave real names alone: ``T
Chikitha`` and ``Tania Rani`` begin with the same letter as a target label.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import _strip_target_label
from extractors.archery.elimination.tokens import looks_like_name, strip_loser_prefix
from extractors.loaders.pdf_loader import _drop_unmapped


class TestUnmappedGlyphs:
    def test_a_trailing_marker_goes(self) -> None:
        assert _drop_unmapped("Ishita(cid:9)") == "Ishita"

    def test_a_marker_anywhere_goes(self) -> None:
        assert _drop_unmapped("Dee(cid:12)pika") == "Deepika"

    @pytest.mark.parametrize("name", ["Deepika", "BHAGORA BHARGAVI", "kirti"])
    def test_an_ordinary_name_is_untouched(self, name: str) -> None:
        assert _drop_unmapped(name) == name


class TestTargetLabels:
    @pytest.mark.parametrize(
        "printed, archer",
        [
            ("T-42 Ishita", "Ishita"),
            ("T-46 Pallavi Chouhan", "Pallavi Chouhan"),
            ("T - 9 Amandeep Kaur", "Amandeep Kaur"),
            ("t-25 JIANA", "JIANA"),
        ],
    )
    def test_a_leading_target_goes(self, printed: str, archer: str) -> None:
        assert _strip_target_label(printed) == archer

    @pytest.mark.parametrize(
        "name",
        [
            "Tania Rani",          # begins with T and a name
            "T Chikitha",          # an initial, not a target
            "Tejal Rajendra Salve",
            "Tisha Punia",
        ],
    )
    def test_a_real_name_is_not_mistaken_for_one(self, name: str) -> None:
        assert _strip_target_label(name) == name

    def test_a_target_with_no_name_after_it_is_left_alone(self) -> None:
        """Nothing follows, so there is no archer to uncover."""
        assert _strip_target_label("T-42") == "T-42"


class TestLoserLabels:
    """``Loser of M#5`` names how an archer reached a placement match.

    The match number used to be required, and a scan does not always give it -
    page 31 of the February 2025 ranking tournament reads ``Loser of M#s`` and
    ``Loser of Mw``. The label then failed to match, was taken for the archer's
    name, and went into the data as a competitor identifying nobody.
    """

    def test_a_label_with_its_number_still_yields_the_archer(self) -> None:
        assert strip_loser_prefix("Loser of M#5Ujjwal Dhama") == ("Ujjwal Dhama", 5)

    def test_a_spaced_label_still_yields_the_archer(self) -> None:
        assert strip_loser_prefix("Loser of M# 12 Kirti") == ("Kirti", 12)

    @pytest.mark.parametrize("printed", ["Loser of M#s", "Loser of Mw"])
    def test_an_unreadable_number_leaves_nothing_that_reads_as_a_name(
        self, printed: str
    ) -> None:
        rest, number = strip_loser_prefix(printed)
        assert number is None
        assert not looks_like_name(rest)

    def test_a_plain_name_is_untouched(self) -> None:
        assert strip_loser_prefix("Ujjwal Dhama") == ("Ujjwal Dhama", None)
