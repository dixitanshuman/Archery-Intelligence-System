"""Deciding whether a qualification round is the standard 720.

Benchmarks are only comparable if every score behind them was shot over the
same round, so a category whose qualification is anything other than 72 arrows
at a maximum of ten points has to be dropped before it reaches the statistics.

Two real cases in the current data make this necessary:

* **Antalya 2025 World Cup stage 3** trialled a scoring system with an 11-point
  inner ring. Rank one shot 589 - a number that is neither a 720 score nor
  obviously wrong, so nothing but the arrow faces gives it away.
* **Madrid 2026 World Cup stage 4, compound only** ran a single 36-arrow
  distance. Rank one shot 358 out of 360, and the recurve categories at the
  same competition ran a normal 720.

Neither is detectable from the competition metadata. ``Format`` reports the same
``FmtId`` for Madrid 2026 compound as for every other compound 720 round, and is
``null`` for Antalya 2025. The scorecard is the only honest evidence, so that is
what this module reads: it fetches one athlete's arrows and counts them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from benchmarks.rules import MAX_QUALIFICATION_SCORE
from scrapers.worldarchery.api import WorldArcheryApi
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["RoundCheck", "classify_round", "ARROWS_PER_ROUND", "MAX_ARROW_VALUE"]

#: A standard outdoor qualification: two distances of 36 arrows.
ARROWS_PER_ROUND = 72
#: The highest face value a standard round can score. ``X`` is an inner ten and
#: counts ten; an ``11`` means a different scoring system entirely.
MAX_ARROW_VALUE = 10

#: The lowest score that could plausibly come from a 720 round. Used only by the
#: fallback path, to separate a 720 round from a 360 one when no scorecard was
#: published. Even a modest sub junior field clears this comfortably.
_MIN_PLAUSIBLE_720 = 400


@dataclass(frozen=True, slots=True)
class RoundCheck:
    """The verdict on one competition's qualification round for one category."""

    is_standard_720: bool
    reason: str
    #: How the verdict was reached, for the audit trail.
    evidence: str
    arrows: int | None = None
    max_arrow_value: int | None = None

    def __bool__(self) -> bool:
        return self.is_standard_720


def _arrow_value(face: Any) -> int | None:
    """Numeric value of one published arrow face.

    ``X`` is an inner ten. ``M`` and a blank are misses. Anything else that is
    not a number is unrecognised, and unrecognised is not the same as zero - the
    caller must not treat it as a valid low arrow.
    """
    text = str(face or "").strip().upper()
    if text in {"X", "X*"}:
        return 10
    if text in {"M", "", "-", "--"}:
        return 0
    try:
        return int(text)
    except ValueError:
        return None


def _scorecard_verdict(blocks: list[dict]) -> RoundCheck | None:
    """Classify from published arrow faces, or ``None`` if there are none."""
    faces: list[int] = []
    unrecognised = 0
    for block in blocks:
        for end in block.get("Ends") or []:
            for face in end.get("Arrows") or []:
                value = _arrow_value(face)
                if value is None:
                    unrecognised += 1
                else:
                    faces.append(value)

    if not faces:
        return None

    count = len(faces) + unrecognised
    highest = max(faces)

    if unrecognised:
        logger.debug("%d unrecognised arrow faces in scorecard", unrecognised)
    if highest > MAX_ARROW_VALUE:
        return RoundCheck(
            False,
            f"arrow faces score up to {highest}, not {MAX_ARROW_VALUE}",
            "scorecard",
            count,
            highest,
        )
    if count != ARROWS_PER_ROUND:
        return RoundCheck(
            False,
            f"{count} arrows shot, not {ARROWS_PER_ROUND}",
            "scorecard",
            count,
            highest,
        )
    return RoundCheck(True, "72 arrows, maximum face 10", "scorecard", count, highest)


def _fallback_verdict(block: dict, top_score: int) -> RoundCheck:
    """Classify without a scorecard, from the standings header and top score.

    Only reached for competitions that publish totals but no arrows. The header
    is checked first because it names the scoring system outright, and the score
    range then separates a 720 round from a shorter one.
    """
    gold_header = str(block.get("GoldHeader") or "").strip()
    if gold_header and gold_header not in {"X", "10+X", "10"}:
        return RoundCheck(
            False, f"standings count {gold_header!r} as the gold ring", "standings header"
        )
    if not _MIN_PLAUSIBLE_720 < top_score <= MAX_QUALIFICATION_SCORE:
        return RoundCheck(
            False,
            f"leading score {top_score} is outside a 720 round's range",
            "score range",
        )
    return RoundCheck(
        True, f"no scorecard published; leading score {top_score} fits a 720 round", "score range"
    )


def classify_round(
    api: WorldArcheryApi,
    competition_id: int,
    category_code: str,
    block: dict,
    standings: list[dict],
) -> RoundCheck:
    """Whether one competition/category qualification is a standard 720 round.

    Reads the leading athlete's scorecard, which costs one request per category
    and is the only reliable evidence. Falls back to the standings header and
    the score range when no scorecard was published.
    """
    if not standings:
        return RoundCheck(False, "no qualification results published", "standings")

    leader = standings[0]
    top_score = int(leader.get("Score") or 0)
    athlete_id = str((leader.get("Athlete") or {}).get("Id") or "").strip()

    if athlete_id:
        try:
            blocks = api.arrows(competition_id, category_code, athlete_id)
        except Exception as exc:  # noqa: BLE001 - a missing scorecard is not fatal
            logger.warning(
                "Scorecard unavailable for %s in competition %s: %s",
                category_code,
                competition_id,
                exc,
            )
        else:
            verdict = _scorecard_verdict(blocks)
            if verdict is not None:
                return verdict

    logger.info(
        "No scorecard for %s in competition %s; classifying from standings",
        category_code,
        competition_id,
    )
    return _fallback_verdict(block, top_score)
