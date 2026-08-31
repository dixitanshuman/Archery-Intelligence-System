"""Reading the archer beside a final position.

The ranking column is written two ways in this corpus, and both went wrong.

*``<name> <ordinal>``* - the distance allowed between the two was measured from
the name's **right** edge while the column's **left** edge is what is fixed, so
the gap grows as the name gets shorter. At the original 90pt that silently
dropped 22 real placings, every one a narrow name, leaving holes in rankings.

*``<id+name> <state> <ordinal>``* - here the state sits between the archer and
their ordinal, so the first thing that reads like a name is "Punjab".
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import _placings_on
from extractors.archery.layout import group_lines
from extractors.loaders.base import Word


def line(items: list[tuple[float, float, str]], top: float = 100.0):
    """Build one visual line from (x0, x1, text) cells."""
    words: list[Word] = []
    for x0, x1, text in items:
        parts = text.split(" ")
        step = (x1 - x0) / max(len(parts), 1)
        for n, part in enumerate(parts):
            words.append(
                Word(text=part, x0=x0 + n * step, x1=x0 + (n + 1) * step - 1.0,
                     top=top, bottom=top + 8, page=1)
            )
    return group_lines(words)


class TestNarrowNames:
    """A short name must not be dropped for being short."""

    def test_a_wide_name_is_read(self) -> None:
        found = _placings_on(line([(695, 770, "Aditya Shivprasad Patil"), (800, 811, "1st")]))
        assert [(p.position, p.name) for p in found] == [(1, "Aditya Shivprasad Patil")]

    def test_a_narrow_name_is_read_too(self) -> None:
        """94pt from its ordinal - beyond the 90pt the limit started at."""
        found = _placings_on(line([(695, 706, "Shani"), (800, 811, "5th")]))
        assert [(p.position, p.name) for p in found] == [(5, "Shani")]

    def test_the_narrowest_measured_name_is_read(self) -> None:
        """"Geet" is 9.5pt wide and sits 101.8pt from its ordinal."""
        found = _placings_on(line([(695, 704, "Geet"), (800, 813, "10th")]))
        assert [(p.position, p.name) for p in found] == [(10, "Geet")]


class TestTheGuardStillHolds:
    """The limit exists because an empty ranking cell borrows from far away."""

    def test_a_name_from_another_column_is_refused(self) -> None:
        """A state 250pt away is the case the limit was written for."""
        found = _placings_on(line([(400, 430, "Andhra Pradesh"), (800, 813, "13th")]))
        assert found == []

    def test_a_score_between_the_two_stops_the_walk(self) -> None:
        """How "Delhi" became a medallist: the walk stepped over a total of 148.

        The score is an integer, and integers used to be allowed through.
        """
        found = _placings_on(
            line([(650, 672, "Delhi"), (695, 706, "148"), (800, 811, "3rd")])
        )
        assert found == []


class TestStateBetweenNameAndOrdinal:
    """The second layout: id and name, then the state, then the ordinal."""

    def test_the_archer_wins_over_the_state(self) -> None:
        found = _placings_on(
            line([(593, 663, "AAI-6533 SIMRANJEET KAUR"),
                  (703, 717, "Punjab"), (743, 749, "1st")])
        )
        assert [(p.position, p.name) for p in found] == [(1, "SIMRANJEET KAUR")]
        assert found[0].aai_id == "AAI-6533"

    def test_a_bare_name_is_still_taken_when_no_id_is_near(self) -> None:
        """The first layout must keep working - there is no id to prefer there."""
        found = _placings_on(line([(695, 740, "Anuj Kumar"), (800, 813, "4th")]))
        assert [(p.position, p.name) for p in found] == [(4, "Anuj Kumar")]
