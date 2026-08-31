"""The athlete performance model: what the archive can defensibly say.

Everything here is computed per **athlete and category**, never per athlete
alone. A 70m recurve total and a 50m compound total are different measurements
of different events, and an average across them describes nobody. The category
key is `(bow_style, gender, distance_m)`; age level is carried alongside for
peer comparison but does not split the key, because an archer who moves from
junior to senior is still shooting the same round at the same distance.

**Three rules govern every number below.**

*Sample size travels with the estimate.* Every metric carries the `n` it was
computed from, and the API surfaces it. A 100% win rate over two matches is not
a 75% win rate over forty, and a system for talent identification that blurs
that distinction is worse than no system.

*Small samples are pulled toward the category.* A single 690 does not make an
archer a 690 archer. Shrinkage is applied to the level estimate so a two-round
archer is not ranked above a twenty-round archer on one good day, and the
strength of the shrink is reported.

*Nothing is invented.* Where the archive cannot answer, the metric is `None`
and the interface says so rather than substituting a plausible number.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from datetime import date

__all__ = [
    "Round", "Level", "Form", "Development", "Consistency", "MatchPlay",
    "CategoryProfile", "build_profile", "SHRINK_STRENGTH", "MIN_ROUNDS",
]

#: Rounds needed before a level estimate is reported without heavy caveat.
#: Four is the project's own convention - the qualification analysis is built
#: on a best-4 and a recent-4 - and it is the smallest number that survives one
#: bad day.
MIN_ROUNDS = 4

#: How hard a small sample is pulled toward its category mean, in rounds. At
#: `k` rounds an archer's own mean carries half the weight. Set to the same 4:
#: it makes a single round count for a fifth of the estimate rather than all of
#: it, and by a dozen rounds the prior has faded to noise.
SHRINK_STRENGTH = 4.0

#: Matches needed before a win rate is reported as a rate rather than a tally.
MIN_MATCHES = 6

#: A match decided by this margin or less, in either scoring system, is treated
#: as close. Recurve set play is out of 6, so one set point is the unit of
#: closeness; compound is a total out of 150, where two points is a single
#: arrow's difference.
CLOSE_RECURVE = 2
CLOSE_COMPOUND = 3


@dataclass(slots=True)
class Round:
    """One qualification round, as the archive holds it."""

    day: date
    total: int
    archive: str
    competition: str
    competition_class: str
    rank: int | None = None
    entries: int | None = None
    age_level: str = ""

    @property
    def rank_fraction(self) -> float | None:
        """Where in the field this round placed, 0 best and 1 worst."""
        if not self.rank or not self.entries or self.entries < 2:
            return None
        return (self.rank - 1) / (self.entries - 1)


@dataclass(slots=True)
class Level:
    """How good the archer is, on the evidence available."""

    rounds: int
    best: int | None = None
    best_four: float | None = None
    recent_four: float | None = None
    season_mean: float | None = None
    career_mean: float | None = None
    #: The category mean the estimate is pulled toward, and the result.
    prior: float | None = None
    shrunk: float | None = None
    #: 0 when the estimate is all prior, 1 when it is all the archer's own.
    own_weight: float = 0.0

    @property
    def headline(self) -> float | None:
        """The single number to lead with: recent form, shrunk for sample."""
        return self.shrunk if self.shrunk is not None else self.recent_four


@dataclass(slots=True)
class Form:
    """Recent performance against the archer's own baseline."""

    index: float | None = None          # recent-4 minus best-4
    momentum: float | None = None       # last 3 minus previous 3
    rounds_recent: int = 0
    last_round: date | None = None
    days_since: int | None = None


#: A window shorter than this is not annualised. Quoting "points per year"
#: from eight months of data extrapolates a third of the answer, and on a
#: developing junior - who really did gain 109 points in those eight months -
#: it produced +125 a year, which no archer has ever done on a 720 round.
MIN_MONTHS_TO_ANNUALISE = 12.0


@dataclass(slots=True)
class Development:
    """Direction and rate of change, estimated robustly.

    The slope is Theil-Sen - the median of the slopes between every pair of
    rounds - rather than least squares. A young archer's first recorded
    competition is often far below everything that follows, and least squares
    pivots on exactly that point: it is the single most influential round in
    the fit and the least representative. The median pair is unmoved by it.

    `r_squared` still comes from the least-squares line and is reported only as
    a measure of how tidy the trend is, never as the trend itself.
    """

    slope_per_year: float | None = None
    r_squared: float | None = None
    rounds: int = 0
    months: float = 0.0
    change_12m: float | None = None
    change_24m: float | None = None
    #: Observed change across the whole record - first rounds to last, not
    #: extrapolated. Always available where there are rounds either side.
    change_observed: float | None = None

    @property
    def is_meaningful(self) -> bool:
        """Whether a per-year rate can be quoted at all.

        Six rounds spanning a full year. Below that the observed change is
        still reported - it happened - but it is not turned into a rate.
        """
        return (self.rounds >= 6
                and self.months >= MIN_MONTHS_TO_ANNUALISE
                and self.slope_per_year is not None)


@dataclass(slots=True)
class Consistency:
    """How repeatable the archer's scoring is."""

    sd: float | None = None
    cv: float | None = None             # sd / mean, as a percentage
    iqr: float | None = None
    rounds: int = 0

    @property
    def index(self) -> float | None:
        """0-100, higher is steadier. Built from the coefficient of variation.

        CV rather than raw SD, because a 2-point spread means something
        different at 690 than at 500. The scale is calibrated on this corpus:
        a CV of 1% is exceptional and 5% is erratic.
        """
        if self.cv is None:
            return None
        return max(0.0, min(100.0, 100.0 * (1.0 - (self.cv - 1.0) / 4.0)))


@dataclass(slots=True)
class MatchPlay:
    """What the archer does once the bracket starts."""

    matches: int = 0
    wins: int = 0
    losses: int = 0
    close_matches: int = 0
    close_wins: int = 0
    shoot_offs: int = 0
    shoot_off_wins: int = 0
    best_finish: int | None = None
    medals: dict[str, int] = field(default_factory=dict)
    #: Qualification seed minus final position, averaged. Positive means the
    #: archer finishes above where qualification placed them.
    rank_conversion: float | None = None
    conversions: int = 0

    @property
    def win_rate(self) -> float | None:
        decided = self.wins + self.losses
        return self.wins / decided if decided >= MIN_MATCHES else None

    @property
    def close_win_rate(self) -> float | None:
        return (self.close_wins / self.close_matches
                if self.close_matches >= MIN_MATCHES else None)

    @property
    def shoot_off_rate(self) -> float | None:
        return (self.shoot_off_wins / self.shoot_offs
                if self.shoot_offs >= 3 else None)


@dataclass(slots=True)
class CategoryProfile:
    """One archer in one category, fully described."""

    aai_id: str
    name: str
    state: str
    bow_style: str
    gender: str
    distance_m: int | None
    age_level: str
    date_of_birth: date | None
    age: float | None

    level: Level = field(default_factory=lambda: Level(rounds=0))
    form: Form = field(default_factory=Form)
    development: Development = field(default_factory=Development)
    consistency: Consistency = field(default_factory=Consistency)
    match_play: MatchPlay = field(default_factory=MatchPlay)

    rounds: list[Round] = field(default_factory=list)
    international_rounds: int = 0
    competitions: int = 0

    @property
    def category(self) -> str:
        distance = f"{self.distance_m}m" if self.distance_m else "?"
        return f"{self.bow_style} {self.gender} {distance}"

    @property
    def has_international(self) -> bool:
        return self.international_rounds > 0


def _ols(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Slope and r-squared for `(x, y)`, or None when x does not vary."""
    if len(points) < 3:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx <= 0:
        return None
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in points)
    slope = sxy / sxx
    syy = sum((y - mean_y) ** 2 for y in ys)
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else 0.0
    return slope, r2


def _theil_sen(points: list[tuple[float, float]]) -> float | None:
    """The median slope between every pair of rounds.

    Resistant to the one anomalous round that drags a least-squares line - a
    first competition well below an archer's later level, or a single bad day.
    Quadratic in the number of rounds, which is nothing at this size: the
    busiest archer in the corpus has 61.
    """
    if len(points) < 3:
        return None
    slopes = []
    for i in range(len(points)):
        x1, y1 = points[i]
        for j in range(i + 1, len(points)):
            x2, y2 = points[j]
            if x2 != x1:
                slopes.append((y2 - y1) / (x2 - x1))
    if not slopes:
        return None
    return round(statistics.median(slopes), 1)


def _level(rounds: list[Round], prior: float | None) -> Level:
    """Current standard, with a small sample pulled toward its category."""
    totals = [r.total for r in rounds]
    level = Level(rounds=len(totals))
    if not totals:
        return level

    ordered = sorted(rounds, key=lambda r: r.day)
    level.best = max(totals)
    level.career_mean = round(statistics.fmean(totals), 1)
    level.best_four = round(statistics.fmean(sorted(totals, reverse=True)[:4]), 1)
    recent = [r.total for r in ordered[-4:]]
    level.recent_four = round(statistics.fmean(recent), 1)

    latest_season = ordered[-1].day.year
    season = [r.total for r in rounds if r.day.year == latest_season]
    if season:
        level.season_mean = round(statistics.fmean(season), 1)

    # Shrinkage on the recent-four, which is what the headline reports.
    #
    # Weighted on the archer's *whole* record, not on the size of the recent
    # window. The window is four rounds for everybody, so weighting on it gave
    # every archer the same half-and-half pull and dragged a 34-round archer
    # fourteen points toward the category mean. What the shrink is guarding
    # against is one good day standing in for a career, and the evidence
    # against that is how many rounds the archer has shot in total.
    if prior is not None:
        n = len(totals)
        weight = n / (n + SHRINK_STRENGTH)
        level.prior = round(prior, 1)
        level.own_weight = round(weight, 3)
        level.shrunk = round(weight * level.recent_four + (1 - weight) * prior, 1)
    else:
        level.own_weight = 1.0
        level.shrunk = level.recent_four
    return level


def _form(rounds: list[Round], level: Level, today: date) -> Form:
    ordered = sorted(rounds, key=lambda r: r.day)
    form = Form(rounds_recent=min(4, len(ordered)))
    if not ordered:
        return form
    form.last_round = ordered[-1].day
    form.days_since = (today - ordered[-1].day).days
    if level.recent_four is not None and level.best_four is not None:
        form.index = round(level.recent_four - level.best_four, 1)
    if len(ordered) >= 6:
        last3 = statistics.fmean(r.total for r in ordered[-3:])
        prev3 = statistics.fmean(r.total for r in ordered[-6:-3])
        form.momentum = round(last3 - prev3, 1)
    return form


def _development(rounds: list[Round], today: date) -> Development:
    ordered = sorted(rounds, key=lambda r: r.day)
    dev = Development(rounds=len(ordered))
    if len(ordered) < 3:
        return dev

    span_days = (ordered[-1].day - ordered[0].day).days
    dev.months = round(span_days / 30.44, 1)
    points = [((r.day - ordered[0].day).days / 365.25, float(r.total))
              for r in ordered]

    dev.slope_per_year = _theil_sen(points)
    fit = _ols(points)
    if fit is not None:
        dev.r_squared = round(fit[1], 3)

    # What actually happened, first rounds against last, with no extrapolation.
    if len(ordered) >= 4:
        opening = statistics.fmean(r.total for r in ordered[:3])
        closing = statistics.fmean(r.total for r in ordered[-3:])
        dev.change_observed = round(closing - opening, 1)

    for months, attr in ((12, "change_12m"), (24, "change_24m")):
        cutoff = date(today.year - months // 12, today.month, 1)
        window = [r for r in ordered if r.day >= cutoff]
        earlier = [r for r in ordered if r.day < cutoff]
        if len(window) >= 2 and len(earlier) >= 2:
            after = statistics.fmean(r.total for r in window[-4:])
            before = statistics.fmean(r.total for r in earlier[-4:])
            setattr(dev, attr, round(after - before, 1))
    return dev


def _consistency(rounds: list[Round]) -> Consistency:
    totals = [r.total for r in sorted(rounds, key=lambda r: r.day)][-12:]
    out = Consistency(rounds=len(totals))
    if len(totals) < 3:
        return out
    mean = statistics.fmean(totals)
    out.sd = round(statistics.stdev(totals), 1)
    if mean > 0:
        out.cv = round(100.0 * out.sd / mean, 2)
    ordered = sorted(totals)
    half = len(ordered) // 2
    lower = statistics.median(ordered[:half])
    upper = statistics.median(ordered[-half:])
    out.iqr = round(upper - lower, 1)
    return out


def build_profile(*, aai_id: str, name: str, state: str, bow_style: str,
                  gender: str, distance_m: int | None, age_level: str,
                  date_of_birth: date | None, rounds: list[Round],
                  matches: list[dict], placings: list[dict],
                  prior: float | None, today: date) -> CategoryProfile:
    """Assemble one archer's category profile from their own rows."""
    age = None
    if date_of_birth is not None:
        age = round((today - date_of_birth).days / 365.25, 1)

    profile = CategoryProfile(
        aai_id=aai_id, name=name, state=state, bow_style=bow_style,
        gender=gender, distance_m=distance_m, age_level=age_level,
        date_of_birth=date_of_birth, age=age, rounds=rounds,
    )
    # Case-folded: the view spells it "International".
    profile.international_rounds = sum(
        1 for r in rounds if r.archive.casefold() == "international")
    profile.competitions = len({r.competition for r in rounds})

    profile.level = _level(rounds, prior)
    profile.form = _form(rounds, profile.level, today)
    profile.development = _development(rounds, today)
    profile.consistency = _consistency(rounds)
    profile.match_play = _match_play(matches, placings, bow_style)
    return profile


def _match_play(matches: list[dict], placings: list[dict],
                bow_style: str) -> MatchPlay:
    """Bracket record, read in the scoring system the match was shot under.

    Recurve is set points and compound is a total, so "close" cannot be one
    number. The match's own `scoring` column decides, falling back to the
    archer's bow style where the archive does not say.
    """
    play = MatchPlay()
    for row in matches:
        won = row.get("won")
        if won is None:
            continue
        play.matches += 1
        if won:
            play.wins += 1
        else:
            play.losses += 1

        if row.get("went_to_shoot_off"):
            play.shoot_offs += 1
            if won:
                play.shoot_off_wins += 1

        here, there = row.get("score_for"), row.get("score_against")
        if here is None or there is None:
            continue
        scoring = (row.get("scoring") or "").lower()
        compound = "total" in scoring or (not scoring and bow_style == "Compound")
        limit = CLOSE_COMPOUND if compound else CLOSE_RECURVE
        if abs(here - there) <= limit:
            play.close_matches += 1
            if won:
                play.close_wins += 1

    positions = [p["position"] for p in placings if p.get("position")]
    if positions:
        play.best_finish = min(positions)
    for placing in placings:
        medal = placing.get("medal")
        if medal:
            play.medals[medal] = play.medals.get(medal, 0) + 1

    deltas = [p["seed"] - p["position"] for p in placings
              if p.get("seed") and p.get("position")]
    if deltas:
        play.conversions = len(deltas)
        play.rank_conversion = round(statistics.fmean(deltas), 1)
    return play
