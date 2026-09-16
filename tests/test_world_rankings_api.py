"""The world rankings request, and that every existing request is unchanged."""

from __future__ import annotations

import urllib.parse

from scrapers.worldarchery.api import WorldArcheryApi


class Recorder(WorldArcheryApi):
    """The real client with the network replaced by a canned payload."""

    def __init__(self, payload) -> None:
        super().__init__(delay=0)
        self.urls: list[str] = []
        self._payload = payload

    def _get(self, url, *, timeout=None):
        self.urls.append(url)
        return self._payload


def _params(url: str) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def test_a_whole_list_is_requested_by_default() -> None:
    api = Recorder({"items": [{"Rnk": 1}]})
    assert api.world_rankings("RM") == [{"Rnk": 1}]
    params = _params(api.urls[0])
    assert (params["content"], params["CatCode"], params["RBP"]) == (
        "WORLDRANKINGS", "RM", "ALL")
    assert api.urls[0].startswith("https://api.worldarchery.sport/")


def test_the_status_probe_asks_for_one_entry() -> None:
    api = Recorder({"items": []})
    api.world_rankings("CW", limit=1)
    assert _params(api.urls[0])["RBP"] == "1"


def test_a_refused_request_returns_nothing() -> None:
    """The host reports a bad request inside ``items``, not as an HTTP error."""
    api = Recorder({"items": {"error": "CONTENT request not valid"}})
    assert api.world_rankings("RM") == []


def test_existing_requests_still_ask_for_everything() -> None:
    api = Recorder({"items": []})
    api.qualification(901, "RM")
    assert _params(api.urls[0])["RBP"] == "ALL"
