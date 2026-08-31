"""Pairing an opening column by the seeding it prints.

Vertical order is the obvious way to pair a column and the fragile one: an
entry split in two, or lost, shifts every pair after it by one, and the column
then reads as a chain of matches nobody shot. Page 22 of the April 2025 Khelo
India tournament sets ``PADHIYAR MAITRIBEN ARVINDBHAI`` over three lines, which
is read as two archers - seventeen entries in a sixteen draw, and the whole
column is dropped as unpairable.

The seeding does not have that weakness. A first round draws seed 1 against the
bottom seed, 2 against the next up, and so on, so the two seeds of every match
sum to the draw plus one. That is a fact about how the bracket was built.

The guard matters as much as the rule. Seeds appear outside opening rounds -
a lower bracket numbered 17..24, a semi-final carrying ranks - so the column
must be leftmost on its page, be a round that can open a draw, and print a
complete seeding 1..draw for a draw of at least eight.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import Entry, _pair_by_seeding
from extractors.archery.elimination.columns import Band
from extractors.archery.elimination.rounds import parse_round_label

#: The order a sixteen draw is printed in, top to bottom.
PRINTED = [1, 16, 9, 8, 5, 12, 13, 4, 3, 14, 11, 6, 7, 10, 15, 2]


def entry(seed: int | None, top: float, name: str = "") -> Entry:
    return Entry(
        band=0, top=top, bottom=top + 8, page=22, name=name or f"seed {seed}",
        unit="", aai_id="", seed=seed, target=None, score=None, loser_of=None,
        name_x0=0.0, raw="",
    )


def band(label: str = "1/8 Elimination", index: int = 0) -> Band:
    return Band(index=index, round=parse_round_label(label), x0=0.0, x1=100.0)


def column(seeds: list[int | None]) -> list[Entry]:
    return [entry(seed, 100.0 + n * 10) for n, seed in enumerate(seeds)]


class TestTheRule:
    def test_a_complete_sixteen_draw_pairs_by_complement(self) -> None:
        pairs = _pair_by_seeding(band(), column(PRINTED))
        assert pairs is not None
        assert [{a.seed, b.seed} for a, b in pairs] == [
            {1, 16}, {9, 8}, {5, 12}, {13, 4}, {3, 14}, {11, 6}, {7, 10}, {15, 2}
        ]

    def test_it_agrees_with_vertical_order_when_nothing_is_wrong(self) -> None:
        entries = column(PRINTED)
        pairs = _pair_by_seeding(band(), entries)
        assert pairs is not None
        adjacent = [(entries[i], entries[i + 1]) for i in range(0, len(entries), 2)]
        assert [(a.seed, b.seed) for a, b in pairs] == [(a.seed, b.seed) for a, b in adjacent]

    def test_a_stray_entry_no_longer_breaks_the_column(self) -> None:
        """The page-22 case: a three-line name read as an extra, seedless archer."""
        entries = column(PRINTED)
        entries.insert(2, entry(None, 115.0, "PADHIYAR"))
        pairs = _pair_by_seeding(band(), entries)
        assert pairs is not None
        assert len(pairs) == 8
        assert all(a.seed + b.seed == 17 for a, b in pairs)


class TestTheGuard:
    def test_a_lower_bracket_seeded_from_seventeen_is_refused(self) -> None:
        seeds = [17, 16, 18, 8, 19, 12, 20, 4, 21, 14, 22, 6, 23, 10, 24, 2]
        assert _pair_by_seeding(band(), column(seeds)) is None

    def test_a_half_read_column_is_refused(self) -> None:
        assert _pair_by_seeding(band(), column([1, 9, 12, 13, 14, 6, 10, 15])) is None

    def test_a_later_round_is_refused(self) -> None:
        assert _pair_by_seeding(band("Semifinals"), column(PRINTED)) is None

    def test_a_column_that_is_not_leftmost_is_refused(self) -> None:
        assert _pair_by_seeding(band(index=1), column(PRINTED)) is None

    def test_a_draw_under_eight_is_refused(self) -> None:
        assert _pair_by_seeding(band("1/4 Elimination"), column([1, 4, 2, 3])) is None

    def test_a_repeated_seed_is_refused(self) -> None:
        seeds = list(PRINTED)
        seeds[3] = 1
        assert _pair_by_seeding(band(), column(seeds)) is None

    @pytest.mark.parametrize("missing", [16, 9, 2])
    def test_an_incomplete_seeding_is_refused(self, missing: int) -> None:
        """Without every seed the complement of a survivor cannot be trusted."""
        seeds = [s for s in PRINTED if s != missing]
        assert _pair_by_seeding(band(), column(seeds)) is None
