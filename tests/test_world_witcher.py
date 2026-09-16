"""One World Witcher run, with World Archery, the database and the mirror faked."""

from __future__ import annotations

from datetime import date

from database.world_rankings import CORRECTED, NEW, UNCHANGED
from scrapers.worldarchery.world_rankings import CATEGORIES, parse_list
from world_witcher.runner import FAILED, REFUSED, WorldWitcher

ISSUE = "2026-09-14"
EARLIER = "2026-09-07"


def feed(category: str, count: int = 3, issue: str = ISSUE, top: int = 100) -> list[dict]:
    """A list shaped exactly like the live feed."""
    return [
        {"Rnk": n, "RnkOld": n, "Cat": category, "Points": top - n,
         "RnkDtIssued": issue, "RnkDtSince": issue,
         "Athlete": {"Id": f"{category}{n}", "FName": "Archer", "GName": f"No{n}",
                     "WNameOrd": False, "NOC": "IND"}}
        for n in range(1, count + 1)
    ]


class FakeApi:
    def __init__(self, lists: dict) -> None:
        self.lists = lists  # category -> items, or an exception to raise
        self.calls: list[tuple[str, object]] = []

    def world_rankings(self, category, *, limit="ALL"):
        self.calls.append((category, limit))
        found = self.lists[category]
        if isinstance(found, Exception):
            raise found
        return found if limit == "ALL" else found[: int(limit)]


class FakeStore:
    def __init__(self, rows: int = 0) -> None:
        self.slices: dict = {}
        self.replaced: list[str] = []
        self.rows = rows
        self.fail_on: set[str] = set()

    def seed(self, category: str, items: list[dict]) -> None:
        entries = parse_list(category, items)
        self.slices[(category, entries[0].issued_on)] = entries

    def stored(self, category, issued_on):
        return list(self.slices.get((category, issued_on), []))

    def newest(self, category):
        dates = sorted(d for c, d in self.slices if c == category)
        if not dates:
            return None
        return dates[-1], len(self.slices[(category, dates[-1])])

    def replace(self, entries):
        category = entries[0].category
        if category in self.fail_on:
            raise RuntimeError("disk full")
        self.slices[(category, entries[0].issued_on)] = list(entries)
        self.replaced.append(category)

    def total_rows(self):
        return self.rows


class FakeMirror:
    def __init__(self, result=(True, "")) -> None:
        self.calls = 0
        self.result = result

    def __call__(self):
        self.calls += 1
        return self.result


def all_lists(**overrides) -> dict:
    lists = {c: feed(c) for c in CATEGORIES}
    lists.update(overrides)
    return lists


def outcomes(report) -> dict[str, str]:
    return {item.category: item.outcome for item in report.lists}


class TestARun:
    def test_the_first_run_stores_all_four_and_mirrors_once(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run()
        assert outcomes(report) == {c: NEW for c in CATEGORIES}
        assert store.replaced == list(CATEGORIES)
        assert (mirror.calls, report.mirrored, report.ok) == (1, True, True)

    def test_only_the_four_senior_lists_are_requested(self) -> None:
        api = FakeApi(all_lists())
        WorldWitcher(api, FakeStore(), mirror=FakeMirror()).run()
        assert [c for c, _limit in api.calls] == list(CATEGORIES)

    def test_a_repeat_run_writes_nothing_and_mirrors_nothing(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        for category in CATEGORIES:
            store.seed(category, feed(category))
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run()
        assert outcomes(report) == {c: UNCHANGED for c in CATEGORIES}
        assert (store.replaced, mirror.calls, report.changed) == ([], 0, False)

    def test_a_changed_issue_is_a_correction(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM"))
        report = WorldWitcher(FakeApi(all_lists(RM=feed("RM", top=90))), store,
                              mirror=FakeMirror()).run()
        assert outcomes(report)["RM"] == CORRECTED
        assert "RM" in store.replaced

    def test_a_new_issue_is_kept_beside_the_old(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM", issue=EARLIER))
        WorldWitcher(FakeApi(all_lists()), store, mirror=FakeMirror()).run()
        assert {d for c, d in store.slices if c == "RM"} == {
            date(2026, 9, 7), date(2026, 9, 14)}


class TestEachListStandsAlone:
    def test_a_list_that_cannot_be_fetched_fails_alone(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        api = FakeApi(all_lists(RW=ConnectionError("timed out")))
        report = WorldWitcher(api, store, mirror=mirror).run()
        assert outcomes(report)["RW"] == FAILED
        assert store.replaced == ["RM", "CM", "CW"]
        assert mirror.calls == 1, "the lists that changed are still mirrored"
        assert report.ok is False

    def test_a_list_from_another_category_is_refused(self) -> None:
        store = FakeStore()
        report = WorldWitcher(FakeApi(all_lists(CM=feed("CW"))), store,
                              mirror=FakeMirror()).run()
        assert outcomes(report)["CM"] == REFUSED
        assert "CM" not in store.replaced
        assert report.ok is False

    def test_a_list_under_half_the_stored_one_is_refused(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM", count=10, issue=EARLIER))
        report = WorldWitcher(FakeApi(all_lists(RM=feed("RM", count=4))), store,
                              mirror=FakeMirror()).run()
        item = next(i for i in report.lists if i.category == "RM")
        assert (item.outcome, item.count) == (REFUSED, 4)
        assert "truncated" in item.reason

    def test_a_list_that_cannot_be_stored_fails_alone(self) -> None:
        store = FakeStore()
        store.fail_on = {"CW"}
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=FakeMirror()).run()
        assert outcomes(report)["CW"] == FAILED
        assert store.replaced == ["RM", "RW", "CM"]


class TestModes:
    def test_a_dry_run_writes_nothing_and_mirrors_nothing(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run(dry_run=True)
        assert outcomes(report) == {c: NEW for c in CATEGORIES}
        assert (store.replaced, mirror.calls, report.dry_run) == ([], 0, True)

    def test_local_only_stores_without_mirroring(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run(local_only=True)
        assert store.replaced == list(CATEGORIES)
        assert (mirror.calls, report.mirrored) == (0, False)

    def test_a_failed_mirror_is_reported(self) -> None:
        mirror = FakeMirror(result=(False, "data_singh exited with 1"))
        report = WorldWitcher(FakeApi(all_lists()), FakeStore(), mirror=mirror).run()
        assert report.mirror_error == "data_singh exited with 1"
        assert report.ok is False


class TestCorrectionWarning:
    def _corrected(self, rows: int):
        store = FakeStore(rows=rows)
        store.seed("RM", feed("RM"))
        return WorldWitcher(FakeApi(all_lists(RM=feed("RM", top=90))), store,
                            mirror=FakeMirror()).run()

    def test_past_the_checksum_limit_a_correction_warns(self) -> None:
        report = self._corrected(rows=100_001)
        assert any("data_singh --all" in w for w in report.warnings)

    def test_under_the_limit_it_does_not(self) -> None:
        assert self._corrected(rows=100_000).warnings == []


class TestStatus:
    def test_status_compares_stored_and_published_issues(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM", issue=EARLIER))
        api = FakeApi(all_lists())
        lines = {line.category: line for line in WorldWitcher(api, store).status()}
        assert (lines["RM"].stored_issue, lines["RM"].stored_count) == (date(2026, 9, 7), 3)
        assert lines["RM"].published_issue == date(2026, 9, 14)
        assert (lines["RW"].stored_issue, lines["RW"].stored_count) == (None, 0)
        assert all(limit == 1 for _c, limit in api.calls), "one entry per list"
        assert store.replaced == []

    def test_a_probe_that_fails_is_reported_on_its_line(self) -> None:
        api = FakeApi(all_lists(CW=ConnectionError("timed out")))
        lines = {line.category: line for line in WorldWitcher(api, FakeStore()).status()}
        assert "timed out" in lines["CW"].error
        assert lines["RM"].error == ""
