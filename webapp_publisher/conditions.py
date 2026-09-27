"""How hard a competition day was, measured by the archers themselves.

A leader's score or a field average says as much about who entered as about the day:
a Final NRT full of internationals scores high whatever the wind. So each archer in a
field is compared with **their own usual level** - the median of their other counted
scores in the same category within a year either side - and the day's index is the
median of those differences. -9 means the field, archer for archer, shot nine points
below its usual: wind, heat or rain, whatever the cause.

National events only. An archer needs two other scores to have a usual level; an event
needs eight such archers to be measured, the gap's own field minimum. The words for an
index come from where it falls among every measured national event (or competition), so
the scale stays honest as the archive grows.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from statistics import median, quantiles
from typing import Iterable

from webapp_publisher.facts import MIN_FIELD, Round

#: Other scores within this many days either side make an archer's usual level.
WINDOW_DAYS = 365
MIN_OTHERS = 2
#: An event is measured when this many of its archers have a usual level.
MIN_MEASURED = MIN_FIELD
#: Percentile cut points and the word for each band, toughest first.
BAND_CUTS = (10, 25, 75, 90)
BAND_WORDS = ("Very tough", "Tough", "Typical", "Kind", "Very kind")


@dataclass(slots=True)
class Conditions:
    usual: dict[tuple[str, str], float]      # (aai id, event id) -> score minus their usual level
    events: dict[str, dict]                  # event id -> {"index", "measured", "band"}
    event_cuts: list[float]
    competition_cuts: list[float]


def _cuts(values: list[float]) -> list[float]:
    """The index values at the band percentiles; fewer than 10 values give no bands."""
    if len(values) < 10:
        return []
    q = quantiles(values, n=100, method="inclusive")
    return [round(q[p - 1], 1) for p in BAND_CUTS]


def band(index: float | None, cuts: list[float]) -> str | None:
    if index is None or not cuts:
        return None
    # An index sitting on a cut belongs to the tougher band, so the bands stay the stated share.
    return BAND_WORDS[bisect_right(cuts, index - 1e-9)]


def measure(rounds: Iterable[Round]) -> Conditions:
    counted = [r for r in rounds if r.counts and r.archive == "national"]
    history: dict[tuple[str, str], list[Round]] = defaultdict(list)
    for r in counted:
        history[(r.aai_id, r.category)].append(r)
    usual: dict[tuple[str, str], float] = {}
    by_event: dict[str, list[float]] = defaultdict(list)
    for r in counted:
        others = [o.score for o in history[(r.aai_id, r.category)]
                  if o.event_id != r.event_id and abs((o.day - r.day).days) <= WINDOW_DAYS]
        if len(others) >= MIN_OTHERS:
            # The median, not the mean: an archer's occasional bad round would drag a mean down and
            # leave a typical score sitting above "usual" - every day would look slightly kind.
            diff = round(r.score - median(others), 1)
            usual[(r.aai_id, r.event_id)] = diff
            by_event[r.event_id].append(diff)
    indexed = {e: round(median(d), 1) for e, d in by_event.items() if len(d) >= MIN_MEASURED}
    event_cuts = _cuts(list(indexed.values()))
    events = {e: {"index": v, "measured": len(by_event[e]), "band": band(v, event_cuts)} for e, v in indexed.items()}
    return Conditions(usual=usual, events=events, event_cuts=event_cuts, competition_cuts=[])


def competition_index(conditions: Conditions, event_ids: Iterable[str]) -> float | None:
    """The median of a competition's measured events."""
    values = [conditions.events[e]["index"] for e in event_ids if e in conditions.events]
    return round(median(values), 1) if values else None
