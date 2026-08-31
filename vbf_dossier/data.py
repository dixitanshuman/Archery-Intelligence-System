"""What the dossier knows about each squad member.

**Why this re-groups what `archery_intel` already computed.** The intelligence
layer keys a profile on ``(bow_style, gender, distance)``, which is the right
unit for *comparison* - a score means nothing except against others shot at the
same distance with the same bow. It is the wrong unit for a *dossier*, because
an archer who moved from Junior to Senior has one 70 m recurve profile there and
two separate stories here. The federation reads these pages by age section, so
the rounds are split by ``age_level`` and a profile is built per section.

The comparison pool is deliberately *not* split the same way. A junior's 70 m
score is still measured against every 70 m score in the archive: that is what
makes "top 10% of the world field" mean anything, and `score_talent` already
carries an age-adjusted component so that a young archer is not punished for
being young.

Nothing here recomputes an archer's numbers by hand. `build_profile` and
`score_talent` are the ones the web interface uses, so a dossier cannot
disagree with the screen a coach checks it against.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from analysis.sources import VBF_PROFILE_SPEC, read_sheet, resolve_sources
from archery_intel.analytics.metrics import CategoryProfile, Round, build_profile
from archery_intel.analytics.talent import TalentScore, score_talent
from archery_intel.data import Field, archive
from config import Settings
from database.connection import fetch_all
from reporting.squad import load_squad

__all__ = ["Segment", "Dossier", "MatchStats", "load_squad_dossiers"]

#: Age sections, worst-to-best reading order on the page.
LEVEL_ORDER = {"Sub Junior": 1, "Junior": 2, "Senior": 3}


@dataclass(slots=True)
class MatchStats:
    """Head-to-head record in one bow style and age section.

    Kept apart from `CategoryProfile.match_play`, which the intelligence layer
    computes across every age section at once. A dossier that showed a senior's
    win rate on a junior page would be quietly wrong.
    """

    matches: int = 0
    wins: int = 0
    losses: int = 0
    shoot_offs: int = 0
    competitions: int = 0
    #: Round robin only. See :func:`_round_robin`.
    arrow_average: float | None = None
    rr_matches: int = 0
    rr_won: int = 0

    @property
    def win_rate(self) -> float | None:
        decided = self.wins + self.losses
        return 100.0 * self.wins / decided if decided else None

    @property
    def rr_win_rate(self) -> float | None:
        return 100.0 * self.rr_won / self.rr_matches if self.rr_matches else None


@dataclass(slots=True)
class Segment:
    """One archer, one bow style, one age section - a block on the page."""

    bow_style: str
    age_level: str
    distance_m: int | None
    profile: CategoryProfile
    talent: TalentScore
    stats: MatchStats
    field: Field
    #: The 90th percentile of the world field in this category.
    world_top: float | None = None
    world_median: float | None = None
    #: Benchmark category code - carries the distance (50/60/70 m).
    category_code: str = ""
    national: "ArchiveBlock" = None          # type: ignore[assignment]
    international: "ArchiveBlock" = None     # type: ignore[assignment]
    combined: "ArchiveBlock" = None          # type: ignore[assignment]

    @property
    def title(self) -> str:
        distance = f"{self.distance_m} m" if self.distance_m else ""
        return f"{self.age_level} · {self.bow_style} {distance}".strip()

    @property
    def rounds(self) -> int:
        return self.profile.level.rounds

    @property
    def competitions(self) -> int:
        return self.profile.competitions

    @property
    def span(self) -> str:
        days = sorted(r.day for r in self.profile.rounds)
        if not days:
            return ""
        if days[0].year == days[-1].year:
            return str(days[0].year)
        return f"{days[0].year}–{days[-1].year}"


@dataclass(slots=True)
class Dossier:
    """Everything one page shows."""

    aai_id: str
    name: str
    state: str
    gender: str
    date_of_birth: date | None
    age: int | None
    segments: list[Segment] = field(default_factory=list)
    #: Set when the squad member has no result anywhere in the archive.
    absent_reason: str = ""

    @property
    def has_data(self) -> bool:
        return bool(self.segments)

    @property
    def bow_styles(self) -> list[str]:
        return sorted({s.bow_style for s in self.segments})

    @property
    def total_competitions(self) -> int:
        """Distinct competitions across every section - never their sum.

        One competition can supply a Junior round and a Senior round, and
        adding the per-section counts would report it twice.
        """
        names = {r.competition for s in self.segments for r in s.profile.rounds}
        return len(names)

    @property
    def total_rounds(self) -> int:
        return sum(s.rounds for s in self.segments)

    @property
    def international_rounds(self) -> int:
        return sum(s.profile.international_rounds for s in self.segments)

    @property
    def headline(self) -> Segment | None:
        """The section the page leads with: most rounds, then most senior."""
        scored = [s for s in self.segments if s.talent.index is not None]
        pool = scored or self.segments
        return max(pool, key=lambda s: (s.rounds,
                                        LEVEL_ORDER.get(s.age_level, 0))) if pool else None


# ---------------------------------------------------------------------------
# Match play, per age section
# ---------------------------------------------------------------------------


def _elimination(ids: list[str]) -> dict[tuple[str, str, str], MatchStats]:
    """Bracket record keyed by ``(aai_id, bow_style, age_level)``.

    A match with no score on either side is excluded from the win rate: those
    are byes and unplayed charts, and counting a bye as a win would inflate
    every compound archer's record. See the bye rule in the archive notes.
    """
    rows = fetch_all("""
        select a.aai_id, e.bow_style, e.age_level,
               m.winner_athlete_id, a.athlete_id,
               m.score_1, m.score_2, m.went_to_shoot_off,
               e.competition_id
        from athletes a
        join elimination_matches m
          on a.athlete_id in (m.athlete1_id, m.athlete2_id)
        join events e on e.event_id = m.event_id
        where a.aai_id = any(%(ids)s)
    """, {"ids": ids})

    out: dict[tuple[str, str, str], MatchStats] = defaultdict(MatchStats)
    comps: dict[tuple[str, str, str], set] = defaultdict(set)
    for r in rows:
        if r["score_1"] is None and r["score_2"] is None:
            continue                                    # bye or unplayed chart
        key = (r["aai_id"], r["bow_style"], r["age_level"])
        s = out[key]
        s.matches += 1
        comps[key].add(r["competition_id"])
        if r["went_to_shoot_off"]:
            s.shoot_offs += 1
        if r["winner_athlete_id"] is not None:
            if r["winner_athlete_id"] == r["athlete_id"]:
                s.wins += 1
            else:
                s.losses += 1
    for key, seen in comps.items():
        out[key].competitions = len(seen)
    return out


def _round_robin(ids: list[str]) -> dict[tuple[str, str, str], tuple[float | None, int, int]]:
    """Arrow average and record from round robin, keyed as above.

    **This is the only place a recurve arrow average can come from.** A recurve
    elimination match is scored in set points - a 6-4 says nothing about arrow
    quality - whereas round robin records the arrows themselves. Compound
    elimination carries totals and could in principle yield an average, but it
    is taken from the same source here so that the number on a compound page
    and the number on a recurve page mean the same thing.
    """
    rows = fetch_all("""
        select a.aai_id, e.bow_style, e.age_level,
               r.arrow_average, r.won
        from athletes a
        join round_robin_matches r on r.athlete_id = a.athlete_id
        join events e on e.event_id = r.event_id
        where a.aai_id = any(%(ids)s)
    """, {"ids": ids})

    bucket: dict[tuple[str, str, str], list] = defaultdict(list)
    for r in rows:
        bucket[(r["aai_id"], r["bow_style"], r["age_level"])].append(r)

    out = {}
    for key, group in bucket.items():
        averages = [float(g["arrow_average"]) for g in group
                    if g["arrow_average"] is not None]
        won = sum(1 for g in group if g["won"])
        mean = sum(averages) / len(averages) if averages else None
        out[key] = (mean, len(group), won)
    return out


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------


def _roster() -> list[dict]:
    paths = Settings.from_env().paths
    search = (paths.project_root / "Results", paths.project_root)
    source = resolve_sources(search, (VBF_PROFILE_SPEC,))["vbf_profiles"]
    return read_sheet(source)


def load_squad_dossiers() -> list[Dossier]:
    """One dossier per squad member, in roster order."""
    rows = _roster()
    roster = load_squad(rows)
    ids = sorted(roster.ids)

    arc = archive()
    bench = _benchmark_rows()
    codes = _category_codes()
    elim = _elimination(ids)
    rr = _round_robin(ids)
    today = arc.today or date.today()

    dossiers: list[Dossier] = []
    for row in rows:
        aai_id = str(row.get("aai_member_id") or "").strip()
        member = roster.get(aai_id) if hasattr(roster, "get") else None
        name = str(row.get("player_name") or "").strip()
        dob = row.get("dob")
        if isinstance(dob, str) and dob:
            try:
                dob = date.fromisoformat(dob[:10])
            except ValueError:
                dob = None
        elif not isinstance(dob, date):
            dob = None

        dossier = Dossier(
            aai_id=aai_id,
            name=_titlecase(name),
            state=str(row.get("state_association") or "").strip(),
            gender=str(row.get("gender") or "").strip(),
            date_of_birth=dob,
            age=int(row["age"]) if row.get("age") else None,
        )

        for profile in arc.profiles.get(aai_id, []):
            by_level: dict[str, list[Round]] = defaultdict(list)
            for rnd in profile.rounds:
                by_level[rnd.age_level or profile.age_level].append(rnd)

            key = (profile.bow_style, profile.gender, profile.distance_m)
            stats_field = arc.fields.get(key, Field())

            for age_level, own in by_level.items():
                if not own:
                    continue
                rebuilt = build_profile(
                    aai_id=aai_id, name=profile.name, state=profile.state,
                    bow_style=profile.bow_style, gender=profile.gender,
                    distance_m=profile.distance_m, age_level=age_level,
                    date_of_birth=profile.date_of_birth,
                    rounds=sorted(own, key=lambda r: r.day),
                    matches=[], placings=[],          # supplied by MatchStats
                    prior=stats_field.national_mean, today=today,
                )
                mkey = (aai_id, profile.bow_style, age_level)
                estats = elim.get(mkey, MatchStats())
                mean, played, won = rr.get(mkey, (None, 0, 0))
                stats = MatchStats(
                    matches=estats.matches, wins=estats.wins,
                    losses=estats.losses, shoot_offs=estats.shoot_offs,
                    competitions=estats.competitions,
                    arrow_average=mean, rr_matches=played, rr_won=won,
                )
                code = codes.get(
                    (profile.bow_style, profile.gender,
                     _AGE_BAND.get(age_level, "")))
                own_rounds = rebuilt.rounds
                dossier.segments.append(Segment(
                    bow_style=profile.bow_style, age_level=age_level,
                    distance_m=profile.distance_m, profile=rebuilt,
                    talent=score_talent(rebuilt, stats_field),
                    stats=stats, field=stats_field,
                    world_top=stats_field.quantile(0.90, "international"),
                    world_median=stats_field.quantile(0.50, "international"),
                    category_code=code or "",
                    national=_block("national", own_rounds, code, bench),
                    international=_block("international", own_rounds, code, bench),
                    combined=_block_all(own_rounds, code, bench),
                ))

        dossier.segments.sort(
            key=lambda s: (s.bow_style, LEVEL_ORDER.get(s.age_level, 9)))
        if not dossier.segments:
            dossier.absent_reason = (
                "No qualification round, bracket match or round robin appears "
                "under this registration number anywhere in the archive.")
        dossiers.append(dossier)

    return dossiers


def _titlecase(name: str) -> str:
    """Roster names arrive in every case; the page uses one.

    Kept deliberately simple - no particle handling - because the corpus is
    Indian names where the naive rule is right, and a clever rule that is
    wrong on one page is worse than a plain one that is right on all of them.
    """
    return " ".join(part.capitalize() for part in name.split())


# ---------------------------------------------------------------------------
# Benchmark points: Potential, Average, Form and Final, each out of 100
# ---------------------------------------------------------------------------
#
# These are the federation's own tables - `benchmark_anchors`, keyed by a
# category code that carries the distance (60 m for U-18 recurve, 70 m for U-21
# and senior recurve, 50 m for every compound category). Each measure has its
# own anchor set, because the score that is worth 100 as a *best-four average*
# is not the score worth 100 as a *career average*. Scoring all three against
# one measure's anchors would flatter Form and punish Average.

from analysis.scoring import (BenchmarkRow, MEASURES, score_to_points)

#: Age section on a result -> the age band the benchmark tables use.
_AGE_BAND = {"Sub Junior": "U-18", "Junior": "U-21", "Senior": "21 or above"}


@dataclass(slots=True)
class Measured:
    """One measure: the score itself, and what it is worth out of 100."""

    score: float | None = None
    points: float | None = None


@dataclass(slots=True)
class ArchiveBlock:
    """One archive - national or international - inside one section."""

    archive: str
    rounds: int = 0
    competitions: int = 0
    best: int | None = None
    potential: Measured = field(default_factory=Measured)
    average: Measured = field(default_factory=Measured)
    form: Measured = field(default_factory=Measured)
    final_points: float | None = None
    first: date | None = None
    last: date | None = None

    @property
    def has_data(self) -> bool:
        return self.rounds > 0


def _benchmark_rows() -> dict[str, BenchmarkRow]:
    """``"RU18M|P"`` -> its anchors, straight from the database."""
    grouped: dict[str, dict[float, float]] = defaultdict(dict)
    for row in fetch_all("select category_code, measure, anchor, score "
                         "from benchmark_anchors"):
        key = f"{row['category_code']}|{row['measure']}"
        grouped[key][float(row["anchor"])] = float(row["score"])

    out: dict[str, BenchmarkRow] = {}
    for key, anchors in grouped.items():
        try:
            out[key] = BenchmarkRow.from_mapping(key, anchors)
        except ValueError:
            continue                      # a defective row scores nobody
    return out


def _category_codes() -> dict[tuple[str, str, str], str]:
    """``(bow_style, gender, age_band)`` -> the benchmark category code."""
    return {
        (r["bow_style"], r["gender"], r["age_band"]): r["category_code"]
        for r in fetch_all("select category_code, bow_style, gender, age_band "
                           "from benchmark_categories")
    }


def _measure(scores_newest_first: list[float], code: str | None,
             rows: dict[str, BenchmarkRow]) -> tuple[Measured, Measured, Measured,
                                                     float | None]:
    """Potential, Average, Form and their equal-weight Final.

    Potential is the mean of the best four, Form the mean of the latest four,
    Average the mean of all - the project's own definitions, not new ones. With
    fewer than four rounds each falls back to every round available, so a new
    archer gets real numbers rather than blanks.
    """
    from statistics import fmean
    if not scores_newest_first:
        return Measured(), Measured(), Measured(), None

    values = {
        "P": fmean(sorted(scores_newest_first, reverse=True)[:4]),
        "A": fmean(scores_newest_first),
        "F": fmean(scores_newest_first[:4]),
    }
    out: dict[str, Measured] = {}
    for measure_code, _label in MEASURES:
        row = rows.get(f"{code}|{measure_code}") if code else None
        score = values[measure_code]
        out[measure_code] = Measured(
            score=score,
            points=score_to_points(score, row) if row else None)

    earned = [m.points for m in out.values() if m.points is not None]
    final = fmean(earned) if earned else None
    return out["P"], out["A"], out["F"], final


def _block(archive: str, rounds: list[Round], code: str | None,
           rows: dict[str, BenchmarkRow]) -> ArchiveBlock:
    own = [r for r in rounds if r.archive.casefold() == archive.casefold()]
    block = ArchiveBlock(archive=archive)
    if not own:
        return block
    ordered = sorted(own, key=lambda r: r.day, reverse=True)
    block.rounds = len(own)
    block.competitions = len({r.competition for r in own})
    block.best = max(r.total for r in own)
    block.first = min(r.day for r in own)
    block.last = max(r.day for r in own)
    p, a, f, final = _measure([float(r.total) for r in ordered], code, rows)
    block.potential, block.average, block.form, block.final_points = p, a, f, final
    return block


def _block_all(rounds: list[Round], code: str | None,
               rows: dict[str, BenchmarkRow]) -> ArchiveBlock:
    """Both archives together - the section's overall standing."""
    block = ArchiveBlock(archive="combined")
    if not rounds:
        return block
    ordered = sorted(rounds, key=lambda r: r.day, reverse=True)
    block.rounds = len(rounds)
    block.competitions = len({r.competition for r in rounds})
    block.best = max(r.total for r in rounds)
    block.first, block.last = ordered[-1].day, ordered[0].day
    p, a, f, final = _measure([float(r.total) for r in ordered], code, rows)
    block.potential, block.average, block.form, block.final_points = p, a, f, final
    return block
