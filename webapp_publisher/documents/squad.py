"""The squad page: every VBF squad member's numbers, and their latest competition together.

Membership is the archer documents' own `vbf` flag, set from the same roster as
Rita Reporter (load_vbf_ids), matched on AAI id. A member's main category is the
one they shot most recently, so an archer moving up a distance (a junior from 60 m
to 70 m) is shown at the new one even while the old rating is still higher; a tie
on the newest day keeps the document's rating order. Ranks are the "all"
leaderboards'. Nothing here recomputes a number.
"""

from __future__ import annotations


def _ranks(boards: list[tuple[str, str, dict]]) -> dict[tuple[str, str], int]:
    return {(row["id"], key): row["rank"]
            for key, value, board in boards if value == "all" for row in board["ranked"]}


def _main(categories: list[dict]) -> dict:
    """The category shot most recently; max() keeps the first, the best rated, on a tie."""
    return max(categories, key=lambda c: c["results"][0]["day"] if c["results"] else "")


def _member(doc: dict, ranks: dict[tuple[str, str], int]) -> dict:
    main = _main(doc["categories"])
    rating = main["rating"]
    return {
        "id": doc["aai_id"], "name": doc["name"], "state": doc["state"], "age": doc["age"],
        "category": main["key"], "label": main["label"],
        "rating": rating["final_points"] if rating else None,
        "provisional": bool(rating and rating["provisional"]),
        "rank": ranks.get((doc["aai_id"], main["key"])),
        "form": ({"score": rating["form"]["score"], "points": rating["form"]["points"]} if rating else None),
        "last_competed": doc["last_competed"],
        "latest": main["results"][0] if main["results"] else None,
        "others": [c["label"] for c in doc["categories"] if c is not main],
    }


def _latest(members: list[dict]) -> dict | None:
    rows = [(d, c, r) for d in members for c in d["categories"] for r in c["results"]]
    if not rows:
        return None
    day = max(r["day"] for _, _, r in rows)
    # Two competitions on the newest day: the one more members shot, then national before
    # international, then the id, so the choice never depends on string order alone.
    shooters: dict[str, set[str]] = {}
    for d, _, r in rows:
        if r["day"] == day:
            shooters.setdefault(r["competition_id"], set()).add(d["aai_id"])
    cid = min(shooters, key=lambda k: (-len(shooters[k]), not k.startswith("n:"), k))
    here = [(d, c, r) for d, c, r in rows if r["competition_id"] == cid]
    ordered = sorted(here, key=lambda t: (t[2]["finish"] is None, t[2]["finish"] or 0, t[0]["name"]))
    return {"competition": here[0][2]["competition"], "competition_id": cid, "day": day,
            "rows": [{"id": d["aai_id"], "name": d["name"], "label": c["label"], "category": c["key"],
                      "score": r["score"], "rounds": r["rounds"], "rank": r["rank"],
                      "finish": r["finish"], "medal": r["medal"]} for d, c, r in ordered]}


def build_squad(archer_docs: list[dict], boards: list[tuple[str, str, dict]],
                no_results: list[dict] | None = None) -> dict:
    """`no_results` names roster members with nothing on record, so the page accounts for all of them."""
    squad = [d for d in archer_docs if d["vbf"] and d["categories"]]
    ranks = _ranks(boards)
    members = sorted((_member(d, ranks) for d in squad),
                     key=lambda m: (m["rating"] is None, -(m["rating"] or 0), m["name"]))
    # A member with a document but no category (nothing counted) is unrecorded too.
    empty = [{"id": d["aai_id"], "name": d["name"]} for d in archer_docs if d["vbf"] and not d["categories"]]
    unrecorded = sorted([*(no_results or []), *empty], key=lambda p: p["name"])
    return {"members": members, "latest": _latest(squad), "no_results": unrecorded,
            "roster": len(members) + len(unrecorded)}
