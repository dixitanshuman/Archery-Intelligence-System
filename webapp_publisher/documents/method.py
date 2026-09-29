"""How we measure: every threshold the site's numbers use, read from the code that applies it.

The page's prose is written once in the browser; the numbers inside it come from
here, so the explanation can never drift from the computation. The world lines
are the Consistency anchors the score chart draws, one row per benchmark category.
"""

from __future__ import annotations

from analysis.categories import SENIOR_CATEGORY
from analysis.scoring import RECENT_YEARS, current_model
from webapp_publisher import conditions, facts, stats
from webapp_publisher.context import WorldLines
from webapp_publisher.documents import home, talent, watchlist
from webapp_publisher.rating import MIN_COMPETITIONS_RANKED
from webapp_publisher.standing import BIN


def constants() -> dict[str, int | float]:
    model = current_model()
    return {
        # the rating
        "best_n": model.peak_for(SENIOR_CATEGORY), "latest_n": model.form_for(SENIOR_CATEGORY), "rating_years": RECENT_YEARS,
        "min_competitions_ranked": MIN_COMPETITIONS_RANKED,
        # which scores count
        "floor": facts.FLOOR, "averaged_rounds": len(facts.AVERAGED_ROUNDS), "qual_arrows": stats.QUAL_ARROWS,
        "compound_match_arrows": facts.COMPOUND_MATCH_ARROWS,
        # the headline numbers
        "recent_n": stats.RECENT_N,
        "min_rounds_trend": stats.MIN_ROUNDS_FOR_TREND, "min_months_trend": stats.MIN_MONTHS_FOR_TREND,
        "min_rounds_change": stats.MIN_ROUNDS_FOR_CHANGE,
        "consistency_window": stats.CONSISTENCY_WINDOW, "min_rounds_consistency": stats.MIN_ROUNDS_FOR_CONSISTENCY,
        # against the field
        "min_field": facts.MIN_FIELD, "top_n": facts.TOP_N,
        "min_competitions_gap": stats.MIN_COMPETITIONS_FOR_GAP, "gap_years": stats.GAP_YEARS,
        "standing_bin": BIN,
        # how tough the day was
        "usual_window_days": conditions.WINDOW_DAYS, "usual_min_others": conditions.MIN_OTHERS,
        "day_min_measured": conditions.MIN_MEASURED,
        "band_very_tough": conditions.BAND_CUTS[0], "band_tough": conditions.BAND_CUTS[1],
        "band_kind": conditions.BAND_CUTS[2], "band_very_kind": conditions.BAND_CUTS[3],
        # the squad watch-list
        "watch_dip": watchlist.DIP, "watch_in_form": watchlist.IN_FORM, "watch_inactive_days": watchlist.INACTIVE_DAYS,
        "watch_near": watchlist.NEAR, "watch_pb_days": watchlist.PB_DAYS, "watch_pb_min": watchlist.PB_MIN_COMPETITIONS,
        # talent ID
        "talent_under": talent.MAX_AGE + 1, "talent_world": talent.WORLD_LEVEL, "talent_min_peers": talent.MIN_PEERS,
        "talent_top_share": round(100 - talent.TOP_FOR_AGE, 1), "talent_rising": talent.RISING_PER_YEAR,
        # matches
        "min_matches_win_pct": stats.MIN_MATCHES_FOR_WIN_PCT,
        "close_sets": facts.CLOSE_SETS, "close_points": facts.CLOSE_POINTS,
        "top_opponents": stats.TOP_OPPONENTS,
        # home
        "home_top": home.TOP_N, "home_risers": home.RISERS,
    }


def build_method(lines: WorldLines) -> dict:
    anchors = [{"label": label, "lines": lines.by_code[code]}
               for label, code in sorted(lines.code_by_label.items()) if lines.by_code.get(code)]
    return {"constants": constants(), "anchors": anchors}
