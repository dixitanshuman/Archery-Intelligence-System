"""The headline numbers, computed once for every filter value an archer has.

The browser never calculates a statistic. It chooses one of these blocks.
Nothing to show is None, which the site draws as "—", never 0.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from itertools import combinations
from statistics import fmean, median, stdev
from typing import Iterable, Sequence

from webapp_publisher.facts import Match, Round, RoundRobinMatch

RECENT_N = 4
QUAL_ARROWS = 72
#: The arrow average looks back this many days; so do best_12m and the headline's qualification arrow average (one window).
ARROW_AVERAGE_DAYS = 365
#: Elimination arrow points are only comparable to qualification arrows for the bow that shoots
#: totals: recurve elimination is set play, which records set points, not arrow scores.
ELIMINATION_ARROW_BOW = "compound"
MIN_MATCHES_FOR_WIN_PCT = 6
#: The gap medians need this many competitions, the rating's own minimum.
MIN_COMPETITIONS_FOR_GAP = 3
#: The gap tiles look back as far as the rating does.
GAP_YEARS = 2
#: A per-year rate needs this many rounds over this many months; below it the observed change stands.
MIN_ROUNDS_FOR_TREND = 6
MIN_MONTHS_FOR_TREND = 12.0
MIN_ROUNDS_FOR_CHANGE = 4
MIN_ROUNDS_FOR_CONSISTENCY = 4
CONSISTENCY_WINDOW = 12
TOP_OPPONENTS = 5
#: Bracket rounds in the order a draw runs them. Place matches (5th-6th and below) are
#: grouped, and a trial's lower bracket is its own row.
ROUND_ORDER = ("R128", "R64", "R32", "R16", "Quarter", "Semi", "Final", "3rd-4th")
PLACE_MATCHES = "Place matches"
LOWER_BRACKET = "Lower bracket"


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



def h2h_arrow_average(matches: Iterable[Match], rr: Iterable[RoundRobinMatch],
                      *, today: date, bow: str | None) -> dict | None:
    """The arrow average over the trailing 365 days across head-to-head shooting only: each
    round-robin match with a score and arrows, and, for compound only, each elimination match with
    points and arrows. Qualification never counts, which is what separates this from
    `arrow_average`. Points and arrows are summed and divided once, so a 15-arrow match and a
    2-arrow shoot-off weigh what they actually were.

    Elimination is gated on the bow for the same reason `arrow_average` gates it: recurve
    elimination is set play, so the arrow figures a source may carry for it are not comparable with
    a compound match's. The consequence is that a recurve archer's figure comes from round robin
    alone, and most have none at all -- the leaderboard hides the column on recurve boards for
    exactly that reason. None when no arrow qualifies."""
    start = today - timedelta(days=ARROW_AVERAGE_DAYS)
    elim = ([m for m in matches if m.day > start and not m.walkover and m.points is not None and m.arrows]
            if bow == ELIMINATION_ARROW_BOW else [])
    robin = [m for m in rr if m.day > start and m.score is not None and m.arrows]
    arrows = sum(m.arrows for m in elim) + sum(m.arrows for m in robin)
    if not arrows:
        return None
    points = sum(m.points for m in elim) + sum(m.score for m in robin)
    return {"value": round(points / arrows, 2), "arrows": arrows,
            "elimination_matches": len(elim), "round_robin_matches": len(robin)}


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


def match_record(matches: Iterable[Match], rr: Iterable[RoundRobinMatch]) -> dict | None:
    """Elimination and round-robin matches as one record: the elimination matches played (walkovers
    out, as elimination() has it) plus the round-robin matches decided (as round_robin() has it).
    The minimum for a percentage applies to the combined count. None when there are no matches."""
    played = [m for m in matches if not m.walkover]
    decided = [m for m in rr if m.won is not None]
    total = len(played) + len(decided)
    if not total:
        return None
    wins = sum(m.won for m in played) + sum(bool(m.won) for m in decided)
    return {"matches": total, "wins": wins, "losses": total - wins, "win_pct": _pct(wins, total)}


def arrow_average(rounds: Iterable[Round], matches: Iterable[Match], rr: Iterable[RoundRobinMatch],
                  *, today: date, bow: str | None) -> dict | None:
    """The arrow average over the trailing 365 days across everything shot: each counted
    qualification round (its score over QUAL_ARROWS arrows), each round-robin match with a score and
    arrows, and, for compound only, each elimination match with points and arrows. Points and arrows
    are summed and divided once, so a 15-arrow match weighs 15 arrows and a 72-arrow round 72, never
    one average each. None when no arrow qualifies. `bow` is "recurve" or "compound"; None leaves
    elimination out, as for recurve."""
    start = today - timedelta(days=ARROW_AVERAGE_DAYS)
    quals = [r for r in rounds if r.counts and r.day > start]
    robin = [m for m in rr if m.day > start and m.score is not None and m.arrows]
    elim = ([m for m in matches if m.day > start and not m.walkover and m.points is not None and m.arrows]
            if bow == ELIMINATION_ARROW_BOW else [])
    arrows = QUAL_ARROWS * len(quals) + sum(m.arrows for m in robin) + sum(m.arrows for m in elim)
    if not arrows:
        return None
    points = sum(r.score for r in quals) + sum(m.score for m in robin) + sum(m.points for m in elim)
    return {"value": round(points / arrows, 2), "arrows": arrows, "rounds": len(quals),
            "round_robin_matches": len(robin), "elimination_matches": len(elim),
            "elimination_included": bow == ELIMINATION_ARROW_BOW}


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


def trend(counted: Sequence[Round]) -> dict | None:
    """Points per year by Theil-Sen, the median slope over every pair of rounds, which one
    odd round cannot drag. Quoted only from 6 rounds spanning 12 months; otherwise the
    change actually observed, first three rounds against the last three. Mirrors
    archery_intel/analytics/metrics.py."""
    if len(counted) < MIN_ROUNDS_FOR_CHANGE:
        return None
    first = counted[0].day
    months = (counted[-1].day - first).days / 30.44
    observed = fmean(r.score for r in counted[-3:]) - fmean(r.score for r in counted[:3])
    per_year = None
    if len(counted) >= MIN_ROUNDS_FOR_TREND and months >= MIN_MONTHS_FOR_TREND:
        points = [((r.day - first).days / 365.25, r.score) for r in counted]
        slopes = [(y2 - y1) / (x2 - x1) for (x1, y1), (x2, y2) in combinations(points, 2) if x2 != x1]
        per_year = round(median(slopes), 1) if slopes else None
    return {"per_year": per_year, "observed": round(observed, 1), "rounds": len(counted),
            "months": round(months, 1)}


def yearly(counted: Sequence[Round]) -> list[dict]:
    """Per calendar year with a counted round: its mean score, how many rounds that mean rests on,
    and the change from the previous year that had rounds (None for the first, and `since` names
    that year so a gap shows). Every such year is listed, thin ones included, oldest first."""
    by_year: dict[int, list[float]] = defaultdict(list)
    for r in counted:
        by_year[r.day.year].append(r.score)
    out: list[dict] = []
    previous: tuple[int, float] | None = None
    for year in sorted(by_year):
        mean = fmean(by_year[year])
        out.append({"year": year, "mean": round(mean, 1), "rounds": len(by_year[year]),
                    "change": round(mean - previous[1], 1) if previous else None,
                    "since": previous[0] if previous else None})
        previous = (year, mean)
    return out


def consistency(counted: Sequence[Round]) -> dict | None:
    """The spread of the latest 12 scores: their standard deviation, and that as a share of the mean."""
    latest = [r.score for r in counted[-CONSISTENCY_WINDOW:]]
    if len(latest) < MIN_ROUNDS_FOR_CONSISTENCY:
        return None
    sd = stdev(latest)
    return {"sd": round(sd, 1), "cv": round(100 * sd / fmean(latest), 2), "rounds": len(latest)}


def conversion(counted: Sequence[Round]) -> dict | None:
    """Where they finished against where they qualified. A positive move is places gained."""
    moves = [r.rank - r.finish for r in counted if r.rank is not None and r.finish is not None]
    if not moves:
        return None
    return {"n": len(moves), "better": sum(m > 0 for m in moves), "same": sum(m == 0 for m in moves),
            "worse": sum(m < 0 for m in moves), "median_move": round(median(moves), 1)}


def _round_group(name: str) -> str:
    if name in ROUND_ORDER or name == LOWER_BRACKET:
        return name
    return PLACE_MATCHES


def _record(matches: Sequence[Match]) -> tuple[int, int]:
    wins = sum(m.won for m in matches)
    return wins, len(matches) - wins


def match_play(matches: Iterable[Match]) -> dict | None:
    played = [m for m in matches if not m.walkover]
    if not played:
        return None
    by_round = []
    for name in (*ROUND_ORDER, PLACE_MATCHES, LOWER_BRACKET):
        group = [m for m in played if _round_group(m.round) == name]
        if group:
            wins, losses = _record(group)
            by_round.append({"round": name, "wins": wins, "losses": losses, "win_pct": _pct(wins, len(group))})
    close = [m for m in played if m.close]
    close_wins, close_losses = _record(close)
    met: dict[str, list[Match]] = defaultdict(list)
    for m in played:
        if m.opponent is not None:
            met[m.opponent_id or f"name:{m.opponent}"].append(m)
    often = sorted((group for group in met.values() if len(group) >= 2),
                   key=lambda g: (-len(g), -sum(m.won for m in g), g[0].opponent))[:TOP_OPPONENTS]
    return {
        "by_round": by_round,
        "close": {"matches": len(close), "wins": close_wins, "losses": close_losses,
                  "win_pct": _pct(close_wins, len(close))},
        "opponents": [{"name": g[0].opponent, "id": g[0].opponent_id, "noc": g[0].opponent_noc,
                       "wins": _record(g)[0], "losses": _record(g)[1]} for g in often],
    }


def abroad(rounds: Sequence[Round], matches: Sequence[Match]) -> dict | None:
    """Results at world events: how many, where they qualified and finished, and the record by nation."""
    world = [r for r in rounds if r.archive == "international"]
    played = [m for m in matches if m.archive == "international" and not m.walkover]
    if not world and not played:
        return None
    ranks = [r.rank for r in world if r.rank is not None]
    finishes = [r.finish for r in world if r.finish is not None]
    by_nation: dict[str, list[Match]] = defaultdict(list)
    for m in played:
        if m.opponent_noc and m.opponent_noc != "IND":
            by_nation[m.opponent_noc].append(m)
    nations = sorted(by_nation.items(), key=lambda kv: (-len(kv[1]), -sum(m.won for m in kv[1]), kv[0]))
    wins, losses = _record(played)
    return {
        "events": len({r.competition_id for r in world}),
        "median_rank": round(median(ranks), 1) if ranks else None,
        "best_rank": min(ranks) if ranks else None,
        "best_finish": min(finishes) if finishes else None,
        "matches": len(played), "wins": wins, "losses": losses, "win_pct": _pct(wins, len(played)),
        "nations": [{"noc": noc, "wins": _record(ms)[0], "losses": _record(ms)[1]}
                    for noc, ms in nations],
    }


def headline(rounds: Iterable[Round], matches: Iterable[Match],
             rr: Iterable[RoundRobinMatch], *, today: date, bow: str | None = None) -> dict:
    rounds = list(rounds)
    matches = list(matches)
    rr = list(rr)
    counted = _counted(rounds)
    last_year = [r for r in counted if r.day > today - timedelta(days=ARROW_AVERAGE_DAYS)]
    recent = counted[-RECENT_N:]
    trend_window = [r for r in counted if r.day >= window_start(today)]
    return {
        "competitions": len(counted),
        "best_12m": _best(last_year),
        "best_all": _best(counted),
        "recent_avg": ({"value": round(fmean(r.score for r in recent), 1), "n": len(recent)}
                       if recent else None),
        "qual_arrow_avg": ({"value": round(fmean(r.score for r in last_year) / QUAL_ARROWS, 2),
                            "rounds": len(last_year)} if last_year else None),
        "arrow_avg_12m": arrow_average(rounds, matches, rr, today=today, bow=bow),
        "h2h_arrow_avg": h2h_arrow_average(matches, rr, today=today, bow=bow),
        "elimination": elimination(matches),
        "round_robin": round_robin(rr),
        "match_record": match_record(matches, rr),
        "gap": gap(counted, today=today),
        "form_line": form_line(counted),
        "yearly": yearly(counted),
        "trend": trend(trend_window), "consistency": consistency(counted), "conversion": conversion(counted),
        "match_play": match_play(matches), "abroad": abroad(rounds, matches),
    }


def by_filter(rounds: Sequence[Round], matches: Sequence[Match], rr: Sequence[RoundRobinMatch],
              *, today: date, filters: Iterable[str], bow: str | None = None) -> dict[str, dict]:
    return {value: headline([r for r in rounds if value in r.filters],
                            [m for m in matches if value in m.filters],
                            [x for x in rr if value in x.filters], today=today, bow=bow)
            for value in filters}
