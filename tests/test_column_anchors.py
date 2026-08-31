"""Splitting a cell where the page starts a column.

A bracket is drawn on a fixed grid, but the only thing that used to separate
one column from the next was the white space between them. A long name eats
that space: ``ASHA RANI HORO`` ends 6.74pt before ``AIPSCB`` and ``KHUSHBOO
JAWA`` 6.80pt before ``Rajasthan``, both under the 8pt cell gap, so name and
unit arrived as one cell.

The distance cannot be made to decide it. Measured over the corpus, 3,103 of
4,699 name-to-unit gaps are already under 8pt while 2,278 gaps *inside* a name
are over 6pt - the two populations overlap, so no threshold separates them.

What does separate them is the grid itself. Sixteen archers put sixteen words
at the same x, and a position with that much agreement is a column boundary
whatever the gap before it happens to be.
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import _blocks, _tokenise
from extractors.archery.layout import Line, column_anchors, group_lines
from extractors.loaders.base import Word


def words(*items: tuple[str, float, float], top: float = 100.0) -> list[Word]:
    """Words from (text, x0, x1) triples, all on one line."""
    return [
        Word(text=text, x0=x0, x1=x1, top=top, bottom=top + 8, page=1)
        for text, x0, x1 in items
    ]


def one_line(*items: tuple[str, float, float], top: float = 100.0) -> Line:
    return group_lines(words(*items, top=top))[0]


#: The real geometry of the sub-junior recurve girls' chart: seeds at 99.4,
#: targets at 112.4, names at 127.7, units at 177.4, scores at 227.2.
NAME_X = 127.68
UNIT_X = 177.38


class TestFindingTheColumns:
    """Where a page starts its columns, read from the page."""

    def test_a_repeated_position_is_a_column(self) -> None:
        lines = [
            one_line(("Archer", NAME_X, 160.0), ("Haryana", UNIT_X, 197.0), top=100.0 + n * 10)
            for n in range(8)
        ]
        assert column_anchors(lines) == (NAME_X, UNIT_X)

    def test_a_position_two_words_share_is_not_a_column(self) -> None:
        """Two names happening to align is a coincidence, not a grid."""
        lines = [
            one_line(("Archer", NAME_X, 160.0), ("Haryana", UNIT_X, 197.0), top=100.0 + n * 10)
            for n in range(8)
        ]
        lines += [one_line(("Stray", 300.0, 320.0), top=300.0) for _ in range(2)]
        assert 300.0 not in column_anchors(lines)

    def test_a_scanned_page_agrees_nowhere_and_yields_nothing(self) -> None:
        """OCR jitter leaves no position with enough support, so nothing changes."""
        lines = [
            one_line(("Archer", NAME_X + n * 1.4, 160.0 + n * 1.4), top=100.0 + n * 10)
            for n in range(8)
        ]
        assert column_anchors(lines) == ()


class TestSplittingOnAnchors:
    """A cell is cut at a column even when the gap is under the cell gap."""

    def test_a_name_is_cut_from_the_unit_it_nearly_touches(self) -> None:
        line = one_line(
            ("KHUSHBOO", NAME_X, 155.74),
            ("JAWA", 156.94, 170.58),
            ("Rajasthan", UNIT_X, 200.60),
        )
        assert [c.text for c in line.cells()] == ["KHUSHBOO JAWA Rajasthan"]
        assert [c.text for c in line.cells(anchors=(NAME_X, UNIT_X))] == [
            "KHUSHBOO JAWA",
            "Rajasthan",
        ]

    def test_a_name_is_not_cut_at_its_own_spaces(self) -> None:
        """Words inside a name sit ~1.2pt apart, far under the anchor gap."""
        line = one_line(
            ("Anuranjini", NAME_X, 152.94),
            ("Ahlawat", 154.18, 173.53),
            ("Haryana", UNIT_X, 197.34),
        )
        cells = [c.text for c in line.cells(anchors=(NAME_X, UNIT_X))]
        assert "Anuranjini Ahlawat" in " ".join(cells)
        assert cells[0].startswith("Anuranjini Ahlawat")

    def test_a_wide_gap_still_splits_without_any_anchor(self) -> None:
        line = one_line(("Archer", NAME_X, 160.0), ("Haryana", UNIT_X, 197.0))
        assert [c.text for c in line.cells()] == ["Archer", "Haryana"]


class TestBlocksHonourAnchors:
    """The same boundary has to hold when tokens are regrouped into blocks.

    ``_blocks`` merges neighbouring runs of letters so a name wrapped over two
    lines reads as one name. On the 8pt rule alone it merged the name and unit
    straight back together after the anchor had just separated them, leaving
    the entry with its unit inside its name and no unit of its own.
    """

    def test_the_unit_stays_out_of_the_name(self) -> None:
        line = one_line(
            ("KHUSHBOO", NAME_X, 155.74),
            ("JAWA", 156.94, 170.58),
            ("Rajasthan", UNIT_X, 200.60),
        )
        cells = line.cells(anchors=(NAME_X, UNIT_X))
        tokens = [token for cell in cells for token in _tokenise(cell)[0]]

        assert [t.text for t in _blocks(tokens)] == ["KHUSHBOO JAWA Rajasthan"]
        assert [t.text for t in _blocks(tokens, (NAME_X, UNIT_X))] == [
            "KHUSHBOO JAWA",
            "Rajasthan",
        ]
