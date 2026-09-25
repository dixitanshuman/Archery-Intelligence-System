"""The headline numbers, computed once for every filter value an archer has.

The browser never calculates a statistic. It chooses one of these blocks.
Nothing to show is None, which the site draws as "—", never 0.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import fmean, median
from typing import Iterable, Sequence

from webapp_publisher.facts import Match, Round, RoundRobinMatch

RECENT_N = 4
QUAL_ARROWS = 72
MIN_MATCHES_FOR_WIN_PCT = 6
#: The gap medians need this many competitions, the rating's own minimum.
MIN_COMPETITIONS_FOR_GAP = 3
#: The gap tiles look back as far as the rating does.
GAP_YEARS = 2


def window_start(today: date, years: int = GAP_YEARS) -> date:
    """The rating window's first day, cut exactly as PerformancePipeline cuts it."""
    try:
        return date(today.year - years, today.month, today.day)
    except ValueError:                      # 29 February, two years back
        return date(today.year - years, today.month, today.day - 1)


def _counted(rounds: Iterable[Round]) -> list[Round]:
    return sorted((r for r in rounds if r.counts), key=lambda r: (r.day, r.event_id))


def _best(rounds: Sequence[Round]) -> dict | None:
    if not rounds:
        return None
    top = max(rounds, key=lambda r: (r.score, r.day))
    return {"score": round(top.score, 1), "day": top.day.isoformat(), "competition": top.competition}


def _pct(wins: int, played: int) -> float | None:
    return round(100 * wins / played, 1) if played >= MIN_MATCHES_FOR_WIN_PCT else None


def form_line(counted: Sequence[Round]) -> list[dict]:
    """At each round from the fourth on, the mean of the latest four up to it."""
    return [{"day": counted[i].day.isoformat(),
             "value": round(fmean(r.score for r in counted[i - RECENT_N + 1:i + 1]), 1)}
            for i in range(RECENT_N - 1, len(counted))]


def elimination(matches: Iterable[Match]) -> dict | None:
    played = [m for m in matches if not m.walkover]
    if not played:
        return None
    wins = sum(m.won for m in played)
    scored = [m for m in played if m.points is not None and m.arrows]
    arrows = sum(m.arrows for m in scored)
    return {
        "matches": len(played), "wins": wins, "losses": len(played) - wins,
        "win_pct": _pct(wins, len(played)),
        "shoot_offs": sum(m.shoot_off for m in played),
        "shoot_off_wins": sum(m.shoot_off and m.won for m in played),
        "arrow_avg": ({"value": round(sum(m.points for m in scored) / arrows, 2), "arrows": arrows}
                      if arrows else None),
        "set_points_only": len(played) - len(scored),
    }


def round_robin(matches: Iterable[RoundRobinMatch]) -> dict | None:
    rows = list(matches)
    if not rows:
        return None
    decided = [m for m in rows if m.won is not None]
    wins = sum(bool(m.won) for m in decided)
    scored = [m for m in rows if m.score is not None and m.arrows]
    arrows = sum(m.arrows for m in scored)
    return {
        "matches": len(decided), "wins": wins, "losses": len(decided) - wins,
        "win_pct": _pct(wins, len(decided)),
        "arrow_avg": ({"value": round(sum(m.score for m in scored) / arrows, 2), "arrows": arrows}
                      if arrows else None),
    }


def gap(counted: Sequence[Round], *, today: date) -> dict | None:
    start = window_start(today)
    measured = [r for r in counted if r.gap_leader is not None and r.day >= start]
    if not measured:
        return None
    enough = len(measured) >= MIN_COMPETITIONS_FOR_GAP
    return {
        "leader": round(median(r.gap_leader for r in measured), 1) if enough else None,
        "top8": round(median(r.gap_top8 for r in measured), 1) if enough else None,
        "led": sum(r.gap_leader >= 0 for r in measured),
        "n": len(measured),
    }


def headline(rounds: Iterable[Round], matches: Iterable[Match],
             rr: Iterable[RoundRobinMatch], *, today: date) -> dict:
    counted = _counted(rounds)
    last_year = [r for r in counted if r.day > today - timedelta(days=365)]
    recent = counted[-RECENT_N:]
    return {
        "competitions": len(counted),
        "best_12m": _best(last_year),
        "best_all": _best(counted),
        "recent_avg": ({"value": round(fmean(r.score for r in recent), 1), "n": len(recent)}
                       if recent else None),
        "qual_arrow_avg": ({"value": round(fmean(r.score for r in last_year) / QUAL_ARROWS, 2),
                            "rounds": len(last_year)} if last_year else None),
        "elimination": elimination(matches),
        "round_robin": round_robin(rr),
        "gap": gap(counted, today=today),
        "form_line": form_line(counted),
    }


def by_filter(rounds: Sequence[Round], matches: Sequence[Match], rr: Sequence[RoundRobinMatch],
              *, today: date, filters: Iterable[str]) -> dict[str, dict]:
    return {value: headline([r for r in rounds if value in r.filters],
                            [m for m in matches if value in m.filters],
                            [x for x in rr if value in x.filters], today=today)
            for value in filters}
