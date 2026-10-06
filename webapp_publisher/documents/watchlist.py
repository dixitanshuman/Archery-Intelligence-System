"""The squad watch-list: what a coach should look at first, rebuilt with every publish.

Read from the squad's archer documents, in the six squad events only; nothing is
recomputed. Two lists:

* **Needs attention** - form well below their Consistency (the rating's Form points
  against its Consistency points), and anyone who has not competed for a long while.
* **Good news** - a personal best in the last weeks, a rating just short of the next
  world level, and form well above their Consistency.
"""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.squad import SQUAD_EVENTS

#: Form points this far below (or above) their Consistency points is a dip (or a run of form).
DIP = -5.0
IN_FORM = 5.0
#: No competition in this many days.
INACTIVE_DAYS = 90
#: A rating this close under a world level is within reach of it.
NEAR = 2.0
#: A best score set this recently is news.
PB_DAYS = 60
#: A personal best means something once there are this many scores behind it.
PB_MIN_COMPETITIONS = 3
LEVELS = ((90.0, "world #3"), (75.0, "world #8"), (50.0, "world #32"))


def _base(d: dict, c: dict) -> dict:
    return {"id": d["aai_id"], "name": d["name"], "category": c["key"], "label": c["label"]}


def build_watchlist(archer_docs: list[dict], today: date) -> dict:
    attention, good = [], []
    for d in archer_docs:
        if not d["vbf"] or not d["categories"]:
            continue
        if d["last_competed"]:
            days = (today - date.fromisoformat(d["last_competed"])).days
            if days >= INACTIVE_DAYS:
                attention.append({"kind": "inactive", "id": d["aai_id"], "name": d["name"], "category": None,
                                  "label": None, "days": days, "last": d["last_competed"]})
        for c in d["categories"]:
            if c["key"] not in SQUAD_EVENTS:
                continue
            rating = c["rating"]
            if rating and rating["final_points"] is not None:
                points = rating["final_points"]
                form, consistency = rating["form"]["points"], rating["consistency"]["points"]
                rise = round(form - consistency, 1) if form is not None and consistency is not None else None
                if rise is not None and rise <= DIP:
                    attention.append({**_base(d, c), "kind": "dipping", "rise": rise, "rating": points})
                elif rise is not None and rise >= IN_FORM:
                    good.append({**_base(d, c), "kind": "in_form", "rise": rise, "rating": points})
                for level, name in LEVELS:
                    if level - NEAR <= points < level:
                        good.append({**_base(d, c), "kind": "near_level", "rating": points, "level": level,
                                     "level_label": name, "short": round(level - points, 1)})
            stats = c["stats"].get("all", {})
            best = stats.get("best_all")
            if best and stats.get("competitions", 0) >= PB_MIN_COMPETITIONS \
                    and (today - date.fromisoformat(best["day"])).days <= PB_DAYS:
                good.append({**_base(d, c), "kind": "pb", "score": best["score"], "competition": best["competition"],
                             "day": best["day"]})
    order = {"dipping": 0, "inactive": 1, "pb": 0, "near_level": 1, "in_form": 2}
    attention.sort(key=lambda a: (order[a["kind"]], a.get("rise", 0), -a.get("days", 0), a["name"]))
    good.sort(key=lambda g: (order[g["kind"]], -date.fromisoformat(g["day"]).toordinal() if g["kind"] == "pb" else 0,
                             g.get("short", 0), -g.get("rise", 0), g["name"]))
    return {"attention": attention, "good": good, "thresholds": {
        "dip": DIP, "in_form": IN_FORM, "inactive_days": INACTIVE_DAYS, "near": NEAR, "pb_days": PB_DAYS}}
