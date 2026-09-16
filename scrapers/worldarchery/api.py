"""Thin client for the World Archery data API.

The public site is an Angular app; everything it renders comes from two JSON
hosts, so this scraper talks to those directly rather than parsing HTML. That
removes every fragile part of web scraping - no CSS selectors, no lazy loading,
no pagination widgets - and it is the same data the site itself displays.

Endpoints, all confirmed against live data:

``COMPETITIONS``
    ``api.worldarchery.org/v3/COMPETITIONS/`` - the competition list, with real
    pagination via ``pageInfo``.
``QUAIND``
    ``api.worldarchery.sport/?content=QUAIND`` - qualification standings for one
    competition and category. Individual only; team results are a different
    content type, so team events cannot leak in.
``QUAINDARROWS``
    ``...&content=QUAINDARROWS&Id=<athlete>`` - that athlete's arrows, grouped
    by distance. Each group's ``Score`` is one 36-arrow half.
``MATCHIND``
    ``...&content=MATCHIND`` - every elimination match for one category, both
    competitors, arrow by arrow.
``RANKIND``
    ``...&content=RANKIND`` - the final placing of every athlete in a category,
    not only the podium.
``CATEGORIES``
    ``...&content=CATEGORIES`` - the categories one competition ran.

The names are a closed vocabulary and the host rejects anything outside it with
``{"error": "CONTENT request not valid"}`` rather than an empty result, so a
misspelling fails loudly. ``ELIMIND`` is accepted but always empty; the
elimination data lives under ``MATCHIND``.

Two ways to read the competition list are exposed. :meth:`WorldArcheryApi.competitions`
walks a date window; :meth:`WorldArcheryApi.catalogue` pulls the whole archive in
one request with ``RBP=ALL``. The benchmark module needs the second: its
selection rules count backwards from today by competition *tag*, not by date, so
it cannot know in advance how far back it has to reach.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from typing import Any, Iterator

from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["WorldArcheryApi", "Competition"]

_LIST_HOST = "https://api.worldarchery.org/v3"
_DATA_HOST = "https://api.worldarchery.sport"

#: Discipline 1 is outdoor target. 2 is indoor, 3 field, 4 3D - all excluded.
OUTDOOR_TARGET = 1

#: Pulling the whole competition archive in one request is comfortably slower
#: than any per-competition call, so it gets its own, much longer, budget.
#: Measured at roughly two minutes against the live API.
_ARCHIVE_TIMEOUT = 240.0

#: How the competition list endpoint spells its page parameter. Capitalised, and
#: the lowercase spelling fails silently - see :meth:`WorldArcheryApi.competitions`.
_PAGE_PARAM = "Page"
_PAGE_SIZE = 100


def _first_id(items: list[dict]) -> int | None:
    """Id of a page's first entry, used to tell whether paging advanced."""
    try:
        return int(items[0]["ID"])
    except (IndexError, KeyError, TypeError, ValueError):
        return None


@dataclass(frozen=True, slots=True)
class Competition:
    """One competition, as the scraper needs it."""

    id: int
    name: str
    start: str  # ISO date, e.g. 2025-06-03
    place: str
    country: str
    categories: tuple[str, ...]
    #: World Archery's own classification, e.g. ``Olympic Games`` / ``World Cup``.
    level: str = ""
    #: The finer tag the website shows on each result card, e.g. ``Summer
    #: Olympic Games``, ``World Cup Stage``, ``World Archery Youth
    #: Championships``. This is what the benchmark rules select on.
    sub_level: str = ""

    @property
    def year(self) -> int:
        """Calendar year the competition started in."""
        return int(self.start[:4])

    @property
    def comp_date(self) -> str:
        """Start date as DD-MM-YYYY, matching the domestic extraction."""
        year, month, day = self.start.split("-")
        return f"{day}-{month}-{year}"

    @property
    def venue(self) -> str:
        """``City, Country`` as World Archery displays it."""
        parts = [p.strip() for p in (self.place, self.country) if p and p.strip()]
        return ", ".join(dict.fromkeys(parts))  # de-duplicated, order kept


class WorldArcheryApi:
    """Fetches competitions and qualification results.

    Requests are rate limited and retried. The site is a public resource being
    read at a polite pace; the delay is deliberate, not incidental.
    """

    def __init__(self, *, delay: float = 0.4, retries: int = 3, timeout: float = 45.0):
        self._delay = delay
        self._retries = retries
        self._timeout = timeout
        self._last_call = 0.0

    # -- transport ---------------------------------------------------------

    def _get(self, url: str, *, timeout: float | None = None) -> Any:
        """Fetch and decode JSON, retrying transient failures.

        *timeout* overrides the client default for one call. The archive
        endpoints are far slower than the per-competition ones and need it.
        """
        timeout = timeout or self._timeout
        wait = self._delay - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)

        last: Exception | None = None
        for attempt in range(1, self._retries + 1):
            try:
                request = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "ArcheryResultAnalysis/1.0 (results research)",
                        "Accept": "application/json",
                    },
                )
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    body = response.read().decode("utf-8", "replace")
                self._last_call = time.monotonic()
                return json.loads(body)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last = exc
                if attempt < self._retries:
                    backoff = self._delay * (2**attempt)
                    logger.debug("Retry %d for %s after %s", attempt, url, exc)
                    time.sleep(backoff)

        raise ConnectionError(f"Could not fetch {url}: {last}")

    def _data(self, content: str, *, page_size: int | str = "ALL",
              **params: Any) -> list[dict]:
        """Call the results host and return its ``items`` list.

        *page_size* is the host's ``RBP``. Every caller wants the whole result
        except the world rankings status probe, which needs one entry to read
        a list's issue date.
        """
        params.update(content=content, v=3, RBP=page_size)
        payload = self._get(f"{_DATA_HOST}/?{urllib.parse.urlencode(params)}")
        items = payload.get("items") if isinstance(payload, dict) else payload
        if isinstance(items, dict):  # the API reports errors inside `items`
            logger.warning("API refused %s: %s", content, items)
            return []
        return items or []

    def biography(self, athlete_id) -> list[dict]:
        """One archer's biography, which is where the date of birth lives.

        A different content type from the results, keyed on the athlete rather
        than the competition. It is the only place World Archery publishes a
        date of birth, and without one an international score cannot be read
        against an age.
        """
        return self._data("ATHLETEBIOGRAPHY", Id=athlete_id)

    def world_rankings(self, category: str, *,
                       limit: int | str = "ALL") -> list[dict]:
        """One individual world ranking list, as World Archery publishes it.

        ``WORLDRANKINGS`` on the results host, confirmed against the live
        service on 2026-09-16: one entry per ranked archer, carrying ``Rnk``,
        ``RnkOld``, ``Cat``, ``Points``, ``RnkDtIssued``, ``RnkDtSince`` and an
        ``Athlete`` block. ``RM``, ``RW``, ``CM`` and ``CW`` are the senior
        individual lists. *limit* caps the entries returned; ``1`` is enough
        to read a list's issue date.
        """
        return self._data("WORLDRANKINGS", page_size=limit, CatCode=category)

    # -- competitions ------------------------------------------------------

    def competitions(self, *, since: date, until: date) -> Iterator[Competition]:
        """Yield outdoor target competitions with results, newest first.

        Stops as soon as the feed passes *since*, which it can do safely because
        the query sorts by date descending.

        The page parameter is ``Page``, capitalised. The lowercase spelling is
        accepted and silently ignored - the response still reports ``page: 0``
        and returns the newest rows - so a misspelling here does not fail, it
        quietly re-reads the first page forever. :data:`_PAGE_PARAM` is asserted
        by the test suite for that reason.

        Paging rather than :meth:`catalogue` is deliberate: one page of 100 is
        roughly two orders of magnitude faster than pulling the whole archive,
        and the usual window fits inside the first page or two.
        """
        page = 0
        previous_first: int | None = None
        while True:
            payload = self._get(
                f"{_LIST_HOST}/COMPETITIONS/?Cancelled=-1&Detailed=1&EventTypeId=1"
                f"&RBP={_PAGE_SIZE}&{_PAGE_PARAM}={page}&SortBy=-DATE&WithResults=1"
            )
            items = payload.get("items") or []
            if not items:
                return

            # A page that opens on the same competition as the last one means
            # the feed is not advancing. Left alone that is an infinite loop, so
            # it is raised rather than logged.
            first = _first_id(items)
            if first is not None and first == previous_first:
                raise ConnectionError(
                    f"Competition feed did not advance past page {page - 1}: "
                    f"page {page} opens on competition {first} again. "
                    f"The list endpoint pages on {_PAGE_PARAM!r}."
                )
            previous_first = first

            for raw in items:
                start = str(raw.get("DFrom") or "")
                if not start:
                    continue
                if start < since.isoformat():
                    return  # sorted descending, so everything after is older
                if start > until.isoformat():
                    continue  # future competition
                if not self._is_eligible(raw):
                    continue

                yield self._to_competition(raw)
            page += 1

    def catalogue(self) -> list[Competition]:
        """Every outdoor target competition with results, newest first.

        One request. ``RBP=ALL`` returns the complete archive - currently ~830
        competitions back to 1931 - which removes the need to page at all.

        It is not free: the server takes around two minutes to assemble it,
        against about a second for a single 100-row page. That is worth paying
        when the whole archive is genuinely needed, as the benchmark rules need
        it, and not worth paying to walk a recent date window - which is why
        :meth:`competitions` still pages.
        """
        payload = self._get(
            f"{_LIST_HOST}/COMPETITIONS/?Cancelled=-1&Detailed=1&EventTypeId=1"
            f"&RBP=ALL&SortBy=-DATE&WithResults=1",
            timeout=_ARCHIVE_TIMEOUT,
        )
        items = payload.get("items") or []
        competitions = [
            self._to_competition(raw)
            for raw in items
            if raw.get("DFrom") and self._is_eligible(raw)
        ]
        competitions.sort(key=lambda c: c.start, reverse=True)
        logger.info("Catalogue: %d outdoor target competitions with results", len(competitions))
        return competitions

    @staticmethod
    def _to_competition(raw: dict) -> Competition:
        """Build a :class:`Competition` from one raw feed entry."""
        return Competition(
            id=int(raw["ID"]),
            name=str(raw.get("Name") or "").strip(),
            start=str(raw.get("DFrom") or ""),
            place=str(raw.get("Place") or "").strip(),
            country=str(raw.get("CountryName") or "").strip(),
            categories=tuple(
                str(c.get("Code")) for c in (raw.get("CatInd") or []) if c.get("Code")
            ),
            level=str(raw.get("Level") or "").strip(),
            sub_level=str(raw.get("SubLevel") or "").strip(),
        )

    @staticmethod
    def _is_eligible(raw: dict) -> bool:
        """Whether a competition is an outdoor target event with results."""
        if raw.get("IsCancelled"):
            return False
        if not raw.get("WithRes"):
            return False
        # Indoor, field and 3D live in the same feed under other disciplines.
        return int(raw.get("ComDis") or 0) == OUTDOOR_TARGET

    # -- results -----------------------------------------------------------

    def qualification_block(self, competition_id: int, category: str) -> dict:
        """The whole qualification block for one category, individual only.

        Alongside ``Results`` the block carries the standings headers, which name
        the scoring system in use - worth having when deciding whether a round
        was the standard 720. Returns an empty mapping when nothing was
        published.
        """
        blocks = self._data("QUAIND", CompId=competition_id, CatCode=category)
        return blocks[0] if blocks else {}

    def qualification(self, competition_id: int, category: str) -> list[dict]:
        """Qualification standings for one category, individual only."""
        return self.qualification_block(competition_id, category).get("Results") or []

    def categories(self, competition_id: int) -> list[dict]:
        """Every category the competition ran, individual and team alike.

        The competition list already carries ``CatInd``, but only for entries
        pulled with ``Detailed=1``; this asks the results host directly, which
        is what the site itself does and what a competition fetched from cache
        can be re-read against.
        """
        return self._data("CATEGORIES", CompId=competition_id)

    def matches(self, competition_id: int, category: str) -> list[dict]:
        """Every elimination match for one category, individual only.

        Each match carries both competitors with their qualification seed,
        set points, per-end totals (``SP``), the arrows themselves (``Arr``),
        any shoot-off (``ArrTB``/``TB``), a ``Bye`` flag and ``Irm`` - the
        irregularity mark that records a withdrawal or disqualification rather
        than a score.

        The round is *not* in here in any directly usable form: see
        :mod:`scrapers.worldarchery.rounds` for why ``Phase`` has to be read
        together with how many matches share it.
        """
        blocks = self._data("MATCHIND", CompId=competition_id, CatCode=category)
        return (blocks[0].get("Matches") or []) if blocks else []

    def ranking(self, competition_id: int, category: str) -> list[dict]:
        """Final placings for one category - every athlete, not just medallists.

        This is the competition's own answer to "where did each archer finish",
        covering the whole field including those knocked out in the first round
        and those who never left qualification. It is the international
        equivalent of the domestic ranking column, and unlike a bracket it needs
        no derivation.
        """
        blocks = self._data("RANKIND", CompId=competition_id, CatCode=category)
        return (blocks[0].get("Results") or []) if blocks else []

    def arrows(self, competition_id: int, category: str, athlete_id: str) -> list[dict]:
        """The athlete's scorecard, one block per distance, in distance order.

        Each block carries ``Score`` and an ``Ends`` list whose ``Arrows`` hold
        the face values as strings. Those face values are what tells a standard
        720 round apart from anything else, so this is exposed raw rather than
        pre-summarised.
        """
        blocks = self._data(
            "QUAINDARROWS", CompId=competition_id, CatCode=category, Id=athlete_id
        )
        return sorted(blocks, key=lambda b: b.get("Distance") or 0)

    def halves(self, competition_id: int, category: str, athlete_id: str) -> list[int]:
        """The athlete's per-distance scores - normally two 36-arrow halves.

        Returns the scores in distance order. A competition that publishes only
        a combined total yields a single value, which the caller treats as
        "halves unavailable" rather than inventing a split.
        """
        return [
            int(b.get("Score") or 0)
            for b in self.arrows(competition_id, category, athlete_id)
        ]
