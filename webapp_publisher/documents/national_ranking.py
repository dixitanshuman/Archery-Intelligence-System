"""The national-ranking page's data: who placed where in every event the AAI ranking rule counts.

The Archery Association of India's rule (indianarchery.org/rules, point 3) gives an archer, for each
competition, ``base points of its group x percentage for the final position x period multiplier``, and
ranks each bow and gender on the sum of the best four. A new edition is out on the first Monday of every
month.

This module settles only the part that needs the archive: each counted event's group, its last day, and the
final position of everyone who entered matchplay. The browser adds the points up for whichever edition is
asked for (webapp/src/lib/nationalRanking.ts), so one document serves every month, the archer pages and the
squad page. The rule's own numbers travel in the document, so neither side restates them.

Positions 5 to 8 are where the archive runs short: a national championship prints no matches between
quarter-final losers. The rule splits them on the arrow average of the match they lost, which a compound
match total gives exactly and a recurve set score does not. Recurve quarter-final losers are therefore put
in order of set points, then a loss by shoot-off, then qualification rank, and the event is marked
``estimated``. It can move one archer by at most 7.5% of the event's base points.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from database.connection import fetch_all
from webapp_publisher.names import tidy_name

#: Base points of each competition group, and the share of them each position earns.
BASE_POINTS = {1: 100, 2: 80, 3: 60, 4: 40, 5: 20}
#: Positions 1 to 8, then those who lost in the 1/8, 1/16 and 1/32 rounds.
POSITION_PCT = (100, 85, 70, 60, 50, 47.5, 45, 42.5, 35, 20, 10)
#: (months since the last day, multiplier): full value for a year, then down to nothing at two years.
PERIODS = ((12, 1.0), (16, 0.75), (20, 0.5), (24, 0.25))
BEST_OF = 4
#: The AAI's own published list started afresh with this season: it counts nothing held earlier.
AAI_SINCE = date(2026, 7, 1)

#: Last days the archive does not hold: these result PDFs' names are cut off before the date.
ENDED = {("46th NTPC Senior Recurve", 2026): date(2026, 11, 18)}

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_LAST_DAY = re.compile(r"to\s*(\d{1,2})\s*(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS) + r")[a-z]*", re.IGNORECASE)

COMPETITIONS_SQL = """
    select e.event_id, e.bow_style::text as bow, e.gender::text as gender, e.age_level as level,
           c.competition_id, c.name, c.competition_type as ctype, c.comp_date, c.date_to, sd.filename
    from events e
    join competitions c using (competition_id)
    left join source_documents sd on sd.source_document_id = c.source_document_id
    where c.scope = 'national' and c.competition_type is distinct from 'Selection Trial'
"""

#: The archive's id for an archer: the AAI id, or ``?`` and the row number for a name not yet matched to one.
_ID = "coalesce(a.aai_id, '?' || a.athlete_id)"

#: One row per archer per match. A side nobody is named on is a bye or a no-show, which the archer still won.
MATCHES_SQL = f"""
    select m.event_id, {_ID} as aai_id, m.round,
           case when m.athlete1_id = a.athlete_id then m.score_1 else m.score_2 end as score_for,
           m.went_to_shoot_off as shoot_off, (m.winner_athlete_id = a.athlete_id) as won
    from elimination_matches m
    join athletes a on a.athlete_id in (m.athlete1_id, m.athlete2_id)
    order by m.match_id
"""

#: Everyone who shot, with the final position the results print (``final_ranks``) and their qualification rank.
#: ``qualification_results.final_rank`` is the latter, despite its name.
ENTRIES_SQL = f"""
    with placed as (select event_id, athlete_id, min(position) as position from final_ranks group by 1, 2),
         seeded as (select event_id, athlete_id, min(coalesce(final_rank, printed_rank, computed_rank)) as seed
                    from qualification_results group by 1, 2)
    select event_id, {_ID} as aai_id, placed.position as final_rank, seeded.seed
    from placed full join seeded using (event_id, athlete_id)
    join athletes a using (athlete_id)
"""

NAMES_SQL = f"select {_ID} as aai_id, a.display_name, a.state_association from athletes a"
#: Fewer letters than this say too little to name an archer by.
MIN_NAME = 10

#: The knockout rounds from the first to the last.
_KNOCKOUT = ("R64", "R32", "R16", "Quarter", "Semi", "Final")
#: Lost here, and nothing later settles it: the positions still open to them.
_LOST = {"R64": (33, 33), "R32": (17, 17), "R16": (9, 9), "Quarter": (5, 8), "Semi": (3, 4), "Final": (1, 2)}
#: Won here with no later match on record: the positions they had reached.
_WON = {"R64": (17, 17), "R32": (9, 9), "R16": (5, 8), "Quarter": (3, 4), "Semi": (1, 2)}
_PLACE_MATCH = {"3rd-4th": (3, 4), "5th-6th": (5, 6), "7th-8th": (7, 8)}


@dataclass(slots=True)
class Entry:
    aai_id: str
    final_rank: int | None = None
    seed: int | None = None
    #: round -> (won, score, decided by a shoot-off); won is None when no winner is recorded.
    matches: dict[str, tuple[bool | None, int | None, bool]] = field(default_factory=dict)


def _open_positions(entry: Entry, brackets: bool, deep: bool) -> tuple[int, int] | None:
    """The first and last position this archer can have finished in, or None when they never entered matchplay."""
    rank, played = entry.final_rank, entry.matches
    if rank and rank <= 8:
        return rank, rank
    final = played.get("Final")
    if final and final[0] is not None:
        return (1, 1) if final[0] else (2, 2)
    for name, (won, lost) in _PLACE_MATCH.items():
        if name in played and "Final" not in played:
            result = played[name][0]
            return (won, lost) if result is None else (won, won) if result else (lost, lost)
    # An undecided match counts as lost: the archer reached that round and is not known to have passed it.
    for name in _KNOCKOUT:
        if name in played and not played[name][0]:
            return _LOST[name]
    for name in reversed(_KNOCKOUT):
        if name in played:
            return _WON.get(name, (1, 1))
    # Placed 9th to 16th with no match recorded: a bye into a 1/8 round they lost. In a deeper bracket such a
    # rank is only the qualification order, so it proves nothing there.
    if rank and rank <= 16 and brackets and not deep:
        return 9, 9
    return None


def _order(entry: Entry) -> tuple:
    """Best first among archers who lost at the same stage: match score, a loss by shoot-off, then the seed."""
    lost = [m for name, m in entry.matches.items() if name in _KNOCKOUT and not m[0]]
    _, score, shoot_off = lost[-1] if lost else (None, None, False)
    return (-(score if score is not None else -1), not shoot_off, entry.seed or 10_000, entry.aai_id)


def place(entries: Iterable[Entry]) -> tuple[dict[str, int], bool]:
    """Every archer's final position (1 to 8, then 9, 17 or 33 for their group), and whether positions
    5 to 8 had to be put in order from the quarter-final scores."""
    entries = list(entries)
    rounds = {name for e in entries for name in e.matches}
    out: dict[str, int] = {}
    unsettled: dict[tuple[int, int], list[Entry]] = defaultdict(list)
    for entry in entries:
        span = _open_positions(entry, bool(rounds), bool(rounds & {"R32", "R64"}))
        if span is None:
            continue
        if span[0] == span[1]:
            out[entry.aai_id] = span[0]
        else:
            unsettled[span].append(entry)
    for (first, last), waiting in sorted(unsettled.items()):
        free = [p for p in range(first, last + 1) if p not in out.values()]
        for entry, position in zip(sorted(waiting, key=_order), free + [last] * len(waiting)):
            out[entry.aai_id] = position
    # Some brackets print two quarter-final losers level (5, 5, 7). The rule ranks all four, so the tie is split.
    by_id = {e.aai_id: e for e in entries}
    lost = sorted((aai for aai, p in out.items() if 5 <= p <= 8), key=lambda aai: (out[aai], _order(by_id[aai])))
    if len(lost) <= 4 and len({out[aai] for aai in lost}) < len(lost):
        out.update({aai: 5 + i for i, aai in enumerate(lost)})
    return out, len(unsettled.get((5, 8), ())) > 1


def group_of(ctype: str | None, level: str | None, name: str) -> int | None:
    """The rule's competition group, 1 to 5; None for a competition it does not count."""
    if ctype == "National Championship":
        return {"Senior": 1, "Junior": 3, "Sub Junior": 4}.get(level or "")
    if ctype == "National Games":
        return 1
    if ctype in ("NRT", "Final NRT", "Final Women NRT"):
        return {"Senior": 2, "Junior": 4, "Sub Junior": 5}.get(level or "")
    if ctype == "Khelo India Games":
        return 3 if "universit" in name.casefold() else 4 if "youth" in name.casefold() else None
    return None


def short_name(ctype: str | None, level: str | None, name: str) -> str:
    """"3rd NRT", "Final Women's NRT", "Senior Nationals", "Khelo India Youth Games": the name a table cell has room for."""
    if ctype in ("NRT", "Final NRT", "Final Women NRT"):
        number = re.match(r"\s*0?(\d+(?:st|nd|rd|th))\b", name, re.IGNORECASE)
        which = "Final" if ctype.startswith("Final") else number[1].lower() if number else ""
        return " ".join(filter(None, (which, "Women's" if "women" in name.casefold() else "", "NRT")))
    if ctype == "National Championship":
        return f"{(level or '').replace('Sub Junior', 'Sub-Junior')} Nationals"
    if ctype == "National Games":
        return "National Games"
    return "Khelo India " + ("University Games" if "universit" in name.casefold() else "Youth Games")


def last_day(name: str, start: date, date_to: date | None, filename: str | None) -> date:
    """The competition's last day, which the period multiplier counts from: the archive's own, or the one in
    the result PDF's name ("from 7th to 16th March, 2026"), or the first day when neither says."""
    if date_to:
        return date_to
    for (part, year), ended in ENDED.items():
        if part in name and start.year == year:
            return ended
    found = _LAST_DAY.search((filename or "").replace("_", " "))
    if found:
        day, month = int(found[1]), _MONTHS.index(found[2].lower()) + 1
        try:
            ended = date(start.year + (month < start.month), month, day)
        except ValueError:
            return start
        if 0 <= (ended - start).days <= 31:
            return ended
    return start


def _letters(name: str | None) -> str:
    return re.sub(r"[^a-z]", "", (name or "").casefold())


def same_archers(names: dict[str, str], shot: dict[str, set[str]]) -> dict[str, str]:
    """Unmatched id -> the archer it is, where one is certain enough to give them the points.

    The 46th Senior Nationals brackets cut names short, which leaves a few archers in the archive with no AAI
    id. A name is taken to be an archer's when it is theirs in full or up to the cut, they are the only one it
    fits, and they shoot the same bow and gender. ``shot`` is id -> the categories they have entered."""
    known = [(aai, _letters(name)) for aai, name in names.items() if not aai.startswith("?")]
    out = {}
    for unmatched, name in names.items():
        letters = _letters(name)
        if not unmatched.startswith("?") or len(letters) < MIN_NAME:
            continue
        fits = [aai for aai, full in known
                if full.startswith(letters) and shot.get(aai, set()) & shot.get(unmatched, set())]
        if len(fits) == 1:
            out[unmatched] = fits[0]
    return out


def build_national_ranking(competitions: Iterable[dict], entries: Iterable[dict], matches: Iterable[dict],
                           names: Iterable[dict], vbf: Iterable[str] = ()) -> dict:
    competitions = [dict(c, category=c["bow"][0] + ("M" if c["gender"] == "Male" else "W"))
                    for c in competitions if c["bow"] in ("Recurve", "Compound")]
    category_of = {c["event_id"]: c["category"] for c in competitions}
    entries, matches = list(entries), list(matches)
    people = {r["aai_id"]: r for r in names}
    shot: dict[str, set[str]] = defaultdict(set)
    for row in (*entries, *matches):
        shot[row["aai_id"]].add(category_of.get(row["event_id"], ""))
    same = same_archers({aai: r["display_name"] for aai, r in people.items() if aai in shot}, shot)

    fields: dict[int, dict[str, Entry]] = defaultdict(dict)
    for row in entries:
        aai = same.get(row["aai_id"], row["aai_id"])
        fields[row["event_id"]][aai] = Entry(aai, row["final_rank"], row["seed"])
    for row in matches:
        aai = same.get(row["aai_id"], row["aai_id"])
        entry = fields[row["event_id"]].setdefault(aai, Entry(aai))
        entry.matches[row["round"]] = (row["won"], row["score_for"], bool(row["shoot_off"]))

    events, missing = [], []
    for row in competitions:
        group = group_of(row["ctype"], row["level"], row["name"])
        if group is None:
            continue
        about = {"competition_id": f"n:{row['competition_id']}", "competition": row["name"],
                 "short": short_name(row["ctype"], row["level"], row["name"]), "category": row["category"],
                 "level": row["level"], "group": group,
                 "ended": last_day(row["name"], row["comp_date"], row["date_to"], row["filename"]).isoformat()}
        positions, estimated = place(fields.get(row["event_id"], {}).values())
        if not positions:
            missing.append(about)
            continue
        ordered = sorted(positions.items(), key=lambda p: (p[1], p[0]))
        events.append({**about, "estimated": estimated and row["bow"] == "Recurve", 
                       # An archer still without an AAI id keeps their place in the list, under the printed name.
                       "places": [[aai, position] for aai, position in ordered]})
    order = lambda e: (e["ended"], e["competition_id"], e["category"], e["group"])  # noqa: E731
    events.sort(key=order)
    missing.sort(key=order)
    placed = {aai for event in events for aai, _ in event["places"]}
    return {
        "rule": {"base": {str(k): v for k, v in BASE_POINTS.items()}, "pct": list(POSITION_PCT),
                 "periods": [list(p) for p in PERIODS], "best_of": BEST_OF, "aai_since": AAI_SINCE.isoformat()},
        "events": events, "missing": missing,
        "people": {aai: [tidy_name(people[aai]["display_name"]), people[aai]["state_association"]]
                   for aai in sorted(placed)},
        "vbf": sorted(set(vbf) & placed),
    }


def load_national_ranking(vbf: Iterable[str]) -> dict:
    return build_national_ranking(fetch_all(COMPETITIONS_SQL), fetch_all(ENTRIES_SQL), fetch_all(MATCHES_SQL),
                                  fetch_all(NAMES_SQL), vbf)
