# VBF Archery Webapp, Plan 3a: The Archer Page, Complete

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the archer page with the rest of the spec's numbers, charts and tables:
- two new tiles, **Trend** and **Consistency**;
- a **Where they stand** chart: their season best in the national field;
- a **Qualification → finish** chart;
- a **Match play** card: win/loss by round, close matches, shoot-offs and the opponents met most often;
- an **Abroad** card: world events, qualifying ranks, best finish, and the record against each nation;
- a **Matches** table, with each opponent linked.

The pathway chart and the talent index come later. They share their engines with the Analytics and Talent ID pages, which build them.

**Architecture:** Each task adds one layer:
- **Facts:** `webapp_publisher/facts.py` matches learn their opponent, score and scoring type.
- **Stats:** `stats.py` adds five blocks to every filter block (trend, consistency, conversion, match_play, abroad).
- **Standings:** a new `standing.py` builds every national field's season bests once, and each archer's document gets a `standing` block per national filter.
- **Document:** the archer document gains a `matches` list.
- **Page:** the React page adds the tiles, three cards and a table.

The browser still computes nothing beyond layout.

**Tech Stack:** as Plan 1: Python 3.12, psycopg 3, pytest; React 19, TypeScript 5, Vitest, d3-scale.

**Spec:** [Part 1](../specs/2026-09-23-vbf-archery-webapp-design.md), section *Archer*: headline numbers, match play, charts 2–5 and tables. The definitions this plan settles are added to the spec in the same commit as this plan.

## Global Constraints

- **Every number is computed in Python.** The browser only picks a precomputed value, hides rows outside the filter, and does layout: axis extents, bar widths, point offsets, drawing order.
- **The rating is never touched.** A publish dry run must show no REFUSED block and `unrated: 0`.
- **Rules that apply here:**
  - scores under 400 and single-distance rounds never count;
  - byes and walkovers never count as matches;
  - win % needs 6 matches;
  - trend needs 6 rounds over 12 months for a rate, and otherwise shows the observed change from 4 rounds;
  - consistency needs 4 rounds;
  - a missing value shows "—", never 0.
- **Definitions settled here:**
  - **Consistency** is the standard deviation of the latest 12 counted scores, and as a share of their mean.
  - **Close match:** within two set points (recurve) or three arrow points (compound). This is the prototype's calibration.
  - **Where they stand:** the archer's season best against every archer's season best in the national field, for the category, season and filter. The season runs 1 April to 31 March.
- **Filter values:** exactly `all, national, nrt, trial, nationals, final_nrt, khelo, national_games, international, olympics, world_ch, world_cup, continental, other_intl`. The national field exists only for the first eight.
- **Theme tokens only** in CSS. Both themes (night A, light B) and phone width (375 px) must hold.
- **Never write, move or delete anything in `Results/`.** Never modify schema `public`. Never print `.env` or `webapp/.env`. **Sign-in is switched off locally** (`AUTH_MODE=off`, operator's choice while testing), so leave that line alone.
- **How commands run:**
  - Commands run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
  - Python runs through PowerShell with `& "C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.venv\Scripts\python.exe"`.
  - npm runs through PowerShell as `npm --prefix webapp …`.
  - git runs as plain single commands in Bash, with no `&&`.
- **Commit messages** are a plain sentence in the repo's voice, ending with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the authoring model's name).

## File structure

```
webapp_publisher/facts.py             Match: competition, opponent, opponent_id, opponent_noc, score_for/against, sets, close
webapp_publisher/stats.py             trend, consistency, conversion, match_play, abroad blocks
webapp_publisher/standing.py          new: season_of, build_standings, standing
webapp_publisher/documents/archer.py  matches list; standing per filter block
webapp_publisher/runner.py            builds the standings once and passes them in
tests/test_webapp_facts.py, tests/test_webapp_stats.py, tests/test_webapp_standing.py (new), tests/test_webapp_documents.py
webapp/src/types.ts, webapp/src/lib/format.ts (roundLabel), webapp/tests/format.test.ts
webapp/src/charts/StandingChart.tsx, webapp/src/charts/SeedFinish.tsx (new)
webapp/src/components/MatchPlayCard.tsx, AbroadCard.tsx, MatchesTable.tsx (new)
webapp/src/pages/Archer.tsx, webapp/src/styles/app.css
```

---

### Task 1: Matches know their opponent and their score

**Files:**
- Modify: `webapp_publisher/facts.py`
- Test: `tests/test_webapp_facts.py`

**Interfaces:**
- Produces: `Match` gains these fields, all with defaults and after `arrows`, so every existing positional construction still works:
  - `competition: str = ""`
  - `opponent: str | None = None`
  - `opponent_id: str | None = None`
  - `opponent_noc: str | None = None`
  - `score_for: int | None = None`
  - `score_against: int | None = None`
  - `sets: bool = False`
  - the property `close -> bool | None`
- Also produces the constants `CLOSE_SETS = 2` and `CLOSE_POINTS = 3`.

- [ ] **Step 1: Update the test fixtures and write the failing tests.** In `tests/test_webapp_facts.py`, give `match_row` the new keys:

```python
def match_row(bow, score_for, score_against, won=True):
    return {"aai_id": "AAI-1", "competition_id": 4, "competition": "NRT", "day": DAY, "ctype": "NRT",
            "bow_style": bow, "gender": "Male", "distance_m": 70 if bow == "Recurve" else 50,
            "round": "1/8", "score_for": score_for, "score_against": score_against,
            "opponent": "ARJUN  KUMAR", "opponent_id": "AAI-9",
            "went_to_shoot_off": False, "won": won}
```

Add the new keys to `base` in `test_international_matches_use_the_arrow_table`:
`"competition": "Madrid WC", "match_mode": "Set", "score_for": 6, "score_against": 5, "opponent": "KIM Woojin", "opponent_noc": "KOR", "opponent_id": None`.

Append:

```python
def test_a_national_match_names_its_opponent_and_its_scoring():
    [m] = build_national_matches([match_row("Recurve", 6, 4)])
    assert (m.opponent, m.opponent_id, m.opponent_noc, m.competition) == ("Arjun Kumar", "AAI-9", None, "NRT")
    assert (m.score_for, m.score_against, m.sets, m.close) == (6, 4, True, True)
    [c] = build_national_matches([match_row("Compound", 150, 140)])
    assert (c.sets, c.close) == (False, False)


def test_closeness_is_two_set_points_or_three_arrow_points():
    assert build_national_matches([match_row("Recurve", 7, 3)])[0].close is False
    assert build_national_matches([match_row("Compound", 147, 144)])[0].close is True
    assert build_national_matches([match_row("Compound", None, None)])[0].close is None


def test_an_international_match_knows_the_opponents_nation():
    base = {"aai_id": "AAI-1", "match_id": 1, "competition_id": 7, "competition": "Madrid WC", "day": DAY,
            "level": "World Cup", "bow_style": "Recurve", "gender": "Male", "distance_m": 70,
            "round": "R16", "match_mode": "Set", "score_for": 6, "score_against": 5,
            "opponent": "KIM Woojin", "opponent_noc": "KOR", "opponent_id": None,
            "won": True, "went_to_shoot_off": True, "points": None, "arrows": None}
    [m] = build_international_matches([base])
    assert (m.opponent, m.opponent_noc, m.opponent_id, m.competition) == ("Kim Woojin", "KOR", None, "Madrid WC")
    assert (m.sets, m.close, m.shoot_off) == (True, True, True)
    [t] = build_international_matches([{**base, "match_mode": "Total", "score_for": 145, "score_against": 149}])
    assert (t.sets, t.close) == (False, False)
```

- [ ] **Step 2: Run them and watch them fail.** Run `& "…python.exe" -m pytest -q tests/test_webapp_facts.py`.

- [ ] **Step 3: Implement in `webapp_publisher/facts.py`.**
  - Import `tidy_name` from `webapp_publisher.names`.
  - After `COMPOUND_MATCH_ARROWS`:

```python
#: A match is close within two set points (6-4, 6-5) or three arrow points (147-144):
#: the prototype's calibration in archery_intel/analytics/metrics.py.
CLOSE_SETS = 2
CLOSE_POINTS = 3
```

  - In `Match`, after `arrows`:

```python
    competition: str = ""
    opponent: str | None = None      # tidied name, as the archive holds it
    opponent_id: str | None = None   # their AAI id, which links to their page
    opponent_noc: str | None = None  # their nation, international matches only
    score_for: int | None = None     # set points or an arrow total, as the match was decided
    score_against: int | None = None
    sets: bool = False               # decided on set points (recurve) rather than a total

    @property
    def close(self) -> bool | None:
        """Within CLOSE_SETS set points or CLOSE_POINTS arrow points; None without both scores."""
        if self.score_for is None or self.score_against is None:
            return None
        return abs(self.score_for - self.score_against) <= (CLOSE_SETS if self.sets else CLOSE_POINTS)
```

  - Replace `NATIONAL_MATCHES_SQL` with the following. It adds the competition name and joins the opponent, whose id is always resolved: 0 of 8,250 matches lack one.

```python
NATIONAL_MATCHES_SQL = """
    select a.aai_id, c.competition_id, c.name as competition, c.comp_date as day,
           c.competition_type as ctype, e.bow_style, e.gender, e.distance_m, m.round,
           case when m.athlete1_id = a.athlete_id then m.score_1 else m.score_2 end as score_for,
           case when m.athlete1_id = a.athlete_id then m.score_2 else m.score_1 end as score_against,
           o.aai_id as opponent_id, o.display_name as opponent,
           m.went_to_shoot_off, (m.winner_athlete_id = a.athlete_id) as won
    from elimination_matches m
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a on a.athlete_id in (m.athlete1_id, m.athlete2_id)
    join athletes o on o.athlete_id in (m.athlete1_id, m.athlete2_id) and o.athlete_id <> a.athlete_id
    where m.athlete1_id is not null and m.athlete2_id is not null
      and m.winner_athlete_id is not null and a.aai_id is not null
"""
```

  - Replace `INTERNATIONAL_MATCHES_SQL`, keeping the `arrows` CTE exactly as it is:

```python
    select w.aai_id, m.wa_match_id as match_id, c.wa_competition_id as competition_id,
           c.name as competition, c.start_date as day, c.level, e.bow_style, e.gender,
           e.distance_m, m.round, m.match_mode,
           case when m.athlete_1 = w.wa_athlete_id then m.score_1 else m.score_2 end as score_for,
           case when m.athlete_1 = w.wa_athlete_id then m.score_2 else m.score_1 end as score_against,
           o.name as opponent, o.noc as opponent_noc, o.aai_id as opponent_id,
           (m.winner = w.wa_athlete_id) as won, m.went_to_shoot_off,
           ar.points, ar.arrows
    from wa_elimination_matches m
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w on w.wa_athlete_id in (m.athlete_1, m.athlete_2)
    left join wa_athletes o on o.wa_athlete_id in (m.athlete_1, m.athlete_2)
                            and o.wa_athlete_id <> w.wa_athlete_id
    left join arrows ar on ar.wa_match_id = m.wa_match_id and ar.wa_athlete_id = w.wa_athlete_id
    where w.aai_id is not null and not coalesce(m.is_bye, false)
      and m.irm_1 is null and m.irm_2 is null and m.winner is not null
```

  - In `build_national_matches`, add these to the `Match(...)` call:
    `competition=row["competition"], opponent=tidy_name(row["opponent"]) or None, opponent_id=row["opponent_id"], score_for=row["score_for"], score_against=row["score_against"], sets=not compound`.
  - In `build_international_matches`, add:
    `competition=row["competition"], opponent=tidy_name(row["opponent"]) or None, opponent_id=row["opponent_id"], opponent_noc=row["opponent_noc"], score_for=row["score_for"], score_against=row["score_against"], sets=row["match_mode"] == "Set"`.

- [ ] **Step 4: Run the facts tests, then the full suite.** All must pass.

- [ ] **Step 5: Commit** `facts.py` and the test file, with a full sentence and the trailer.

---

### Task 2: Trend, consistency, conversion, match play and abroad in every filter block

**Files:**
- Modify: `webapp_publisher/stats.py`
- Test: `tests/test_webapp_stats.py`

**Interfaces:**
- Consumes: the new `Match` fields (Task 1), and the existing `Round.rank`, `Round.finish` and `Round.archive`.
- Produces: `headline()` gains five keys:
  - `"trend"`: `{"per_year": float|None, "observed": float, "rounds": int, "months": float}` or None;
  - `"consistency"`: `{"sd": float, "cv": float, "rounds": int}` or None;
  - `"conversion"`: `{"n", "better", "same", "worse", "median_move"}` or None;
  - `"match_play"`: `{"by_round": [{"round", "wins", "losses", "win_pct"}], "close": {"matches", "wins", "losses", "win_pct"}, "opponents": [{"name", "id", "noc", "wins", "losses"}]}` or None;
  - `"abroad"`: `{"events", "median_rank", "best_rank", "best_finish", "matches", "wins", "losses", "win_pct", "nations": [{"noc", "wins", "losses"}]}` or None.

  Constants: `ROUND_ORDER`, `PLACE_MATCHES = "Place matches"`, `LOWER_BRACKET = "Lower bracket"`.

- [ ] **Step 1: Write the failing tests.** In `tests/test_webapp_stats.py`, extend the import with `abroad, consistency, conversion, match_play, trend` and append:

```python
def bout(won, rnd="R16", *, sf=None, sa=None, sets=True, opp=None, opp_id=None, noc=None,
         archive="national", filters=NRT, walkover=False):
    return Match(aai_id="A", archive=archive, competition_id="n:1", day=TODAY, category="RM70",
                 filters=filters, round=rnd, won=won, shoot_off=False, walkover=walkover,
                 points=None, arrows=None, competition="C", opponent=opp, opponent_id=opp_id,
                 opponent_noc=noc, score_for=sf, score_against=sa, sets=sets)


def placed(day, rank, finish, *, archive="national", filters=NRT):
    kind = "n" if archive == "national" else "w"
    return Round(aai_id="A", archive=archive, event_id=f"{kind}:{day}", competition_id=f"{kind}:{day}",
                 competition=f"C {day}", day=date.fromisoformat(day), category="RM70", filters=filters,
                 score=680.0, rounds=1, rank=rank, finish=finish)


SIX = [("2025-01-10", 670.0), ("2025-03-01", 673.0), ("2025-06-12", 678.0),
       ("2025-10-27", 677.0), ("2026-01-25", 688.0), ("2026-05-15", 682.0)]


def test_trend_is_a_theil_sen_rate_from_six_rounds_over_a_year():
    assert trend([rnd(d, s) for d, s in SIX]) == {"per_year": 9.1, "observed": 8.7, "rounds": 6, "months": 16.1}


def test_below_six_rounds_the_trend_is_the_observed_change_only():
    assert trend([rnd(d, s) for d, s in SIX[1:]]) == {"per_year": None, "observed": 6.3, "rounds": 5, "months": 14.5}
    assert trend([rnd(d, s) for d, s in SIX[:3]]) is None


def test_consistency_is_the_spread_of_the_latest_twelve():
    four = [rnd(f"2026-0{i + 1}-10", s) for i, s in enumerate([680.0, 684.0, 676.0, 690.0])]
    assert consistency(four) == {"sd": 6.0, "cv": 0.88, "rounds": 4}
    assert consistency(four[:3]) is None
    scores = [600.0, 680.0, 684.0, 676.0, 690.0, 681.0, 683.0, 679.0, 686.0, 682.0, 677.0, 688.0, 685.0]
    thirteen = [rnd(f"20{25 + i // 12}-{i % 12 + 1:02d}-10", s) for i, s in enumerate(scores)]
    assert consistency(thirteen) == {"sd": 4.3, "cv": 0.63, "rounds": 12}


def test_conversion_counts_finishes_against_seeds():
    rounds = [placed("2026-01-10", 1, 1), placed("2026-02-10", 4, 2), placed("2026-03-10", 2, 5),
              placed("2026-04-10", 8, 8), placed("2026-05-10", 3, None)]
    assert conversion(rounds) == {"n": 4, "better": 1, "same": 2, "worse": 1, "median_move": 0.0}
    assert conversion([placed("2026-05-10", 3, None)]) is None


def test_match_play_by_round_close_matches_and_opponents():
    matches = [bout(True, "R16", sf=6, sa=4, opp="Arjun", opp_id="AAI-9"),
               bout(True, "Quarter", sf=7, sa=1, opp="Arjun", opp_id="AAI-9"),
               bout(False, "Semi", sf=5, sa=6, opp="Tarun", opp_id="AAI-7"),
               bout(True, "R16", sf=6, sa=2, opp="Tarun", opp_id="AAI-7"),
               bout(True, "Final", sf=6, sa=5, opp="Arjun", opp_id="AAI-9"),
               bout(False, "5th-6th", sf=2, sa=6, opp="Neeraj", opp_id="AAI-5"),
               bout(True, "Lower bracket", opp="Neeraj", opp_id="AAI-5"),
               bout(True, "R16", walkover=True, opp="X", opp_id="AAI-1")]
    play = match_play(matches)
    assert play["by_round"] == [
        {"round": "R16", "wins": 2, "losses": 0, "win_pct": None},
        {"round": "Quarter", "wins": 1, "losses": 0, "win_pct": None},
        {"round": "Semi", "wins": 0, "losses": 1, "win_pct": None},
        {"round": "Final", "wins": 1, "losses": 0, "win_pct": None},
        {"round": "Place matches", "wins": 0, "losses": 1, "win_pct": None},
        {"round": "Lower bracket", "wins": 1, "losses": 0, "win_pct": None}]
    assert play["close"] == {"matches": 3, "wins": 2, "losses": 1, "win_pct": None}
    assert play["opponents"] == [
        {"name": "Arjun", "id": "AAI-9", "noc": None, "wins": 3, "losses": 0},
        {"name": "Neeraj", "id": "AAI-5", "noc": None, "wins": 1, "losses": 1},
        {"name": "Tarun", "id": "AAI-7", "noc": None, "wins": 1, "losses": 1}]
    assert match_play([bout(True, walkover=True)]) is None


def test_abroad_summarises_world_events_and_nations():
    rounds = [placed("2025-06-10", 5, 9, archive="international", filters=WC),
              placed("2025-07-10", 12, None, archive="international", filters=WC),
              placed("2025-08-10", 20, 17, archive="international", filters=WC),
              placed("2025-09-10", 1, 1)]
    matches = [bout(True, archive="international", filters=WC, opp="Kim", noc="KOR"),
               bout(False, archive="international", filters=WC, opp="Lee", noc="KOR"),
               bout(False, archive="international", filters=WC, opp="Kim", noc="KOR"),
               bout(True, archive="international", filters=WC, opp="Ellison", noc="USA"),
               bout(True, "Final")]
    assert abroad(rounds, matches) == {
        "events": 3, "median_rank": 12, "best_rank": 5, "best_finish": 9,
        "matches": 4, "wins": 2, "losses": 2, "win_pct": None,
        "nations": [{"noc": "KOR", "wins": 1, "losses": 2}, {"noc": "USA", "wins": 1, "losses": 0}]}
    assert abroad([placed("2025-09-10", 1, 1)], [bout(True, "Final")]) is None


def test_the_headline_block_carries_the_new_numbers():
    block = headline([rnd(d, s) for d, s in SIX], [], [], today=TODAY)
    assert {"trend", "consistency", "conversion", "match_play", "abroad"} <= set(block)
    assert block["trend"]["per_year"] == 9.1 and block["match_play"] is None and block["abroad"] is None
```

- [ ] **Step 2: Run them and watch them fail.** Run `& "…python.exe" -m pytest -q tests/test_webapp_stats.py`.

- [ ] **Step 3: Implement in `webapp_publisher/stats.py`.**
  - Imports: `from collections import defaultdict`, `from itertools import combinations`, and `from statistics import fmean, median, stdev`.
  - After `GAP_YEARS`:

```python
#: A per-year rate needs this many rounds over this many months; below it the observed change stands.
MIN_ROUNDS_FOR_TREND = 6
MIN_MONTHS_FOR_TREND = 12.0
MIN_ROUNDS_FOR_CHANGE = 4
MIN_ROUNDS_FOR_CONSISTENCY = 4
CONSISTENCY_WINDOW = 12
TOP_OPPONENTS = 5
TOP_NATIONS = 10
#: Bracket rounds in the order a draw runs them. Place matches (5th-6th and below) are
#: grouped, and a trial's lower bracket is its own row.
ROUND_ORDER = ("R128", "R64", "R32", "R16", "Quarter", "Semi", "Final", "3rd-4th")
PLACE_MATCHES = "Place matches"
LOWER_BRACKET = "Lower bracket"
```

  - After `gap()`:

```python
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
        if m.opponent_noc:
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
                    for noc, ms in nations[:TOP_NATIONS]],
    }
```

  - In `headline`, take lists first: add `rounds = list(rounds)` and `matches = list(matches)` at the top, before `counted`. Then add these keys to the returned dict, after `"gap"`:
    `"trend": trend(counted), "consistency": consistency(counted), "conversion": conversion(counted), "match_play": match_play(matches), "abroad": abroad(rounds, matches),`.
    The existing `"elimination": elimination(matches)` keeps working on the list.

- [ ] **Step 4: Run the stats tests, then the full suite.** All must pass.

- [ ] **Step 5: Commit** `stats.py` and the test file.

---

### Task 3: Where they stand, and the matches list in the document

**Files:**
- Create: `webapp_publisher/standing.py`, `tests/test_webapp_standing.py`
- Modify: `webapp_publisher/documents/archer.py`, `webapp_publisher/runner.py`, `tests/test_webapp_documents.py`

**Interfaces:**
- Produces:
  - `season_of(day) -> str`, `build_standings(rounds) -> Standings`, `standing(standings, aai_id, category, value) -> dict | None`, and `NATIONAL_FILTERS`;
  - `build_archer_document(..., standings: Standings | None = None)`;
  - every filter block gains `"standing"`: `{"seasons": [{"season", "best", "rank", "of"}], "bins": [{"lo", "n"}], "bin": 10, "mine": int}` or None;
  - every category gains `"matches"`: a list of match rows, newest first.

- [ ] **Step 1: Write the failing tests.** Create `tests/test_webapp_standing.py`:

```python
"""Where an archer stands in a season's national field."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import Round
from webapp_publisher.standing import build_standings, season_of, standing

NRT = ("all", "national", "nrt")


def nat(aai, day, score, *, filters=NRT, archive="national", **kw):
    kind = "n" if archive == "national" else "w"
    return Round(aai_id=aai, archive=archive, event_id=f"{kind}:{aai}{day}", competition_id=f"{kind}:{day}",
                 competition="C", day=date.fromisoformat(day), category="RM70", filters=filters,
                 score=score, rounds=1, rank=None, **kw)


def test_the_season_runs_april_to_march():
    assert season_of(date(2025, 7, 23)) == "2025-26"
    assert season_of(date(2026, 3, 31)) == "2025-26"
    assert season_of(date(2026, 4, 1)) == "2026-27"


ROUNDS = [nat("A", "2025-06-01", 680.0), nat("A", "2025-09-01", 690.0), nat("B", "2025-07-01", 685.0),
          nat("C", "2025-08-01", 700.0), nat("D", "2025-10-01", 640.0),
          nat("A", "2024-06-01", 670.0), nat("B", "2024-07-01", 675.0),
          nat("A", "2025-11-01", 710.0, archive="international", filters=("all", "international")),
          nat("E", "2025-11-01", 350.0, below_floor=True)]


def test_a_season_best_is_ranked_in_its_field_newest_season_first():
    block = standing(build_standings(ROUNDS), "A", "RM70", "nrt")
    assert block["seasons"] == [{"season": "2025-26", "best": 690.0, "rank": 2, "of": 4},
                                {"season": "2024-25", "best": 670.0, "rank": 2, "of": 2}]
    assert block["bins"] == [{"lo": 640, "n": 1}, {"lo": 650, "n": 0}, {"lo": 660, "n": 0},
                             {"lo": 670, "n": 0}, {"lo": 680, "n": 1}, {"lo": 690, "n": 1},
                             {"lo": 700, "n": 1}]
    assert block["bin"] == 10 and block["mine"] == 690


def test_international_and_below_floor_results_are_not_in_the_field():
    s = build_standings(ROUNDS)
    assert standing(s, "A", "RM70", "all")["seasons"][0] == {"season": "2025-26", "best": 690.0, "rank": 2, "of": 4}
    assert standing(s, "E", "RM70", "nrt") is None
    assert standing(s, "A", "RM70", "trial") is None
```

In `tests/test_webapp_documents.py`:
- add `from webapp_publisher.standing import build_standings`. `Match` and `date` are already imported;
- leave the existing result-row key-set test as it is, since result rows don't change;
- append:

```python
def test_every_category_lists_its_matches_newest_first_and_a_standing_per_filter():
    early = Match("AAI-2416", "national", "n:1", date(2026, 1, 25), "RM70", ("all", "national", "nrt"),
                  "R16", True, False, False, None, None, competition="NRT 2", opponent="Arjun",
                  opponent_id="AAI-9", score_for=6, score_against=4, sets=True)
    late = Match("AAI-2416", "national", "n:2", date(2026, 5, 15), "RM70", ("all", "national", "nrt"),
                 "Final", True, False, False, None, None, competition="Trial", opponent="Tarun",
                 opponent_id="AAI-7", score_for=6, score_against=5, sets=True)
    rounds = [rnd("2026-05-15", 682.0), rnd("2026-01-25", 688.0)]
    doc = build(rounds=rounds, matches=[early, late], standings=build_standings(rounds))
    rm = doc["categories"][0]
    assert [m["competition"] for m in rm["matches"]] == ["Trial", "NRT 2"]
    assert set(rm["matches"][0]) == {"day", "competition", "competition_id", "archive", "filters", "round",
                                     "opponent", "opponent_id", "opponent_noc", "score_for", "score_against",
                                     "sets", "won", "shoot_off", "walkover"}
    assert rm["stats"]["nrt"]["standing"]["seasons"][0]["rank"] == 1
    assert build()["categories"][0]["stats"]["all"]["standing"] is None
```

- [ ] **Step 2: Run them and watch them fail.**

- [ ] **Step 3: Implement.** Create `webapp_publisher/standing.py`:

```python
"""Where an archer stands in a season's national field, for every national filter value.

The field for a category, season and filter value is every archer with a counted
national score there, each placed by their season's best. The archery season runs
1 April to 31 March. Archers without an AAI id (43 in the 2026-09 archive) have no
facts, so they are not in the field.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Iterable

from webapp_publisher.facts import Round

#: The filter values a national field exists for.
NATIONAL_FILTERS = ("all", "national", "nrt", "trial", "nationals", "final_nrt", "khelo", "national_games")
#: Histogram band, in points.
BIN = 10

Key = tuple[str, str, str]     # (category, season, filter value)


def season_of(day: date) -> str:
    """The archery season: 23 July 2025 is in 2025-26, and so is 31 March 2026."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


@dataclass(slots=True)
class Standings:
    bests: dict[Key, dict[str, float]]            # each archer's season best
    ordered: dict[Key, list[float]]               # every season best, ascending
    bins: dict[Key, list[dict]]                   # the field as a histogram
    seasons: dict[tuple[str, str, str], list[str]]  # (aai id, category, value) -> seasons, newest first


def _bins(ascending: list[float]) -> list[dict]:
    lo = int(ascending[0] // BIN * BIN)
    hi = int(ascending[-1] // BIN * BIN)
    return [{"lo": b, "n": bisect_left(ascending, b + BIN) - bisect_left(ascending, b)}
            for b in range(lo, hi + BIN, BIN)]


def build_standings(rounds: Iterable[Round]) -> Standings:
    bests: dict[Key, dict[str, float]] = defaultdict(dict)
    for r in rounds:
        if r.archive != "national" or not r.counts:
            continue
        season = season_of(r.day)
        for value in r.filters:
            cell = bests[(r.category, season, value)]
            if r.score > cell.get(r.aai_id, float("-inf")):
                cell[r.aai_id] = r.score
    seasons: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for (category, season, value), cell in bests.items():
        for aai_id in cell:
            seasons[(aai_id, category, value)].add(season)
    ordered = {key: sorted(cell.values()) for key, cell in bests.items()}
    return Standings(bests=dict(bests), ordered=ordered,
                     bins={key: _bins(values) for key, values in ordered.items()},
                     seasons={key: sorted(s, reverse=True) for key, s in seasons.items()})


def standing(s: Standings, aai_id: str, category: str, value: str) -> dict | None:
    """Their season best, rank and field size for every season, newest first, plus the
    latest season's histogram and the band their best falls in. Tied archers share a rank."""
    seasons = s.seasons.get((aai_id, category, value))
    if not seasons:
        return None
    rows = []
    for season in seasons:
        key = (category, season, value)
        mine = s.bests[key][aai_id]
        ordered = s.ordered[key]
        rows.append({"season": season, "best": round(mine, 1),
                     "rank": 1 + len(ordered) - bisect_right(ordered, mine), "of": len(ordered)})
    latest = (category, seasons[0], value)
    return {"seasons": rows, "bins": s.bins[latest], "bin": BIN,
            "mine": int(s.bests[latest][aai_id] // BIN * BIN)}
```

In `webapp_publisher/documents/archer.py`:
- Import `NATIONAL_FILTERS, Standings, standing` from `webapp_publisher.standing`.
- Add, after `result_row`:

```python
#: Where a round sits in a draw, so a competition's matches list its latest round first.
ROUND_POSITION = {"Lower bracket": 0, "R128": 1, "R64": 2, "R32": 3, "R16": 4, "Quarter": 5,
                  "Semi": 7, "3rd-4th": 8, "Final": 9}


def match_row(m: Match) -> dict:
    return {
        "day": m.day.isoformat(), "competition": m.competition, "competition_id": m.competition_id,
        "archive": m.archive, "filters": list(m.filters), "round": m.round,
        "opponent": m.opponent, "opponent_id": m.opponent_id, "opponent_noc": m.opponent_noc,
        "score_for": m.score_for, "score_against": m.score_against, "sets": m.sets,
        "won": m.won, "shoot_off": m.shoot_off, "walkover": m.walkover,
    }


def _match_order(m: Match) -> tuple:
    return (m.day, m.competition_id, ROUND_POSITION.get(m.round, 6))
```

- `build_archer_document` gains the keyword `standings: Standings | None = None`. In the category loop, compute `stats = by_filter(...)` into a variable, then:

```python
        for value, block in stats.items():
            block["standing"] = (standing(standings, person.aai_id, key, value)
                                 if standings is not None and value in NATIONAL_FILTERS else None)
```

  Use `"stats": stats` in the category dict, and add
  `"matches": [match_row(m) for m in sorted(own_matches, key=_match_order, reverse=True)]` after `"results"`.

In `webapp_publisher/runner.py`, in `build_documents`:
- import `build_standings` from `webapp_publisher.standing`;
- after the facts are grouped, add `standings = build_standings(facts.rounds)`;
- pass `standings=standings` to `build_archer_document`.

- [ ] **Step 4: Run all the tests.** Run the new and changed test files, then the full suite. All must pass.

- [ ] **Step 5: Publish locally and check it.**
  1. Run `& "…python.exe" -m webapp_publisher --dry-run`. Expect no REFUSED block and `unrated: 0`. Put the notes in the report, including the `bytes` figure if the notes carry it.
  2. Run `& "…python.exe" -m webapp_publisher`.
  3. With a scratch script (session scratchpad, never committed), read Dhiraj's document (`AAI-2416`) and report:
     - RM70 `all`: `trend`, `consistency`, `conversion`, `match_play.close`, the first three `by_round` rows, the top 3 `opponents`, `abroad` without the full `nations` list, and the first `standing.seasons` row;
     - how many matches the RM70 category lists;
     - the total size of all archer documents (`sum(length(doc::text))`) now, next to the size before this publish (read it first).

- [ ] **Step 6: Commit** `standing.py`, `documents/archer.py`, `runner.py` and the test files.

---

### Task 4: Trend and Consistency tiles, Where they stand, Qualification → finish

**Files:**
- Modify: `webapp/src/types.ts`, `webapp/src/lib/format.ts`, `webapp/tests/format.test.ts`, `webapp/src/pages/Archer.tsx`, `webapp/src/styles/app.css`
- Create: `webapp/src/charts/StandingChart.tsx`, `webapp/src/charts/SeedFinish.tsx`

**Interfaces:**
- Consumes the document shape from Tasks 2 and 3.
- Produces `roundLabel(round)`, which Task 5 also uses.

- [ ] **Step 1: Write the failing test.** In `webapp/tests/format.test.ts`, import `roundLabel` and add:

```ts
  it("names bracket rounds the way staff say them", () => {
    expect(roundLabel("Quarter")).toBe("Quarter-final");
    expect(roundLabel("3rd-4th")).toBe("Bronze match");
    expect(roundLabel("5th-6th")).toBe("5th-6th");
    expect(roundLabel("Place matches")).toBe("Place matches");
  });
```

- [ ] **Step 2: Run it and watch it fail.** Run `npm --prefix webapp test`.

- [ ] **Step 3: Implement.**

`webapp/src/lib/format.ts`, at the end:

```ts
const ROUND_LABELS: Record<string, string> = {
  R128: "Round of 128", R64: "Round of 64", R32: "Round of 32", R16: "Round of 16",
  Quarter: "Quarter-final", Semi: "Semi-final", Final: "Final", "3rd-4th": "Bronze match",
};

/** A bracket round as staff say it; place matches and the lower bracket keep their own names. */
export function roundLabel(round: string): string {
  return ROUND_LABELS[round] ?? round;
}
```

`webapp/src/types.ts`: add the following, and extend `Stats` with
`trend: Trend | null; consistency: Consistency | null; conversion: Conversion | null; match_play: MatchPlay | null; abroad: Abroad | null; standing: Standing | null;`
and `ArcherCategory` with `matches: MatchRow[];`.

```ts
export interface Trend { per_year: number | null; observed: number; rounds: number; months: number }
export interface Consistency { sd: number; cv: number; rounds: number }
export interface Conversion { n: number; better: number; same: number; worse: number; median_move: number }
export interface RoundRecord { round: string; wins: number; losses: number; win_pct: number | null }
export interface Opponent { name: string; id: string | null; noc: string | null; wins: number; losses: number }
export interface MatchPlay {
  by_round: RoundRecord[];
  close: { matches: number; wins: number; losses: number; win_pct: number | null };
  opponents: Opponent[];
}
export interface Abroad {
  events: number; median_rank: number | null; best_rank: number | null; best_finish: number | null;
  matches: number; wins: number; losses: number; win_pct: number | null;
  nations: { noc: string; wins: number; losses: number }[];
}
export interface SeasonStanding { season: string; best: number; rank: number; of: number }
export interface Standing { seasons: SeasonStanding[]; bins: { lo: number; n: number }[]; bin: number; mine: number }
export interface MatchRow {
  day: string; competition: string; competition_id: string; archive: "national" | "international";
  filters: string[]; round: string; opponent: string | null; opponent_id: string | null;
  opponent_noc: string | null; score_for: number | null; score_against: number | null;
  sets: boolean; won: boolean; shoot_off: boolean; walkover: boolean;
}
```

`webapp/src/charts/StandingChart.tsx` (new):

```tsx
import { scaleBand, scaleLinear } from "d3-scale";
import { fmtScore, ordinal } from "../lib/format";
import type { Standing } from "../types";

const W = 460;
const H = 200;
const M = { l: 30, r: 8, t: 10, b: 26 };

/** The latest season's national field: how many archers' season bests fell in each 10-point band. */
export function StandingChart({ standing }: { standing: Standing }) {
  const latest = standing.seasons[0];
  const x = scaleBand<number>().domain(standing.bins.map((b) => b.lo)).range([M.l, W - M.r]).padding(0.15);
  // Axis extent and label spacing only: layout, not a statistic shown to anyone.
  const y = scaleLinear().domain([0, Math.max(1, ...standing.bins.map((b) => b.n))]).nice().range([H - M.b, M.t]);
  const every = Math.max(1, Math.ceil(standing.bins.length / 7));
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`${latest.season} national field: ${ordinal(latest.rank)} of ${latest.of}, season best ${fmtScore(latest.best)}`}>
      {y.ticks(4).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 6} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {standing.bins.map((b, i) => (
        <g key={b.lo}>
          <rect className={b.lo === standing.mine ? "sb me" : "sb"} x={x(b.lo) ?? 0} width={x.bandwidth()}
            y={y(b.n)} height={H - M.b - y(b.n)}>
            <title>{`Season bests from ${b.lo}: ${b.n} archer${b.n === 1 ? "" : "s"}`}</title>
          </rect>
          {i % every === 0 && (
            <text className="ax" x={(x(b.lo) ?? 0) + x.bandwidth() / 2} y={H - 8} textAnchor="middle">{b.lo}</text>
          )}
        </g>
      ))}
    </svg>
  );
}
```

`webapp/src/charts/SeedFinish.tsx` (new):

```tsx
import { scaleLog } from "d3-scale";
import { useEffect, useState } from "react";
import { fmtDate, ordinal } from "../lib/format";
import type { ResultRow } from "../types";

const W = 460;
const H = 300;
const M = { l: 44, r: 12, t: 12, b: 34 };
const TICKS = [1, 2, 4, 8, 16, 32, 64, 128];
const OFFSETS = [[0, 0], [6, 0], [-6, 0], [0, 6], [0, -6], [6, 6], [-6, -6], [6, -6], [-6, 6]];

/** Each competition's qualifying rank against where they finished; above the diagonal they beat their seed. */
export function SeedFinish({ results, filter }: { results: ResultRow[]; filter: string }) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results]);
  const points = results.filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor
    && !r.single_distance && r.rank != null && r.finish != null);
  if (points.length === 0) return <p className="empty">No competition with both a qualifying rank and a finish for this filter.</p>;

  // Axis extents and point offsets only: layout, not a statistic shown to anyone.
  const most = Math.max(8, ...points.flatMap((p) => [p.rank as number, p.finish as number])) * 1.2;
  const x = scaleLog().domain([0.8, most]).range([M.l, W - M.r]);
  const y = scaleLog().domain([0.8, most]).range([M.t, H - M.b]);
  const seen = new Map<string, number>();
  const placed = points.map((p) => {
    const k = `${p.rank}:${p.finish}`;
    const n = seen.get(k) ?? 0;
    seen.set(k, n + 1);
    const [dx, dy] = OFFSETS[n % OFFSETS.length];
    return { p, cx: x(p.rank as number) + dx, cy: y(p.finish as number) + dy };
  });
  const shown = active !== null && active < placed.length ? placed[active] : null;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Qualifying rank against finish: ${points.length} competitions`}>
      {TICKS.filter((t) => t <= most).map((t) => (
        <g key={t}>
          <line className="gl" x1={x(t)} x2={x(t)} y1={M.t} y2={H - M.b} />
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} />
          <text className="ax" x={x(t)} y={H - M.b + 16} textAnchor="middle">Q{t}</text>
          <text className="ax" x={M.l - 6} y={y(t) + 4} textAnchor="end">{ordinal(t)}</text>
        </g>
      ))}
      <line className="diag" x1={x(0.8)} y1={y(0.8)} x2={x(most)} y2={y(most)} />
      <text className="ax" x={W - M.r - 4} y={M.t + 12} textAnchor="end">Finished above their seed</text>
      <text className="ax" x={M.l + 6} y={H - M.b - 8}>Finished below it</text>
      {placed.map(({ p, cx, cy }, i) => {
        const label = `${p.competition}, ${fmtDate(p.day)}: qualified ${ordinal(p.rank as number)}, finished ${ordinal(p.finish as number)}`;
        const cls = (p.finish as number) < (p.rank as number) ? "sf-up" : p.finish === p.rank ? "sf-same" : "sf-down";
        return (
          <circle key={`${p.competition_id}:${p.day}:${i}`} className={cls} cx={cx} cy={cy} r={4.4} tabIndex={0}
            aria-label={label} onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {shown && (() => {
        const tipW = 250;
        const tipH = 46;
        const tipX = Math.min(Math.max(shown.cx - tipW / 2, M.l), W - M.r - tipW);
        const over = shown.cy - 10 - tipH;
        const tipY = over < M.t ? shown.cy + 10 : over;
        const p = shown.p;
        const name = p.competition.length > 28 ? `${p.competition.slice(0, 28)}…` : p.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>Q{p.rank} → {ordinal(p.finish as number)}{p.medal ? ` · ${p.medal}` : ""}</text>
            <text x={tipX + 10} y={tipY + 34}>{fmtDate(p.day)} · {name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
```

`webapp/src/pages/Archer.tsx`:
- Import `StandingChart`, `SeedFinish` and `ordinal`.
- After `const g = …`, add `const t = stats?.trend ?? null;`, `const cons = stats?.consistency ?? null;` and `const conv = stats?.conversion ?? null;`.
- Tiles, in this order (five columns): Best · 12 months, Best ever, Recent average, **Trend**, **Consistency**, Qual. arrow avg, Gap to leader, vs top 8, Elimination, Round robin. The two new tiles:

```tsx
        <StatTile label="Trend" value={t ? fmtGap(t.per_year ?? t.observed) : DASH}
          unit={t && t.per_year !== null ? "/yr" : undefined}
          sub={!t ? "needs 4 rounds" : t.per_year !== null
            ? `points a year · ${t.rounds} rounds over ${fmtScore(t.months)} months`
            : "change seen, first 3 rounds to last 3"} />
        <StatTile label="Consistency" value={cons ? `±${fmtScore(cons.sd)}` : DASH}
          sub={cons ? `points · latest ${cons.rounds} rounds · ${fmtScore(cons.cv)}% of the mean` : "needs 4 rounds"} />
```

- After the existing score-history/arrow `row2` section, add:

```tsx
      <section className="row2 even">
        <div className="card">
          <h3>Where they stand</h3>
          <p className="sub">Their season's best against every archer's season best in the national field</p>
          {stats?.standing ? (
            <>
              <p className="standing-line">
                <b>{ordinal(stats.standing.seasons[0].rank)}</b> of {stats.standing.seasons[0].of} in {stats.standing.seasons[0].season}
                {" · "}season best {fmtScore(stats.standing.seasons[0].best)}
              </p>
              <StandingChart standing={stats.standing} />
              {stats.standing.seasons.length > 1 && (
                <table className="mini">
                  <tbody>
                    {stats.standing.seasons.map((s) => (
                      <tr key={s.season}><td>{s.season}</td><td className="n">{fmtScore(s.best)}</td><td className="n">{ordinal(s.rank)} of {s.of}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          ) : <p className="empty">No national result for this filter.</p>}
        </div>
        <div className="card">
          <h3>Qualification → finish</h3>
          <p className="sub">{conv
            ? `Finished above their seed in ${conv.better} of ${conv.n}, level in ${conv.same} · median ${fmtGap(conv.median_move)} places`
            : "Where they qualified against where they finished"}</p>
          <SeedFinish results={category.results} filter={filter} />
        </div>
      </section>
```

`webapp/src/styles/app.css`:
- `.kpis`: `repeat(4, 1fr)` → `repeat(5, 1fr)`. The 980 px rule keeps 2.
- Add near `.row2`: `.row2.even { grid-template-columns: 1fr 1fr; }`. Also add inside the `@media (max-width: 980px)` block: `.row2.even { grid-template-columns: 1fr; }`. It is needed there because `.row2.even` outranks `.row2`.
- After the chart marks:

```css
.sb { fill: var(--track); }
.sb.me { fill: var(--series); }
.diag { stroke: var(--world); stroke-dasharray: 4 4; }
.sf-up { fill: var(--series); }
.sf-same { fill: var(--ink2); }
.sf-down { fill: var(--card); stroke: var(--ink2); stroke-width: 1.6; }
.standing-line { margin: 0 0 6px; font-size: 14px; }
.standing-line b { font-family: var(--num); font-size: 22px; }
table.mini { width: auto; margin-top: 8px; }
table.mini td, table.mini th { padding: 4px 14px 4px 0; border-bottom: 0; }
```

- [ ] **Step 4: Run the gates.** `npm --prefix webapp run typecheck`, `npm --prefix webapp test` and `npm --prefix webapp run build` must all be clean.

- [ ] **Step 5: Commit** `webapp/src` and `webapp/tests/format.test.ts`.

---

### Task 5: Match play, Abroad and the Matches table

**Files:**
- Create: `webapp/src/components/MatchPlayCard.tsx`, `webapp/src/components/AbroadCard.tsx`, `webapp/src/components/MatchesTable.tsx`
- Modify: `webapp/src/pages/Archer.tsx`, `webapp/src/styles/app.css`

**Interfaces:**
- Consumes `roundLabel` (Task 4), the types (Task 4), and the `match_play`, `abroad` and `elimination` blocks and `category.matches`.

- [ ] **Step 1: Implement.** No new unit tests: these are presentation components, and the gates plus the controller's walk test them, as in Plan 1 R2.

`webapp/src/components/MatchPlayCard.tsx`:

```tsx
import { Link } from "react-router";
import { fmtPct, roundLabel } from "../lib/format";
import type { Elimination, MatchPlay } from "../types";

/** Won and lost by round, close matches, shoot-offs, and the opponents met most often. */
export function MatchPlayCard({ play, elimination, cat }: { play: MatchPlay | null; elimination: Elimination | null; cat: string }) {
  if (!play) return <p className="empty">No matches shot for this filter.</p>;
  return (
    <>
      <div className="rounds">
        {play.by_round.map((r) => (
          <div className="rr" key={r.round}>
            <span>{roundLabel(r.round)}</span>
            <span className="rbar" role="img" aria-label={`${r.wins} won, ${r.losses} lost`}>
              <i className="w" style={{ flexGrow: r.wins }} />
              <i className="l" style={{ flexGrow: r.losses }} />
            </span>
            <span className="rv">{r.wins}–{r.losses}{r.win_pct !== null ? ` · ${fmtPct(r.win_pct)}%` : ""}</span>
          </div>
        ))}
      </div>
      <div className="mp-facts">
        <span><b>{play.close.wins}–{play.close.losses}</b> in close matches{play.close.win_pct !== null ? ` · ${fmtPct(play.close.win_pct)}%` : ""}</span>
        {elimination && elimination.shoot_offs > 0 && (
          <span><b>{elimination.shoot_off_wins}/{elimination.shoot_offs}</b> shoot-offs won</span>
        )}
      </div>
      {play.opponents.length > 0 && (
        <>
          <h4 className="mini-h">Met most often</h4>
          <table className="mini">
            <tbody>
              {play.opponents.map((o) => (
                <tr key={o.id ?? o.name}>
                  <td>{o.id ? <Link to={`/archer/${o.id}?cat=${cat}`}>{o.name}</Link> : o.name}
                    {o.noc && <span className="noc">{o.noc}</span>}</td>
                  <td className="n">{o.wins}–{o.losses}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </>
  );
}
```

`webapp/src/components/AbroadCard.tsx`:

```tsx
import { DASH, fmtPct, fmtScore, ordinal } from "../lib/format";
import type { Abroad } from "../types";

/** World events: how many, where they qualified and finished, and the record against each nation. */
export function AbroadCard({ abroad }: { abroad: Abroad | null }) {
  if (!abroad) return <p className="empty">No international results for this filter.</p>;
  return (
    <>
      <div className="facts3">
        <div><strong>{abroad.events}</strong><span>world event{abroad.events === 1 ? "" : "s"}</span></div>
        <div>
          <strong>{abroad.median_rank === null ? DASH : `Q${fmtScore(abroad.median_rank)}`}</strong>
          <span>median qualifying rank{abroad.best_rank !== null ? ` · best Q${abroad.best_rank}` : ""}</span>
        </div>
        <div><strong>{abroad.best_finish === null ? DASH : ordinal(abroad.best_finish)}</strong><span>best finish</span></div>
      </div>
      <p className="sub">{abroad.wins}–{abroad.losses} in matches abroad{abroad.win_pct !== null ? ` · ${fmtPct(abroad.win_pct)}%` : ""}</p>
      {abroad.nations.length > 0 && (
        <table className="mini">
          <thead><tr><th>Against</th><th className="n">Won</th><th className="n">Lost</th></tr></thead>
          <tbody>
            {abroad.nations.map((n) => (
              <tr key={n.noc}><td>{n.noc}</td><td className="n">{n.wins}</td><td className="n">{n.losses}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
```

`webapp/src/components/MatchesTable.tsx`:

```tsx
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { DASH, fmtDate, roundLabel } from "../lib/format";
import type { MatchRow } from "../types";

const FIRST = 20;

/** Every match in the filter, newest first; the latest 20 until asked for all. */
export function MatchesTable({ matches, filter, cat }: { matches: MatchRow[]; filter: string; cat: string }) {
  const [all, setAll] = useState(false);
  useEffect(() => { setAll(false); }, [filter, matches]);
  const rows = matches.filter((m) => m.filters.includes(filter));
  if (rows.length === 0) return <p className="empty">No matches for this filter.</p>;
  const shown = all ? rows : rows.slice(0, FIRST);
  return (
    <>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Competition</th><th>Round</th><th>Opponent</th><th className="n">Score</th><th>Result</th></tr></thead>
          <tbody>
            {shown.map((m, i) => (
              <tr key={`${m.competition_id}:${m.round}:${i}`}>
                <td>
                  <div className="cn">{m.competition}</div>
                  <div className="dt">{fmtDate(m.day)} · {m.archive === "national" ? "National" : "International"}</div>
                </td>
                <td>{roundLabel(m.round)}</td>
                <td>
                  {m.opponent_id ? <Link to={`/archer/${m.opponent_id}?cat=${cat}`}>{m.opponent ?? m.opponent_id}</Link> : (m.opponent ?? DASH)}
                  {m.opponent_noc && <span className="noc">{m.opponent_noc}</span>}
                </td>
                <td className="n">
                  {m.score_for !== null && m.score_against !== null ? `${m.score_for}–${m.score_against}` : DASH}
                  {m.shoot_off && <span className="calc" title="Decided by a shoot-off">SO</span>}
                </td>
                <td>{m.walkover ? <span className="muted">Walkover</span> : m.won ? <b>Won</b> : "Lost"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > FIRST && (
        <button type="button" className="link" onClick={() => setAll(!all)}>
          {all ? `Show the latest ${FIRST}` : `Show all ${rows.length} matches`}
        </button>
      )}
    </>
  );
}
```

`webapp/src/pages/Archer.tsx`:
- Import the three components.
- After the Task 4 `row2 even` section, add:

```tsx
      <section className="row2 even">
        <div className="card">
          <h3>Match play</h3>
          <p className="sub">Won and lost by round · close means within two set points or three arrow points</p>
          <MatchPlayCard play={stats?.match_play ?? null} elimination={e} cat={category.key} />
        </div>
        <div className="card">
          <h3>Abroad</h3>
          <p className="sub">World Archery events: qualifying, finishes and the record against each nation</p>
          <AbroadCard abroad={stats?.abroad ?? null} />
        </div>
      </section>
```

- After the Results section, add:

```tsx
      <section className="row1">
        <div className="card">
          <h3>Matches</h3>
          <p className="sub">Every elimination match, newest first · byes are not matches</p>
          <MatchesTable matches={category.matches} filter={filter} cat={category.key} />
        </div>
      </section>
```

`webapp/src/styles/app.css`:

```css
.rounds { display: grid; gap: 8px; }
.rr { display: grid; grid-template-columns: 110px 1fr 96px; gap: 10px; align-items: center; font-size: 13px; }
.rbar { display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: var(--track); }
.rbar .w { background: var(--series); }
.rbar .l { background: var(--ink2); opacity: .35; }
.rv { text-align: right; font-variant-numeric: tabular-nums; }
.mp-facts { display: flex; gap: 18px; flex-wrap: wrap; margin: 12px 0; font-size: 13px; color: var(--ink2); }
.mp-facts b { color: var(--card-ink); font-family: var(--num); font-size: 18px; }
.mini-h { font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: var(--ink2); margin: 10px 0 4px; }
.facts3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 10px; }
.facts3 strong { display: block; font-family: var(--num); font-size: 28px; line-height: 1.05; }
.facts3 span { font-size: 12px; color: var(--ink2); }
.noc { font-size: 11px; font-weight: 700; letter-spacing: .06em; color: var(--ink2); margin-left: 6px; }
.card a { color: var(--card-ink); text-decoration-color: var(--ink2); text-underline-offset: 2px; }
```

- [ ] **Step 2: Run the gates.** `npm --prefix webapp run typecheck`, `npm --prefix webapp test` and `npm --prefix webapp run build` must all be clean.

- [ ] **Step 3: Commit** `webapp/src`.

---

### Task 6 (controller): browser check

Use the running `netlify dev` at http://localhost:8888, with sign-in switched off.

1. Dhiraj, `/archer/AAI-2416?cat=RM70`: check the new parts against the Task 3 report:
   - the ten tiles, with Trend and Consistency;
   - Where they stand (headline line, histogram with his band highlighted, the season table);
   - Qualification → finish (points either side of the diagonal, tooltip, summary);
   - Match play (bars by round, close matches, shoot-offs, most-met opponents with links);
   - Abroad (events, median Q rank, best finish, nations);
   - the Matches table (20 rows, then "Show all"; opponent links open their page in RM70).
2. Filters:
   - "All national" empties Abroad and keeps Where they stand;
   - "World Cup" shows "No national result" in Where they stand and fills Abroad;
   - "Selection Trial" shows the lower bracket in Match play.
3. A second archer with few results, such as a single-result archer: every card shows its empty state or its "needs" text, and none breaks.
4. Both themes, at 1440 px and 375 px. The tiles are 5×2 on desktop and 2 across on a phone. The cards stack on a phone. No horizontal page scroll.
