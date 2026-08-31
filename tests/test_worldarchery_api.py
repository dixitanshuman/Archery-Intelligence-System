"""Tests for the World Archery JSON client.

The competition list endpoint accepts a lowercase ``page`` parameter, ignores
it, and returns the first page anyway. Nothing about that failure is visible
from the response - no error, no warning, just the same rows again - so the
parameter name is pinned here rather than left to be rediscovered.
"""

from __future__ import annotations

import urllib.parse
from datetime import date
from itertools import islice

import pytest

from scrapers.worldarchery.api import WorldArcheryApi


def _entry(comp_id: int, start: str, **overrides) -> dict:
    """A minimal competition list entry: outdoor target, with results."""
    return {
        "ID": comp_id,
        "Name": f"Competition {comp_id}",
        "DFrom": start,
        "Place": "Somewhere",
        "CountryName": "Nowhere",
        "WithRes": True,
        "ComDis": 1,
        "IsCancelled": False,
        "CatInd": [{"Code": "RM"}],
        "Level": "World Cup",
        "SubLevel": "World Cup Stage",
        **overrides,
    }


#: No test here needs more requests than this. The cap exists so that a
#: regression in the paging logic fails a test instead of hanging the suite -
#: which is exactly what the original lowercase-``page`` bug did when this file
#: was first written against it.
_MAX_REQUESTS = 20


class RecordingApi(WorldArcheryApi):
    """Serves canned pages and remembers every URL it was asked for."""

    def __init__(self, pages: list[list[dict]], *, ignore_paging: bool = False):
        super().__init__(delay=0.0)
        self._pages = pages
        self._ignore_paging = ignore_paging
        self.urls: list[str] = []

    def _get(self, url: str, *, timeout: float | None = None):  # type: ignore[override]
        self.urls.append(url)
        if len(self.urls) > _MAX_REQUESTS:
            raise AssertionError(
                f"the walk made more than {_MAX_REQUESTS} requests; paging is not advancing"
            )
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "ALL" in query.get("RBP", []):
            return {"items": [row for page in self._pages for row in page]}
        # Reproduce the real bug on demand: honour only the capitalised spelling.
        wanted = 0 if self._ignore_paging else int(query.get("Page", ["0"])[0])
        return {"items": self._pages[wanted] if wanted < len(self._pages) else []}

    def params(self, index: int = 0) -> dict[str, list[str]]:
        return urllib.parse.parse_qs(urllib.parse.urlparse(self.urls[index]).query)


WINDOW = {"since": date(2000, 1, 1), "until": date(2030, 1, 1)}


def test_competition_list_pages_on_capital_page():
    """The lowercase spelling is silently ignored by the live API."""
    api = RecordingApi([[_entry(1, "2025-06-01")], []])
    list(api.competitions(**WINDOW))

    params = api.params()
    assert params["Page"] == ["0"], "the page parameter must be capitalised"
    assert "page" not in params, "the lowercase spelling is accepted but ignored"


def test_paging_advances_and_yields_every_page():
    api = RecordingApi(
        [
            [_entry(1, "2025-06-01"), _entry(2, "2025-05-01")],
            [_entry(3, "2024-06-01")],
            [],
        ]
    )
    found = [c.id for c in api.competitions(**WINDOW)]

    assert found == [1, 2, 3]
    assert [api.params(i)["Page"][0] for i in range(3)] == ["0", "1", "2"]


def test_the_walk_terminates_on_an_empty_page():
    api = RecordingApi([[_entry(1, "2025-06-01")], []])
    assert [c.id for c in api.competitions(**WINDOW)] == [1]
    assert len(api.urls) == 2, "should stop as soon as a page comes back empty"


def test_a_feed_that_never_advances_raises_instead_of_looping():
    """Guards the exact failure the lowercase parameter used to cause.

    Consumed through ``islice`` so that losing the guard fails this test on the
    assertion rather than hanging the suite on an endless generator.
    """
    api = RecordingApi([[_entry(1, "2025-06-01")], [_entry(2, "2024-06-01")]], ignore_paging=True)

    with pytest.raises(ConnectionError, match="did not advance"):
        list(islice(api.competitions(**WINDOW), 50))


def test_the_walk_stops_once_the_feed_passes_the_window():
    """Sorted newest first, so the first too-old entry ends the walk."""
    api = RecordingApi([[_entry(1, "2025-06-01"), _entry(2, "2019-06-01")], [_entry(3, "2018-01-01")]])
    found = [c.id for c in api.competitions(since=date(2024, 1, 1), until=date(2030, 1, 1))]

    assert found == [1]
    assert len(api.urls) == 1, "no further page should be fetched"


@pytest.mark.parametrize(
    "overrides, why",
    [
        ({"ComDis": 2}, "indoor"),
        ({"WithRes": False}, "no results published"),
        ({"IsCancelled": True}, "cancelled"),
    ],
)
def test_ineligible_competitions_are_skipped(overrides, why):
    api = RecordingApi([[_entry(1, "2025-06-01", **overrides)], []])
    assert not list(api.competitions(**WINDOW)), why


def test_catalogue_asks_for_the_whole_archive_in_one_request():
    api = RecordingApi([[_entry(1, "2025-06-01")], [_entry(2, "2024-06-01")]])
    found = api.catalogue()

    assert [c.id for c in found] == [1, 2]
    assert len(api.urls) == 1, "the archive is one request, not a walk"
    assert api.params()["RBP"] == ["ALL"]


def test_catalogue_returns_competitions_newest_first():
    api = RecordingApi([[_entry(1, "2019-06-01"), _entry(2, "2025-06-01"), _entry(3, "2022-06-01")]])
    assert [c.id for c in api.catalogue()] == [2, 3, 1]


def test_competition_carries_the_tag_the_benchmark_rules_select_on():
    api = RecordingApi([[_entry(1, "2024-07-25", Level="Olympic Games", SubLevel="Summer Olympic Games")]])
    competition = api.catalogue()[0]

    assert competition.sub_level == "Summer Olympic Games"
    assert competition.level == "Olympic Games"
    assert competition.year == 2024
    assert competition.comp_date == "25-07-2024"
