"""Read the harvested cache into rows. Offline, and re-runnable.

Nothing here touches the network and nothing here writes a file. Every function
is a generator over the response cache, and :mod:`database.international` feeds
them straight into Postgres - which is where international results live. To get
a spreadsheet out, export one from the database with
``export_international.py``.

Six shapes, at four grains:

``_qualification_rows``
    One row per archer per category: rank, total, the 10+X and X counts, and the
    per-distance halves where the scorecard was harvested.
``_elimination_rows``
    One row per match, following the domestic elimination vocabulary so national
    and international brackets stack.
``_ranking_rows``
    One row per archer per category: where they finished. The competition's own
    answer, covering the whole field, so no podium has to be derived from a
    bracket the way the national data needs.
``_profile_rows``
    One row per archer: a decade of results summarised. World Archery publishes
    no roster, so an archer exists here because they shot somewhere.
``_arrow_rows``
    **One row per arrow** of every set of every elimination match.
``_qualification_arrow_rows``
    **One row per arrow** of every end of every qualification round.

**Two scores that are not the same number.** ``MatchMode`` says how a match was
decided: ``1`` is the recurve set system, where ``Score`` is set points out of
six, and ``0`` is compound, where ``Score`` is the arrow total. Both land in
``score 1``/``score 2`` exactly as the domestic master does it, and ``Match
Mode`` records which of the two a row is, because 6 and 145 in one column mean
nothing without it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator

from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.categories import EventCategory, categorise
from scrapers.worldarchery.harvest import (
    ARROWS, CATALOGUE, DEFAULT_CACHE, MATCHES, QUALIFICATION, RANKING,
)
from scrapers.worldarchery.rounds import round_for

__all__ = ["QUAL_COLUMNS", "ELIM_COLUMNS", "RANK_COLUMNS",
           "PROFILE_COLUMNS", "ELIM_ARROW_COLUMNS",
           "QUAL_ARROW_COLUMNS"]

#: ``X`` is a ten inside the inner ring; ``M`` is a miss. Everything else is
#: already the number it looks like. Kept alongside the raw face value rather
#: than replacing it - an X and a 10 score the same and are not the same shot.
_FACE = {"X": 10, "M": 0, "": None, "-": None}

QUAL_COLUMNS = (
    "source_file", "wa_competition_id", "Comp_Name", "Comp_Date", "Venue",
    "Level", "Sub Level", "Category Code", "Event Name", "Event Level",
    "Event Distance", "Gender", "wa_athlete_id", "Name", "NOC", "Rank",
    "Total", "Gold Count", "Gold Header", "X Count", "X Header",
    "Score 1", "Score 2", "Distances Recorded",
)

ELIM_COLUMNS = (
    "source_file", "wa_competition_id", "Comp_Name", "Comp_Date", "Venue",
    "Level", "Sub Level", "Category Code", "Event Name", "Event Level",
    "Event Distance", "Gender", "Match Key", "Round", "Phase", "Match Mode",
    "wa-id1", "archer1", "noc1", "seed1",
    "wa-id2", "archer2", "noc2", "seed2",
    "score 1", "score 2", "shoot-off", "shoot-off archer1", "shoot-off archer2",
    "wa-winner", "winner", "bye", "irm1", "irm2",
)

RANK_COLUMNS = (
    "source_file", "wa_competition_id", "Comp_Name", "Comp_Date", "Venue",
    "Level", "Sub Level", "Category Code", "Event Name", "Event Level",
    "Event Distance", "Gender", "wa_athlete_id", "Name", "NOC", "Position",
    "Medal",
)

QUAL_ARROW_COLUMNS = (
    "wa_competition_id", "Comp_Name", "Comp_Date", "Category Code",
    "Event Name", "Event Level", "Gender", "wa_athlete_id", "Name", "NOC",
    "Distance No", "End No", "Arrow No", "Arrow", "Arrow Value",
    "End Total", "Running Total", "Distance Score",
)

ELIM_ARROW_COLUMNS = (
    "wa_competition_id", "Comp_Name", "Comp_Date", "Category Code",
    "Event Name", "Event Level", "Gender", "Match Key", "Round", "Phase",
    "Match No",
    "wa_athlete_id", "Name", "NOC", "Set No", "Arrow No", "Arrow",
    "Arrow Value", "Set Total", "Set Points", "Is Shoot-off",
)

PROFILE_COLUMNS = (
    "wa_athlete_id", "Name", "NOC", "Bow Styles", "Genders", "Age Levels",
    "First Seen", "Last Seen", "Competitions", "Categories Entered",
    "Qualification Entries", "Best Qualification Rank",
    "Best Qualification Score", "Matches", "Matches Won", "Best Finish",
    "Gold", "Silver", "Bronze", "Podiums",
)

MEDAL = {1: "Gold", 2: "Silver", 3: "Bronze"}


#: Competitions left out by name rather than by rule, because the rule that
#: would catch them would catch nothing else.
#:
#: ``26295`` - Antalya 2025 Hyundai Archery World Cup stage 3. Shot as an
#: experiment: a 60-arrow qualification instead of the standard 72, and a target
#: face whose inner ring counts 11 rather than 10. Its arrows are real and its
#: arithmetic is consistent - 31 from three arrows, 157 over fifteen - but
#: nothing it produced is comparable with any other competition in the archive,
#: in qualification or in the brackets. It is dropped whole.
EXCLUDED_COMPETITIONS: dict[int, str] = {
    26295: "Antalya 2025 World Cup stage 3 - experimental 60-arrow "
           "qualification and eleven-ring scoring",
}


#: A standard outdoor qualification is a 720 - two distances of 36 arrows. The
#: older 1440 round shoots four distances for 1440 points, and a score from one
#: is not comparable with a score from the other: the same archer's 1350 and 680
#: describe different tests. Competitions that shot a 1440 are left out of the
#: build entirely rather than stored alongside, so nothing downstream has to
#: remember which rows mean which thing.
#:
#: Detected from the scores themselves rather than from any format field - a
#: qualification total above 720 cannot have come from a 720 round.
STANDARD_ROUND_MAX = 720


def _excluded_competitions(cache: ResponseCache) -> set[int]:
    """Competitions whose qualification was shot over four distances.

    The whole competition is dropped, not just its qualification. Its brackets
    are ordinary matches, but leaving them behind would put an event in the
    archive whose archers have no comparable qualification score, and every
    per-competition summary would then be counting a partial event.
    """
    excluded: set[int] = set()
    for call in cache.iter_content(QUALIFICATION):
        block = call.payload
        if isinstance(block, list):
            block = block[0] if block else {}
        if not isinstance(block, dict):
            continue
        for entry in block.get("Results") or []:
            total = _int(entry.get("Score"))
            if total is not None and total > STANDARD_ROUND_MAX:
                excluded.add(call.comp_id)
                break
    return excluded


@dataclass(frozen=True, slots=True)
class CompetitionMeta:
    """What every output row needs to know about the competition."""

    id: int
    name: str
    date: str
    venue: str
    level: str
    sub_level: str

    @property
    def source_file(self) -> str:
        return f"WorldArchery/{self.id}"

    def identity(self) -> list[Any]:
        return [self.source_file, self.id, self.name, self.date, self.venue,
                self.level, self.sub_level]


def _meta(cache: ResponseCache) -> dict[int, CompetitionMeta]:
    """Competition details, from the cached catalogue.

    Competitions shot over a 1440 round are omitted here rather than filtered in
    each generator. Every generator already skips a competition it has no meta
    for, so leaving one out of this mapping removes it from all six outputs at
    once and cannot be forgotten in one of them.
    """
    raw = cache.get(CATALOGUE, 0) or []
    excluded = _excluded_competitions(cache) | set(EXCLUDED_COMPETITIONS)
    out: dict[int, CompetitionMeta] = {}
    for entry in raw:
        if int(entry["id"]) in excluded:
            continue
        start = str(entry.get("start") or "")
        year, month, day = (start.split("-") + ["", "", ""])[:3]
        place = str(entry.get("place") or "").strip()
        country = str(entry.get("country") or "").strip()
        venue = ", ".join(dict.fromkeys(p for p in (place, country) if p))
        out[int(entry["id"])] = CompetitionMeta(
            id=int(entry["id"]),
            name=str(entry.get("name") or "").strip(),
            date=f"{day}-{month}-{year}" if year else "",
            venue=venue,
            level=str(entry.get("level") or "").strip(),
            sub_level=str(entry.get("sub_level") or "").strip(),
        )
    return out


def _name(athlete: dict) -> str:
    """Readable name, family and given names collapsed sensibly.

    ``WNameOrd`` is the feed saying this culture writes the family name first;
    Korean and Chinese entries set it and the rest do not.
    """
    family = str(athlete.get("FName") or "").strip()
    given = str(athlete.get("GName") or "").strip()
    parts = [p for p in (given, family) if p and p != "."]
    if len(parts) == 2 and parts[0].casefold() == parts[1].casefold():
        parts = parts[:1]
    if athlete.get("WNameOrd") and family and given:
        parts = [family, given]
    return " ".join(" ".join(parts).split())


#: World Archery fills an unused bracket slot with a placeholder competitor:
#: athlete id ``"0"``, no name, no NOC, qualification rank 0, no arrows. It is
#: how the feed says "this seed had no opponent".
#:
#: **The feed's own ``Bye`` flag does not mark them.** It reads false on every
#: one of the 17,440 such slots in this archive - not a single match is flagged.
#: So a bye has to be recognised by the placeholder, and anything that trusts
#: the flag records a third of the bracket as contests that were never shot,
#: with a nameless archer losing every one of them.
PLACEHOLDER_ATHLETE_ID = "0"


def _is_placeholder(competitor: dict) -> bool:
    """Whether this side of the match is an empty slot rather than an archer.

    Matched on the identifier alone. A blank name is *not* enough: the feed
    carries a handful of real archers whose name it never filled in, and they
    shot real matches.
    """
    athlete = competitor.get("Athlete") or {}
    identifier = str(athlete.get("Id") or "").strip()
    return identifier in ("", PLACEHOLDER_ATHLETE_ID)


def _category(code: str) -> EventCategory | None:
    return categorise(code)


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _arrows(text: Any) -> list[str]:
    return [a.strip() for a in str(text or "").split(",") if a.strip()]


def _ends(text: Any) -> list[int]:
    return [int(p) for p in str(text or "").split("|") if p.strip().lstrip("-").isdigit()]


def _face_value(arrow: str) -> int | None:
    """The number an arrow scored, or ``None`` if the face is unreadable.

    A face can arrive marked - ``9*`` is the feed flagging the arrow that
    settled a shoot-off on closest-to-centre. The mark is meaning about the
    match, not about the score, so it is stripped here and kept verbatim in the
    ``Arrow`` column beside this one. Without stripping it the arrow scores
    nothing at all, which is worse than losing the asterisk.

    >>> _face_value("9"), _face_value("X"), _face_value("M"), _face_value("9*")
    (9, 10, 0, 9)
    """
    upper = arrow.strip().upper().rstrip("*")
    if upper in _FACE:
        return _FACE[upper]
    try:
        return int(upper)
    except ValueError:
        return None


# -- qualification ---------------------------------------------------------


def _qualification_rows(cache: ResponseCache, meta: dict[int, CompetitionMeta]
                        ) -> Iterator[list[Any]]:
    for call in cache.iter_content(QUALIFICATION):
        competition = meta.get(call.comp_id)
        category = _category(call.cat_code)
        if competition is None or category is None:
            continue
        block = call.payload
        if isinstance(block, list):
            block = block[0] if block else {}
        if not isinstance(block, dict):
            continue
        gold_header = str(block.get("GoldHeader") or "")
        x_header = str(block.get("XnineHeader") or "")

        for entry in block.get("Results") or []:
            athlete = entry.get("Athlete") or {}
            athlete_id = str(athlete.get("Id") or "").strip()
            halves = _halves(cache, call.comp_id, call.cat_code, athlete_id)
            yield competition.identity() + [
                category.code, category.event_name, category.event_level,
                category.event_distance, category.gender,
                athlete_id, _name(athlete), str(athlete.get("NOC") or "").strip(),
                _int(entry.get("Rnk")), _int(entry.get("Score")),
                _int(entry.get("Gold")), gold_header,
                _int(entry.get("Xnine")), x_header,
                halves[0] if len(halves) > 0 else None,
                halves[1] if len(halves) > 1 else None,
                len(halves),
            ]


def _halves(cache: ResponseCache, comp_id: int, code: str, athlete_id: str
            ) -> list[int]:
    """Per-distance scores from the cached scorecard, in distance order.

    An athlete whose scorecard was never harvested yields nothing rather than a
    guess: the rule the project keeps is that a split is never invented, only
    read.
    """
    blocks = cache.get(ARROWS, comp_id, code, athlete_id)
    if not blocks:
        return []
    ordered = sorted(blocks, key=lambda b: b.get("Distance") or 0)
    return [int(b.get("Score") or 0) for b in ordered]


# -- elimination -----------------------------------------------------------


def _match_key(comp_id: int, code: str, match: dict) -> str:
    """A stable identifier for one match, shared by the two output files.

    The arrows are written to their own file and have to find their way back to
    the match they were shot in, but the database gives a match its id only when
    it is inserted - so the files cannot carry that id. This key is derived
    instead from what the feed itself provides and does not change between
    builds: the competition, the category, the phase, and the bracket slot the
    first competitor occupied.

    ``MatchNo`` is a position in the bracket rather than a sequence number, and
    the two competitors in a match hold adjacent ones, so the first is unique
    within its phase.
    """
    slot = (match.get("Competitor1") or {}).get("MatchNo")
    return f"{comp_id}:{code}:{match.get('Phase')}:{slot}"


def _phase_sizes(matches: list[dict]) -> dict[Any, int]:
    sizes: dict[Any, int] = {}
    for match in matches:
        phase = match.get("Phase")
        sizes[phase] = sizes.get(phase, 0) + 1
    return sizes


def _elimination_rows(cache: ResponseCache, meta: dict[int, CompetitionMeta]
                      ) -> Iterator[list[Any]]:
    for call in cache.iter_content(MATCHES):
        competition = meta.get(call.comp_id)
        category = _category(call.cat_code)
        if competition is None or category is None:
            continue
        matches = call.payload or []
        sizes = _phase_sizes(matches)

        for match in matches:
            phase = match.get("Phase")
            round_name = round_for(phase, sizes.get(phase, 0))
            one = match.get("Competitor1") or {}
            two = match.get("Competitor2") or {}
            mode = match.get("MatchMode")
            # A slot filled by the placeholder is a bye, whatever the flag says.
            bye = _is_placeholder(one) or _is_placeholder(two)
            winner = one if one.get("WinLose") else (two if two.get("WinLose") else None)
            if winner is not None and _is_placeholder(winner):
                # Three matches in the archive mark the empty slot as the
                # winner. Nobody won them; the field is left empty rather than
                # naming a competitor who does not exist.
                winner = None
            shoot_off = bool(str(one.get("TB") or "") or str(two.get("TB") or ""))

            yield competition.identity() + [
                category.code, category.event_name, category.event_level,
                category.event_distance, category.gender,
                _match_key(call.comp_id, call.cat_code, match),
                round_name, phase, "Set" if mode == 1 else "Total",
                *_side(one), *_side(two),
                _int(one.get("Score")), _int(two.get("Score")),
                "Yes" if shoot_off else "No",
                str(one.get("TB") or "") or None,
                str(two.get("TB") or "") or None,
                str(((winner or {}).get("Athlete") or {}).get("Id") or "") or None,
                _name((winner or {}).get("Athlete") or {}) or None,
                "Yes" if bye else "No",
                str(one.get("Irm") or "") or None,
                str(two.get("Irm") or "") or None,
            ]


def _side(competitor: dict) -> list[Any]:
    """One competitor's identity, or four empty cells for an empty slot."""
    if _is_placeholder(competitor):
        return [None, None, None, None]
    athlete = competitor.get("Athlete") or {}
    return [
        str(athlete.get("Id") or "").strip() or None,
        _name(athlete) or None,
        str(athlete.get("NOC") or "").strip() or None,
        _int(competitor.get("QualRank")),
    ]


# -- arrows ----------------------------------------------------------------


def _arrow_rows(cache: ResponseCache, meta: dict[int, CompetitionMeta]
                ) -> Iterator[list[Any]]:
    """One row per arrow shot in every elimination match.

    Set totals come from ``SP`` where the feed published them, rather than being
    summed from the arrows: the two agree almost always, and where they do not
    the published total is the competition's own record and the arrows may be
    the part that is incomplete.
    """
    for call in cache.iter_content(MATCHES):
        competition = meta.get(call.comp_id)
        category = _category(call.cat_code)
        if competition is None or category is None:
            continue
        matches = call.payload or []
        sizes = _phase_sizes(matches)

        for match in matches:
            phase = match.get("Phase")
            round_name = round_for(phase, sizes.get(phase, 0))
            per_end = _int(match.get("NumArrowsEnd")) or 3
            head = [
                competition.id, competition.name, competition.date,
                category.code, category.event_name, category.event_level,
                category.gender,
                _match_key(call.comp_id, call.cat_code, match),
                round_name, phase,
            ]
            for key in ("Competitor1", "Competitor2"):
                competitor = match.get(key) or {}
                if _is_placeholder(competitor):
                    continue
                athlete = competitor.get("Athlete") or {}
                who = [
                    _int(competitor.get("MatchNo")),
                    str(athlete.get("Id") or "").strip(),
                    _name(athlete),
                    str(athlete.get("NOC") or "").strip(),
                ]
                yield from _competitor_arrows(head, who, competitor, per_end)


def _competitor_arrows(head: list[Any], who: list[Any], competitor: dict,
                       per_end: int) -> Iterator[list[Any]]:
    arrows = _arrows(competitor.get("Arr"))
    end_totals = _ends(competitor.get("SP"))
    set_points = competitor.get("Score")

    for index, arrow in enumerate(arrows):
        set_no = index // per_end + 1
        arrow_no = index % per_end + 1
        total = end_totals[set_no - 1] if set_no - 1 < len(end_totals) else None
        yield head + who + [
            set_no, arrow_no, arrow, _face_value(arrow), total,
            set_points if set_no == 1 else None, "No",
        ]

    # The shoot-off is its own set: one arrow, no set total, and it is the
    # reason a match ended the way it did, so it is never folded into set five.
    for index, arrow in enumerate(_arrows(competitor.get("ArrTB")), start=1):
        yield head + who + [
            None, index, arrow, _face_value(arrow), None, None, "Yes",
        ]


def _qualification_arrow_rows(cache: ResponseCache, meta: dict[int, CompetitionMeta]
                              ) -> Iterator[list[Any]]:
    """Every arrow of every end of every archer's qualification round.

    The scorecard is published per distance - two halves of six ends of six
    arrows for a 720 round - and each end carries its own ``Sum`` and the
    ``Total`` running through the distance. Both are kept: the sum is what the
    end scored and the total is what the archer stood on after it, and a
    collapse or a run of tens is only visible in the second.

    Rounds that are not 720 come through unchanged rather than being forced
    into that shape. An end of three arrows or a third distance block is a real
    thing in this archive, and the row simply records what was shot.
    """
    names: dict[str, tuple[str, str]] = {}
    for call in cache.iter_content(QUALIFICATION):
        block = call.payload
        if isinstance(block, list):
            block = block[0] if block else {}
        if not isinstance(block, dict):
            continue
        for entry in block.get("Results") or []:
            athlete = entry.get("Athlete") or {}
            identifier = str(athlete.get("Id") or "").strip()
            if identifier:
                names[f"{call.comp_id}:{call.cat_code}:{identifier}"] = (
                    _name(athlete), str(athlete.get("NOC") or "").strip())

    for call in cache.iter_content(ARROWS):
        competition = meta.get(call.comp_id)
        category = _category(call.cat_code)
        if competition is None or category is None:
            continue
        who = names.get(f"{call.comp_id}:{call.cat_code}:{call.athlete_id}", ("", ""))
        head = [
            competition.id, competition.name, competition.date,
            category.code, category.event_name, category.event_level,
            category.gender, call.athlete_id, who[0], who[1],
        ]
        for distance in sorted(call.payload or [], key=lambda b: b.get("Distance") or 0):
            distance_no = _int(distance.get("Distance"))
            distance_score = _int(distance.get("Score"))
            for end in distance.get("Ends") or []:
                end_no = _int(end.get("End"))
                end_total = _int(end.get("Sum"))
                running = _int(end.get("Total"))
                for arrow_no, arrow in enumerate(end.get("Arrows") or [], start=1):
                    text = str(arrow).strip()
                    yield head + [
                        distance_no, end_no, arrow_no, text, _face_value(text),
                        end_total, running, distance_score,
                    ]


# -- ranking ---------------------------------------------------------------


def _ranking_rows(cache: ResponseCache, meta: dict[int, CompetitionMeta]
                  ) -> Iterator[list[Any]]:
    for call in cache.iter_content(RANKING):
        competition = meta.get(call.comp_id)
        category = _category(call.cat_code)
        if competition is None or category is None:
            continue
        for entry in call.payload or []:
            athlete = entry.get("Athlete") or {}
            position = _int(entry.get("Rnk"))
            yield competition.identity() + [
                category.code, category.event_name, category.event_level,
                category.event_distance, category.gender,
                str(athlete.get("Id") or "").strip(), _name(athlete),
                str(athlete.get("NOC") or "").strip(), position,
                MEDAL.get(position or 0),
            ]


# -- player profile --------------------------------------------------------


def _profile_rows(cache: ResponseCache, meta: dict[int, CompetitionMeta]
                  ) -> Iterator[list[Any]]:
    """One row per international archer, summarising a decade of results.

    The national side keeps ``player_profile_master.xlsx`` as its roster - who
    an archer is, and what identifies them. World Archery publishes no roster,
    so this is assembled from the results themselves: an archer is here because
    they shot somewhere, and their profile is what they did.

    Nothing is stored, everything is counted from the cache, so a rebuild after
    more harvesting simply produces a fuller profile. Careers span the archive -
    a 2016 junior is a 2026 senior - so bow style, gender and age level are
    collected as sets rather than assumed constant for a person.
    """
    profiles: dict[str, dict[str, Any]] = {}

    def entry(identifier: str, athlete: dict) -> dict[str, Any]:
        record = profiles.setdefault(identifier, {
            "name": "", "noc": "", "bows": set(), "genders": set(),
            "levels": set(), "dates": [], "competitions": set(),
            "categories": set(), "quals": 0, "best_rank": None,
            "best_score": None, "matches": 0, "wins": 0, "best_finish": None,
            "gold": 0, "silver": 0, "bronze": 0,
        })
        name = _name(athlete)
        if name:
            record["name"] = name
        noc = str(athlete.get("NOC") or "").strip()
        if noc:
            record["noc"] = noc
        return record

    def seen(record: dict[str, Any], competition: CompetitionMeta,
             category: EventCategory) -> None:
        record["bows"].add(category.event_name)
        record["genders"].add(category.gender)
        record["levels"].add(category.event_level)
        record["competitions"].add(competition.id)
        record["categories"].add(category.code)
        if competition.date:
            record["dates"].append(competition.date)

    for call in cache.iter_content(QUALIFICATION):
        competition, category = meta.get(call.comp_id), _category(call.cat_code)
        if competition is None or category is None:
            continue
        block = call.payload
        if isinstance(block, list):
            block = block[0] if block else {}
        if not isinstance(block, dict):
            continue
        for item in block.get("Results") or []:
            athlete = item.get("Athlete") or {}
            identifier = str(athlete.get("Id") or "").strip()
            if not identifier:
                continue
            record = entry(identifier, athlete)
            seen(record, competition, category)
            record["quals"] += 1
            record["best_rank"] = _best(record["best_rank"], _int(item.get("Rnk")))
            record["best_score"] = _best(record["best_score"],
                                         _int(item.get("Score")), highest=True)

    for call in cache.iter_content(MATCHES):
        competition, category = meta.get(call.comp_id), _category(call.cat_code)
        if competition is None or category is None:
            continue
        for match in call.payload or []:
            for key in ("Competitor1", "Competitor2"):
                competitor = match.get(key) or {}
                if _is_placeholder(competitor):
                    continue
                athlete = competitor.get("Athlete") or {}
                identifier = str(athlete.get("Id") or "").strip()
                if not identifier:
                    continue
                record = entry(identifier, athlete)
                seen(record, competition, category)
                # A bye advanced the archer but was not a match they played.
                if _is_placeholder(match.get("Competitor1") or {}) or \
                        _is_placeholder(match.get("Competitor2") or {}):
                    continue
                record["matches"] += 1
                if competitor.get("WinLose"):
                    record["wins"] += 1

    for call in cache.iter_content(RANKING):
        competition, category = meta.get(call.comp_id), _category(call.cat_code)
        if competition is None or category is None:
            continue
        for item in call.payload or []:
            athlete = item.get("Athlete") or {}
            identifier = str(athlete.get("Id") or "").strip()
            if not identifier:
                continue
            record = entry(identifier, athlete)
            seen(record, competition, category)
            position = _int(item.get("Rnk"))
            record["best_finish"] = _best(record["best_finish"], position)
            if position == 1:
                record["gold"] += 1
            elif position == 2:
                record["silver"] += 1
            elif position == 3:
                record["bronze"] += 1

    for identifier, record in sorted(
        profiles.items(),
        key=lambda kv: (-kv[1]["gold"], -kv[1]["silver"], -kv[1]["bronze"],
                        kv[1]["name"]),
    ):
        dates = sorted(record["dates"], key=_sortable_date)
        yield [
            identifier, record["name"], record["noc"],
            ", ".join(sorted(record["bows"])),
            ", ".join(sorted(record["genders"])),
            ", ".join(sorted(record["levels"])),
            dates[0] if dates else None, dates[-1] if dates else None,
            len(record["competitions"]), len(record["categories"]),
            record["quals"], record["best_rank"], record["best_score"],
            record["matches"], record["wins"], record["best_finish"],
            record["gold"], record["silver"], record["bronze"],
            record["gold"] + record["silver"] + record["bronze"],
        ]


def _best(current: int | None, candidate: int | None, *, highest: bool = False
          ) -> int | None:
    """Keep the better of two values, ignoring absent ones.

    "Better" is the lower number for a rank and the higher for a score, which is
    why the caller has to say which it is asking for.
    """
    if candidate is None:
        return current
    if current is None:
        return candidate
    return max(current, candidate) if highest else min(current, candidate)


def _sortable_date(printed: str) -> str:
    """DD-MM-YYYY back to YYYY-MM-DD, so dates sort as dates.

    The output carries the domestic spelling, which sorts alphabetically into
    nonsense - every 01- before every 02- regardless of year.
    """
    parts = str(printed or "").split("-")
    return "-".join(reversed(parts)) if len(parts) == 3 else str(printed or "")
