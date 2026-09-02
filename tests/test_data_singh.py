"""What Data Singh must refuse to do.

Nothing here connects to either database. The plan is built by hand, because
what is being pinned is the decision it leads to.
"""

from __future__ import annotations

from data_singh.runner import Plan, TableState


def table(name: str, local: int, cloud: int | None, **kw) -> TableState:
    return TableState(name=name, local_rows=local, cloud_rows=cloud, **kw)


class TestShrunkTables:
    def test_a_table_that_lost_rows_is_caught(self) -> None:
        """The sync adds and updates. It has no way to remove a row."""
        plan = Plan(tables=[table("athletes", 12_646, 12_664)])
        assert [t.name for t in plan.shrunk] == ["athletes"]

    def test_growing_and_equal_tables_are_not(self) -> None:
        plan = Plan(tables=[table("events", 300, 290),
                            table("competitions", 42, 42)])
        assert plan.shrunk == []

    def test_a_table_absent_from_the_cloud_has_not_shrunk(self) -> None:
        """It is missing, which the ordinary staleness check already reports."""
        plan = Plan(tables=[table("final_ranks", 3_386, None)])
        assert plan.shrunk == []
        assert plan.stale, "still needs sending"

    def test_a_table_nobody_mirrors_is_ignored(self) -> None:
        plan = Plan(tables=[table("wa_qualification_arrows", 0, 2_907_288,
                                  excluded=True)])
        assert plan.shrunk == []

    def test_shrinking_is_reported_even_when_the_checksum_matches(self) -> None:
        """Contrived, but the guard must not depend on the checksum path."""
        state = table("athletes", 10, 12, checksummed=True,
                      local_sum="x", cloud_sum="x")
        assert Plan(tables=[state]).shrunk == [state]


class TestOrdinaryStaleness:
    def test_a_differing_count_is_stale(self) -> None:
        assert table("events", 291, 290).differs

    def test_same_count_different_contents_is_stale(self) -> None:
        """A corrected id changes a row without changing the count."""
        state = table("athletes", 100, 100, checksummed=True,
                      local_sum="a", cloud_sum="b")
        assert state.differs
        assert state.reason == "same row count, different contents"

    def test_an_excluded_table_never_differs(self) -> None:
        assert not table("wa_qualification_arrows", 2_907_288, 0,
                         excluded=True).differs

    def test_in_step(self) -> None:
        state = table("competitions", 42, 42, checksummed=True,
                      local_sum="a", cloud_sum="a")
        assert not state.differs
        assert state.reason == "in step"
