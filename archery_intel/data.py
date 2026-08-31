"""Loading the archive into memory, once, and keeping it there.

The whole corpus is small - 15,834 qualification rounds, 17,838 matches, 4,226
placings - so it is read in four queries at start-up and held. Every page then
answers from memory. The alternative, a query per athlete per page, is what
makes analytics dashboards slow, and there is no reason to pay it at this size.

**The international side is loaded twice, for two different jobs.** Indian
archers come through `v_archer_*`, which links both archives by AAI id, and
feed athlete profiles. The *whole* international field - all 40,511
qualification rows, every nation - is loaded separately and never appears in an
athlete list; it exists only to say what a score is worth. A benchmark built
from the Indians in the international archive would measure India against
itself.
"""

from __future__ import annotations

import statistics
import threading
from bisect import bisect_left, bisect_right
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from archery_intel.analytics.metrics import (
    MIN_ROUNDS, CategoryProfile, Round, build_profile,
)
from database.connection import fetch_all

__all__ = ["Archive", "archive", "CategoryKey", "reload_archive"]

#: Scores are comparable only within a bow style, a gender and a distance.
CategoryKey = tuple[str, str, int | None]


def _key(bow_style: str, gender: str, distance_m) -> CategoryKey:
    return (str(bow_style or ""), str(gender or ""),
            int(distance_m) if distance_m else None)


@dataclass(slots=True)
class Field:
    """Every score shot in one category, for percentiles and benchmarks."""

    national: list[int] = field(default_factory=list)
    international: list[int] = field(default_factory=list)
    #: International scores by age, for the age-adjusted comparison.
    by_age: dict[int, list[int]] = field(default_factory=lambda: defaultdict(list))
    national_by_age: dict[int, list[int]] = field(
        default_factory=lambda: defaultdict(list))

    #: Each archer's own standard in this category, one number per archer.
    #: Percentiles are taken against these rather than against every round
    #: ever shot: "where does this archer rank" is a question about archers,
    #: and answering it from a pool of rounds lets one prolific competitor
    #: weigh as much as thirty of their rivals.
    levels: list[float] = field(default_factory=list)
    international_levels: list[float] = field(default_factory=list)

    #: Sorted copies, built once by `freeze()`. Percentiles bisect these.
    _sorted: dict[str, list] = field(default_factory=dict, repr=False)

    def freeze(self) -> None:
        """Sort every pool once, so a percentile is a binary search.

        Counting through a pool of 12,500 scores is nothing on its own; asking
        for several per profile across 2,693 profiles is a second and a half.
        """
        self._sorted = {
            "national": sorted(self.levels),
            "international": sorted(self.international_levels),
            # The raw round pools, which `quantile` reads. Sorting these on
            # every call was the whole cost of the insights page: 12,500 scores
            # re-sorted for each of 2,693 profiles.
            "q_national": sorted(self.national),
            "q_international": sorted(self.international),
        }
        for year, scores in self.by_age.items():
            self._sorted[f"i{year}"] = sorted(scores)
        for year, scores in self.national_by_age.items():
            self._sorted[f"n{year}"] = sorted(scores)

    @staticmethod
    def _place(ordered: list, score: float) -> float:
        """Percentile of `score` within a sorted list, ties counted half."""
        low = bisect_left(ordered, score)
        high = bisect_right(ordered, score)
        return round(100.0 * (low + (high - low) / 2) / len(ordered), 1)

    def percentile_of(self, score: float, pool: str = "national") -> float | None:
        """Where an archer's standard sits among archers, 0-100."""
        ordered = self._sorted.get(pool)
        if ordered is None:
            ordered = sorted(self.levels if pool == "national"
                             else self.international_levels)
        if len(ordered) < 20 or score is None:
            return None
        return self._place(ordered, score)

    def age_percentile(self, score: float, age: float | None,
                       pool: str = "international") -> float | None:
        """Percentile against archers within a year of the same age.

        The question talent identification actually asks is not "how good is
        this score" but "how good is it for someone this age". A 660 at
        seventeen and a 660 at twenty-nine are the same number and entirely
        different facts.
        """
        if score is None or age is None:
            return None
        prefix = "i" if pool == "international" else "n"
        source = self.by_age if pool == "international" else self.national_by_age
        band: list = []
        for year in range(int(age) - 1, int(age) + 2):
            cached = self._sorted.get(f"{prefix}{year}")
            band.extend(cached if cached is not None else source.get(year, []))
        if len(band) < 25:
            return None
        band.sort()
        return self._place(band, score)

    def quantile(self, q: float, pool: str = "international") -> float | None:
        """The score at a given fraction of the field, from the frozen pool."""
        scores = self._sorted.get(f"q_{pool}")
        if scores is None:
            scores = sorted(self.international if pool == "international"
                            else self.national)
        if len(scores) < 30:
            return None
        position = q * (len(scores) - 1)
        low = int(position)
        high = min(low + 1, len(scores) - 1)
        weight = position - low
        return round(scores[low] * (1 - weight) + scores[high] * weight, 1)

    @property
    def national_mean(self) -> float | None:
        return (round(statistics.fmean(self.national), 1)
                if len(self.national) >= 10 else None)


@dataclass
class Archive:
    """Everything the intelligence layer reads, held in memory."""

    profiles: dict[str, list[CategoryProfile]] = field(default_factory=dict)
    fields: dict[CategoryKey, Field] = field(default_factory=dict)
    #: The talent index for every profile, scored once when the archive is
    #: read. It cannot change until the next reload, and recomputing it per
    #: request cost two to three seconds on any page showing the whole field.
    talent: dict[int, object] = field(default_factory=dict)
    loaded_at: float = 0.0
    load_seconds: float = 0.0
    counts: dict[str, int] = field(default_factory=dict)
    today: date = field(default_factory=date.today)

    def all_profiles(self) -> list[CategoryProfile]:
        return [p for group in self.profiles.values() for p in group]

    def talent_for(self, profile: CategoryProfile):
        """The scored index for this profile, computed at load."""
        return self.talent.get(id(profile))

    def field_for(self, profile: CategoryProfile) -> Field:
        return self.fields.get(
            _key(profile.bow_style, profile.gender, profile.distance_m), Field())


_archive = Archive()
_lock = threading.Lock()


def archive() -> Archive:
    """The loaded archive, reading it on first use."""
    if not _archive.profiles:
        with _lock:
            if not _archive.profiles:
                reload_archive()
    return _archive


def reload_archive() -> Archive:
    """Read everything again. Called at start-up and by the admin refresh."""
    started = time.monotonic()
    today = date.today()

    fields = _load_fields()
    rounds, matches, placings, people = _load_archers()

    profiles: dict[str, list[CategoryProfile]] = defaultdict(list)
    for (aai_id, key), own in rounds.items():
        person = people.get(aai_id)
        if person is None:
            continue
        bow_style, gender, distance = key
        prior = fields.get(key, Field()).national_mean
        latest = max(own, key=lambda r: r.day)
        profiles[aai_id].append(build_profile(
            aai_id=aai_id,
            name=person["display_name"],
            state=person.get("state_association") or "",
            bow_style=bow_style, gender=gender, distance_m=distance,
            age_level=latest.age_level,
            date_of_birth=person.get("date_of_birth"),
            rounds=own,
            matches=matches.get((aai_id, bow_style, gender), []),
            placings=placings.get((aai_id, bow_style, gender), []),
            prior=prior, today=today,
        ))

    # The percentile pools: one number per archer per category, filled once
    # the profiles exist. Only archers with enough rounds to have a standard
    # worth ranking - a single round is a day, not a level.
    for group in profiles.values():
        for profile in group:
            standard = profile.level.headline
            if standard is None or profile.level.rounds < MIN_ROUNDS:
                continue
            bucket = fields.setdefault(
                _key(profile.bow_style, profile.gender, profile.distance_m),
                Field())
            bucket.levels.append(standard)
            if profile.has_international:
                bucket.international_levels.append(standard)

    for stats in fields.values():
        stats.freeze()

    _archive.profiles = dict(profiles)
    _archive.fields = fields

    # Scored here, after the percentile pools are filled - the index reads them.
    from archery_intel.analytics.talent import score_talent
    scores = {}
    for group in profiles.values():
        for profile in group:
            stats = fields.get(_key(profile.bow_style, profile.gender,
                                    profile.distance_m), Field())
            scores[id(profile)] = score_talent(profile, stats)
    _archive.talent = scores
    _archive.today = today
    _archive.loaded_at = time.time()
    _archive.load_seconds = round(time.monotonic() - started, 2)
    _archive.counts = {
        "archers": len(profiles),
        "profiles": sum(len(v) for v in profiles.values()),
        "categories": len(fields),
        "rounds": sum(len(v) for v in rounds.values()),
        "matches": sum(len(v) for v in matches.values()),
    }
    return _archive


def _load_fields() -> dict[CategoryKey, Field]:
    """Every score in the corpus, national and international, by category.

    The international pool is the *whole* field rather than the Indians in it,
    because its purpose is to say what a score is worth at world level.
    """
    fields: dict[CategoryKey, Field] = defaultdict(Field)

    for row in fetch_all("""
        select e.bow_style, e.gender, e.distance_m, q.total
        from qualification_results q
        join events e on e.event_id = q.event_id
        where q.total is not null and q.total > 0
    """):
        fields[_key(row["bow_style"], row["gender"],
                    row["distance_m"])].national.append(int(row["total"]))

    # International, with the archer's age on the day where it is known.
    #
    # The birthday comes from `wa_athletes` where World Archery has published
    # one, and from the Indian roster otherwise. Before the biography harvest
    # only the roster route existed, so the international age bands held Indian
    # archers abroad and nobody else - which made an "international age
    # percentile" a comparison against India.
    for row in fetch_all("""
        select e.bow_style, e.gender, e.distance_m, q.total,
               extract(year from age(c.start_date,
                                     coalesce(w.date_of_birth,
                                              a.date_of_birth))) as years
        from wa_qualification q
        join wa_events e on e.wa_event_id = q.wa_event_id
        join wa_competitions c on c.wa_competition_id = e.wa_competition_id
        left join wa_athletes w on w.wa_athlete_id = q.wa_athlete_id
        left join athletes a on a.aai_id = w.aai_id
        where q.total is not null and q.total > 0
    """):
        bucket = fields[_key(row["bow_style"], row["gender"], row["distance_m"])]
        total = int(row["total"])
        bucket.international.append(total)
        if row["years"] is not None:
            bucket.by_age[int(row["years"])].append(total)

    # National scores by age, for the domestic age percentile.
    for row in fetch_all("""
        select e.bow_style, e.gender, e.distance_m, q.total,
               extract(year from age(c.comp_date, a.date_of_birth)) as years
        from qualification_results q
        join events e on e.event_id = q.event_id
        join competitions c on c.competition_id = e.competition_id
        join athletes a on a.athlete_id = q.athlete_id
        where q.total is not null and q.total > 0
          and a.date_of_birth is not null and c.comp_date is not null
    """):
        bucket = fields[_key(row["bow_style"], row["gender"], row["distance_m"])]
        if row["years"] is not None:
            bucket.national_by_age[int(row["years"])].append(int(row["total"]))

    return dict(fields)


def _load_archers():
    """Indian archers' rounds, matches and placings, keyed for assembly."""
    people = {
        row["aai_id"]: row
        for row in fetch_all("""
            select aai_id, display_name, state_association, gender,
                   date_of_birth
            from athletes where aai_id is not null and aai_id <> ''
        """)
    }

    rounds: dict[tuple[str, CategoryKey], list[Round]] = defaultdict(list)
    for row in fetch_all("""
        select aai_id, archive, competition_name, competition_date,
               competition_class, bow_style, gender, distance_m, age_level,
               rank, entries, total
        from v_archer_qualification
        where total is not null and total > 0 and competition_date is not null
    """):
        key = (row["aai_id"], _key(row["bow_style"], row["gender"],
                                   row["distance_m"]))
        rounds[key].append(Round(
            day=row["competition_date"], total=int(row["total"]),
            archive=str(row["archive"]),
            competition=str(row["competition_name"]),
            competition_class=str(row["competition_class"] or ""),
            rank=row["rank"], entries=row["entries"],
            age_level=str(row["age_level"] or ""),
        ))

    matches: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for row in fetch_all("""
        select aai_id, bow_style, gender, archive, competition_name,
               competition_date, round, scoring, score_for, score_against,
               opponent_name, opponent_noc, won, went_to_shoot_off
        from v_archer_matches
    """):
        matches[(row["aai_id"], row["bow_style"],
                 row["gender"])].append(dict(row))

    # The seed comes from the archer's own qualification round at the same
    # competition. `v_archer_placings` carries where they finished but not
    # where they started, and the difference between the two is the only
    # measure here of whether qualification form survives the bracket.
    seeds: dict[tuple[str, str, str], int] = {}
    for row in fetch_all("""
        select aai_id, competition_name, competition_date, rank
        from v_archer_qualification where rank is not null
    """):
        key = (row["aai_id"], str(row["competition_name"]),
               str(row["competition_date"]))
        seeds.setdefault(key, int(row["rank"]))

    placings: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for row in fetch_all("""
        select p.aai_id, p.bow_style, p.gender, p.archive, p.competition_name,
               p.competition_date, p.position, p.medal
        from v_archer_placings p
    """):
        entry = dict(row)
        entry["seed"] = seeds.get((row["aai_id"], str(row["competition_name"]),
                                   str(row["competition_date"])))
        placings[(row["aai_id"], row["bow_style"],
                  row["gender"])].append(entry)

    return rounds, matches, placings, people
