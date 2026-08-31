"""Talent identification: what the archive can say about future potential.

**This does not predict anything.** No archer in this corpus has been followed
from junior to Olympian inside the data, so there is no validated model of who
becomes elite, and a number presented as "probability of making the team" would
be invention dressed as analysis. What the archive *can* support is a
structured comparison: how good is this archer now, how good for their age, how
fast are they moving, and how far is the standard they are moving toward.

The index below is a **weighted composite of those observable things**, and
every component is reported alongside it. A coach who disagrees with the
weighting can read the parts. A coach who wants to know why an archer scores 84
gets the seven numbers that produced it.

**Why these weights.** Age-adjusted standard carries the most, because it is
the only component that separates a good archer from a young archer who will
become one. Development is next, because trajectory at seventeen tells you more
than a total at seventeen. Current standard matters but is deliberately not
dominant - ranking by it reproduces the national ranking, which the federation
already has and which is precisely what talent identification is meant to look
past. Consistency, match play and international proximity refine rather than
drive.

Every component is scored 0-100 so the composite is readable, and each carries
the sample it rests on. Where a component cannot be computed the weight is
redistributed across the rest rather than scored as zero - an archer who has
never shot abroad is not thereby a worse prospect, they are simply unmeasured
on that axis.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from archery_intel.analytics.metrics import CategoryProfile

__all__ = [
    "Component", "TalentScore", "score_talent", "classify", "WEIGHTS",
    "ordinal",
    "CLASSIFICATIONS",
]

#: What each dimension contributes. They sum to 1 before redistribution.
WEIGHTS: dict[str, float] = {
    "age_standard": 0.26,      # how good for their age, against the world
    "development": 0.22,       # rate of improvement
    "current": 0.18,           # raw standard now
    "proximity": 0.14,         # distance to international level
    "consistency": 0.08,       # repeatability
    "match_play": 0.07,        # does qualification transfer to the bracket
    "exposure": 0.05,          # evidence beyond the domestic circuit
}

#: An archer needs this much evidence before the index is offered at all.
MIN_ROUNDS_FOR_INDEX = 4


@dataclass(slots=True)
class Component:
    """One dimension of the index, with what it was computed from."""

    key: str
    label: str
    score: float | None
    weight: float
    detail: str = ""
    sample: int = 0

    @property
    def available(self) -> bool:
        return self.score is not None


@dataclass(slots=True)
class TalentScore:
    """The composite, its parts, and how far to trust it."""

    index: float | None
    components: list[Component] = field(default_factory=list)
    classification: str = ""
    reasons: list[str] = field(default_factory=list)
    confidence: str = "limited"
    rounds: int = 0
    #: Fraction of the weighting that could actually be computed.
    coverage: float = 0.0

    def explain(self) -> list[dict]:
        return [
            {"key": c.key, "label": c.label, "score": c.score,
             "weight": round(c.weight, 3), "detail": c.detail,
             "sample": c.sample}
            for c in self.components
        ]


def ordinal(value: float | None) -> str:
    """``1st``, ``2nd``, ``72nd``, ``11th``. Printed on reports and on screen,
    where "72th percentile" undermines every figure beside it."""
    if value is None:
        return "—"
    n = int(round(value))
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _scale(value: float | None, low: float, high: float) -> float | None:
    """Put a raw measure on 0-100 against a floor and a ceiling."""
    if value is None:
        return None
    if high == low:
        return None
    return round(max(0.0, min(100.0, 100.0 * (value - low) / (high - low))), 1)


def _confidence(rounds: int, months: float) -> str:
    """How much the archive actually knows about this archer.

    Reported on every index, because talent identification is exactly where a
    thin record does the most damage: a promising two-round archer and a
    promising twenty-round archer should not be read the same way.
    """
    if rounds >= 12 and months >= 12:
        return "strong"
    if rounds >= 6 and months >= 6:
        return "moderate"
    return "limited"


def score_talent(profile: CategoryProfile, field_stats) -> TalentScore:
    """Score one archer in one category. `field_stats` is their category Field."""
    level = profile.level
    out = TalentScore(index=None, rounds=level.rounds)
    if level.rounds < MIN_ROUNDS_FOR_INDEX or level.headline is None:
        out.classification = "INSUFFICIENT DATA"
        out.reasons.append(
            f"{level.rounds} qualification "
            f"{'round' if level.rounds == 1 else 'rounds'} on record; at "
            f"least {MIN_ROUNDS_FOR_INDEX} are needed before an index is "
            f"offered.")
        return out

    standard = level.headline
    components: list[Component] = []

    # -- how good for their age, against the world ------------------------
    age_pct = field_stats.age_percentile(standard, profile.age, "international")
    national_age_pct = field_stats.age_percentile(standard, profile.age,
                                                  "national")
    detail = ""
    if age_pct is not None:
        detail = (f"{ordinal(age_pct)} percentile among international archers aged "
                  f"{int(profile.age)}" if profile.age else "")
    elif national_age_pct is not None:
        age_pct = national_age_pct
        detail = (f"{ordinal(age_pct)} percentile among Indian archers aged "
                  f"{int(profile.age)} (no international age band available)")
    components.append(Component(
        "age_standard", "Age-adjusted standard", age_pct,
        WEIGHTS["age_standard"], detail))

    # -- development -------------------------------------------------------
    dev = profile.development
    slope = dev.slope_per_year if dev.is_meaningful else None
    # A gain of 15 points a year is exceptional; losing 5 is a clear decline.
    components.append(Component(
        "development", "Development rate", _scale(slope, -5.0, 15.0),
        WEIGHTS["development"],
        (f"{slope:+.1f} points per year over {dev.months:.0f} months "
         f"({dev.rounds} rounds, r²={dev.r_squared})" if slope is not None
         else f"not enough spread to fit a trend "
              f"({dev.rounds} rounds over {dev.months:.0f} months)"),
        dev.rounds))

    # -- current standard --------------------------------------------------
    national_pct = field_stats.percentile_of(standard, "national")
    components.append(Component(
        "current", "Current standard", national_pct, WEIGHTS["current"],
        (f"{standard:.1f}, {ordinal(national_pct)} percentile nationally"
         if national_pct is not None else f"{standard:.1f}"),
        level.rounds))

    # -- proximity to international level -----------------------------------
    world_median = field_stats.quantile(0.50, "international")
    world_top = field_stats.quantile(0.90, "international")
    proximity = None
    detail = "no international field for this category"
    if world_median is not None and world_top is not None:
        gap = standard - world_top
        # 0 at the international median, 100 at the world top 10%. Measured
        # against the top rather than the median because the median is not a
        # standard anyone aims at - half the international field is below it.
        proximity = _scale(standard, world_median, world_top)
        detail = (f"{gap:+.1f} against the world top 10% ({world_top:.0f}); "
                  f"the international median is {world_median:.0f}")
    components.append(Component(
        "proximity", "International proximity", proximity,
        WEIGHTS["proximity"], detail))

    # -- consistency --------------------------------------------------------
    consistency = profile.consistency
    components.append(Component(
        "consistency", "Consistency", consistency.index, WEIGHTS["consistency"],
        (f"{consistency.cv}% variation over {consistency.rounds} rounds"
         if consistency.cv is not None else "too few rounds to measure"),
        consistency.rounds))

    # -- match play ---------------------------------------------------------
    play = profile.match_play
    win_rate = play.win_rate
    components.append(Component(
        "match_play", "Match play", _scale(win_rate, 0.2, 0.8) if win_rate
        else None, WEIGHTS["match_play"],
        (f"{play.wins}W-{play.losses}L, {win_rate:.0%} across "
         f"{play.matches} matches" if win_rate is not None
         else f"{play.matches} match(es) on record - too few for a rate"),
        play.matches))

    # -- exposure -----------------------------------------------------------
    international = profile.international_rounds
    components.append(Component(
        "exposure", "International exposure",
        _scale(float(min(international, 8)), 0.0, 8.0),
        WEIGHTS["exposure"],
        (f"{international} international round(s)" if international
         else "no international rounds on record"),
        international))

    out.components = components

    # Redistribute the weight of anything that could not be measured, so an
    # unmeasured axis neither helps nor harms.
    usable = [c for c in components if c.available]
    total_weight = sum(c.weight for c in usable)
    out.coverage = round(total_weight, 3)
    if total_weight <= 0:
        out.classification = "INSUFFICIENT DATA"
        return out
    out.index = round(
        sum(c.score * c.weight for c in usable) / total_weight, 1)

    out.confidence = _confidence(level.rounds, dev.months)
    out.classification, out.reasons = classify(profile, out, field_stats)
    return out


#: The categories an archer can fall into, and what each one means. These are
#: analytical states, not permanent labels - an archer moves between them as
#: the archive grows.
CLASSIFICATIONS: dict[str, str] = {
    "INTERNATIONAL READY": "Standard is at or above the world top 10% for "
                           "the category.",
    "INTERNATIONAL PROSPECT": "Standard clears the international 75th "
                              "percentile but not the top 10%.",
    "HIGH POTENTIAL": "Strong for their age and improving.",
    "RAPID IMPROVER": "Improving quickly from any starting point.",
    "ESTABLISHED": "Strong current standard, stable rather than rising.",
    "EMERGING": "Early but promising for their age.",
    "PLATEAU": "Strong standard with little recent movement.",
    "DEVELOPMENT REQUIRED": "Meaningful gap to the national standard.",
    "WATCHLIST": "Indicators of interest on too little evidence to judge.",
    "INSUFFICIENT DATA": "Not enough rounds on record.",
}


def classify(profile: CategoryProfile, score: TalentScore,
             field_stats) -> tuple[str, list[str]]:
    """Place the archer in a category, and say why in plain sentences."""
    reasons: list[str] = []
    level = profile.level
    dev = profile.development
    standard = level.headline

    world_median = field_stats.quantile(0.50, "international")
    national_pct = field_stats.percentile_of(standard, "national")
    age_component = next((c for c in score.components
                          if c.key == "age_standard"), None)
    age_pct = age_component.score if age_component else None
    slope = dev.slope_per_year if dev.is_meaningful else None
    young = profile.age is not None and profile.age < 21

    if score.confidence == "limited":
        reasons.append(
            f"Only {level.rounds} rounds over {dev.months:.0f} months, so this "
            f"is an indication rather than a judgement.")
        return "WATCHLIST", reasons

    world_top = field_stats.quantile(0.90, "international")
    world_strong = field_stats.quantile(0.75, "international")

    # The world top 10%, not the international median. Measured against the
    # median, 555 Indian archers in this archive were "international ready",
    # which is not a finding but a broken threshold - half the world sits below
    # its own median by construction. At the 90th the figure is about thirty,
    # which is a cohort a federation could actually act on.
    if world_top is not None and standard >= world_top:
        reasons.append(
            f"Standard of {standard:.1f} is at or above the world top 10% "
            f"({world_top:.0f}) for {profile.category}.")
        return "INTERNATIONAL READY", reasons

    if age_pct is not None and age_pct >= 80 and (slope or 0) > 2:
        reasons.append(
            f"{ordinal(age_pct)} percentile for age {int(profile.age)} and "
            f"improving {slope:+.1f} points a year.")
        return "HIGH POTENTIAL", reasons

    if world_strong is not None and standard >= world_strong:
        reasons.append(
            f"Standard of {standard:.1f} clears the international 75th "
            f"percentile ({world_strong:.0f}) but not the top 10% "
            f"({world_top:.0f} for {profile.category}).")
        return "INTERNATIONAL PROSPECT", reasons

    if slope is not None and slope >= 8:
        reasons.append(
            f"Improving {slope:+.1f} points a year over {dev.months:.0f} "
            f"months ({dev.rounds} rounds).")
        return "RAPID IMPROVER", reasons

    if age_pct is not None and age_pct >= 70 and young:
        reasons.append(
            f"{ordinal(age_pct)} percentile for age {int(profile.age)}, with "
            f"room to develop.")
        return "EMERGING", reasons

    if national_pct is not None and national_pct >= 80:
        if slope is not None and slope < 1:
            reasons.append(
                f"{ordinal(national_pct)} percentile nationally but flat at "
                f"{slope:+.1f} points a year.")
            return "PLATEAU", reasons
        reasons.append(f"{ordinal(national_pct)} percentile nationally.")
        return "ESTABLISHED", reasons

    if national_pct is not None:
        reasons.append(
            f"{ordinal(national_pct)} percentile nationally"
            + (f", improving {slope:+.1f} a year" if slope is not None else ""))
    return "DEVELOPMENT REQUIRED", reasons
