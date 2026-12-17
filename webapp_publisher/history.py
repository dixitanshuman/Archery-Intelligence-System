"""Rating history: Peak, Consistency and Form as they stood at the end of each quarter.

Each point is the real rating as of that day, computed exactly as the site's own
rating is: `run_pipeline(day, before=day + 1)` uses that day for the age band, the
2-year look-back and Form's window, and leaves out every score shot after it. So a
point is what the archer page would have shown on that day, not a re-reading of
today's numbers.

Quarter ends keep the cost fixed (one pipeline run per point, HISTORY_YEARS * 4 of
them) whatever the competition calendar did, and they show the window rolling on
in a quiet spell as well as a jump after a competition. Today's rating closes the
line, so its last point always equals the number in the rating card.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Iterable

from webapp_publisher.movement import PARTS

#: How far back the history reaches.
HISTORY_YEARS = 3

_QUARTER_ENDS = ((3, 31), (6, 30), (9, 30), (12, 31))


def quarter_ends(today: date, years: int = HISTORY_YEARS) -> list[date]:
    """Every quarter's last day strictly before `today`, oldest first, the last `years * 4`."""
    days = [date(y, m, d) for y in range(today.year - years - 1, today.year + 1)
            for m, d in _QUARTER_ENDS]
    return [d for d in days if d < today][-years * 4:]


def point(day: date, rating: dict) -> dict | None:
    """One day's numbers: Final Points, each part's points and score. None when nothing was rated."""
    values = {part: (rating.get(part) or {}).get("points") for part in PARTS}
    if rating.get("final_points") is None and all(v is None for v in values.values()):
        return None
    # The score each part's points were drawn from (a 720 score), so the chart can show either scale.
    scores = {f"{part}_score": (rating.get(part) or {}).get("score") for part in PARTS}
    return {"day": day.isoformat(), "final_points": rating.get("final_points"), **values, **scores,
            "competitions": rating.get("competitions")}


def assemble(snapshots: Iterable[tuple[date, dict[tuple[str, str], dict]]]) -> dict[tuple[str, str], list[dict]]:
    """(AAI id, category) -> its points, oldest first. Snapshots may come in any order."""
    out: dict[tuple[str, str], list[dict]] = {}
    for day, ratings in sorted(snapshots, key=lambda s: s[0]):
        for key, rating in ratings.items():
            p = point(day, rating)
            if p is not None:
                out.setdefault(key, []).append(p)
    return out


def build_history(today: date, current: dict[tuple[str, str], dict],
                  rate: Callable[[date], dict[tuple[str, str], dict]],
                  years: int = HISTORY_YEARS) -> dict[tuple[str, str], list[dict]]:
    """`rate(day)` gives the ratings as they stood on `day`; `current` is today's, which closes each line."""
    snapshots = [(day, rate(day)) for day in quarter_ends(today, years)]
    return assemble([*snapshots, (today, current)])


def rate_as_of(day: date) -> dict[tuple[str, str], dict]:
    """The ratings as the site would have shown them on `day`."""
    from webapp_publisher.rating import ratings_from_pipeline, run_pipeline
    return ratings_from_pipeline(run_pipeline(day, before=day + timedelta(days=1)))
