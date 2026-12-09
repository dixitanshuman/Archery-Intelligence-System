"""A table's totals line is not an archer.

The senior nationals compilation opens with an ianseo entry-count page, and its
last line reads ``Total: 43 443 348 791 176 967`` - 43 states and units, 443
men, 348 women, 791 athletes, 176 officials, 967 people.

Every guard in :func:`parse_row` let it through. ``Total`` is one of the heading
words, but a line needs two of them to be dismissed as a heading and this line
has one. Six integers is plenty for a score row. And ``443 + 348 = 791`` is a
genuine score pair with its own total sitting right beside it, so the score
grouper accepted it.

The row therefore arrived as an athlete named ``Total:`` on a page with no event
heading above it, which stopped the whole document: the extractor asked what the
event name should be, and that question is the one kind it cannot take an answer
to. 791 archers' results waited behind a line of column sums.

The geometry below is the real page's, measured off it.
"""

from __future__ import annotations

from extractors.archery.layout import Line, group_lines
from extractors.archery.rows import AthleteRow, parse_row
from extractors.loaders.base import Word

COLUMN_GAP = 8.0


def one_line(*items: tuple[str, float, float], top: float = 589.67) -> Line:
    return group_lines([
        Word(text=text, x0=x0, x1=x1, top=top, bottom=top + 8, page=1)
        for text, x0, x1 in items
    ])[0]


#: The totals line of the entry-count page, word for word and point for point.
TOTALS_ROW: tuple[tuple[str, float, float], ...] = (
    ("Total:", 59.53, 79.54),
    ("43", 81.76, 90.66),
    ("443", 196.42, 209.76),
    ("348", 238.94, 252.28),
    ("791", 309.81, 323.15),
    ("176", 380.67, 394.02),
    ("967", 423.19, 436.54),
)


class TestASummaryLineIsNotAnAthlete:
    def test_the_entry_count_totals_line_is_refused(self) -> None:
        assert parse_row(one_line(*TOTALS_ROW), column_gap=COLUMN_GAP) is None

    def test_a_bare_total_is_refused(self) -> None:
        """Without the colon, as other sheets print it."""
        row = (("Total", 59.53, 79.54),) + TOTALS_ROW[1:]
        assert parse_row(one_line(*row), column_gap=COLUMN_GAP) is None

    def test_a_grand_total_is_refused(self) -> None:
        row = (("Grand", 40.0, 58.0), ("Total", 59.53, 79.54)) + TOTALS_ROW[1:]
        assert parse_row(one_line(*row), column_gap=COLUMN_GAP) is None


class TestRealRowsStillParse:
    """The guard must not cost a single archer."""

    def test_an_archer_with_an_id_still_parses(self) -> None:
        row = parse_row(
            one_line(
                ("AAI-1234", 50.0, 90.0),
                ("Test Archer", 100.0, 160.0),
                ("Haryana", 180.0, 210.0),
                ("337", 230.0, 245.0),
                ("343", 260.0, 275.0),
                ("680", 290.0, 305.0),
            ),
            column_gap=COLUMN_GAP,
        )
        assert isinstance(row, AthleteRow)
        assert row.aai_id == "AAI-1234"

    def test_an_archer_whose_name_merely_contains_total_still_parses(self) -> None:
        """"Total" inside a name is not a summary label; only a lone one is."""
        row = parse_row(
            one_line(
                ("AAI-5678", 50.0, 90.0),
                ("Totaram Meena", 100.0, 170.0),
                ("Rajasthan", 190.0, 220.0),
                ("337", 230.0, 245.0),
                ("343", 260.0, 275.0),
                ("680", 290.0, 305.0),
            ),
            column_gap=COLUMN_GAP,
        )
        assert isinstance(row, AthleteRow)
        assert row.name.startswith("Totaram")
