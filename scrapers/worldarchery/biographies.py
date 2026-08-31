"""Dates of birth for international archers, from World Archery.

The results feed carries no age. `ATHLETEBIOGRAPHY` does - a different content
type on the same host, one athlete per request, returning a `DoB` alongside the
archer's name, nation and career summary. That single field is what lets an
international score be read as "good for a 17-year-old" rather than only as
"good".

**One request per athlete, so the scope is chosen rather than exhaustive.**
There are 8,375 archers in the archive and no bulk endpoint; asking for all of
them would be an hour of requests for data most of them will never be compared
on. The callers ask for the cohort they need - the Olympians, the archers
linked to the Indian roster - and the rest stay unasked.

Responses are cached in the same SQLite store the results harvester uses, so a
re-run costs nothing and an interrupted sweep loses nothing.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date

from scrapers.worldarchery.cache import ResponseCache
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["Biography", "BIOGRAPHY", "fetch_biography", "harvest_biographies"]

#: The content type. Not in `harvest.py`'s list because it is keyed on an
#: athlete rather than a competition, and shares none of that flow.
BIOGRAPHY = "ATHLETEBIOGRAPHY"

#: Politeness between requests, matching the results harvester.
DELAY = 0.4


@dataclass(slots=True)
class Biography:
    """What the feed publishes about one archer."""

    wa_athlete_id: str
    name: str = ""
    noc: str = ""
    gender: str = ""
    country: str = ""
    date_of_birth: date | None = None
    age: int | None = None

    @property
    def has_birthday(self) -> bool:
        return self.date_of_birth is not None


def _parse(payload) -> dict | None:
    """The one athlete record inside a biography response, or None."""
    if isinstance(payload, dict):
        items = payload.get("items", payload)
    else:
        items = payload
    if isinstance(items, list):
        items = items[0] if items else None
    return items if isinstance(items, dict) and items.get("Id") else None


def _read(record: dict, athlete_id: str) -> Biography:
    born = None
    raw = (record.get("DoB") or "").strip()
    if raw:
        try:
            born = date.fromisoformat(raw[:10])
        except ValueError:
            # A malformed date is left unset rather than guessed at.
            logger.debug("Unreadable DoB %r for athlete %s", raw, athlete_id)

    given = (record.get("GName") or "").strip()
    family = (record.get("FName") or "").strip()
    return Biography(
        wa_athlete_id=str(record.get("Id") or athlete_id),
        name=" ".join(p for p in (given, family) if p),
        noc=str(record.get("NOC") or ""),
        gender=str(record.get("Gender") or ""),
        country=str(record.get("CountryName") or ""),
        date_of_birth=born,
        age=record.get("Age") if isinstance(record.get("Age"), int) else None,
    )


def fetch_biography(api, cache: ResponseCache, athlete_id: str, *,
                    refetch: bool = False) -> Biography | None:
    """One archer's biography, from the cache where it is already there."""
    key = dict(content=BIOGRAPHY, comp_id=0, cat_code="",
               athlete_id=str(athlete_id))
    if not refetch and cache.has(**key):
        payload = cache.get(**key)
    else:
        payload = api.biography(athlete_id)
        cache.put(payload=payload, **key)

    record = _parse(payload)
    return _read(record, str(athlete_id)) if record else None


def harvest_biographies(api, cache: ResponseCache, athlete_ids,
                        *, refetch: bool = False, delay: float = DELAY,
                        stream=None) -> list[Biography]:
    """Fetch a cohort, reporting progress. Never raises on one bad athlete."""
    found: list[Biography] = []
    wanted = list(dict.fromkeys(str(a) for a in athlete_ids))
    for position, athlete_id in enumerate(wanted, start=1):
        cached = cache.has(content=BIOGRAPHY, comp_id=0, cat_code="",
                           athlete_id=athlete_id)
        try:
            biography = fetch_biography(api, cache, athlete_id, refetch=refetch)
        except Exception as exc:                          # noqa: BLE001
            logger.warning("Biography for %s failed: %s", athlete_id, exc)
            biography = None
        if biography is not None:
            found.append(biography)
        if stream is not None and (position % 25 == 0 or position == len(wanted)):
            born = sum(1 for b in found if b.has_birthday)
            print(f"   {position}/{len(wanted)} asked, {born} with a date of "
                  f"birth", file=stream, flush=True)
        if not cached and not refetch:
            time.sleep(delay)
    return found
