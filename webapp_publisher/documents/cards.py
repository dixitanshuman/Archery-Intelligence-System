"""Player cards (Fun analytics): a FIFA-style card for every rated archer.

One card per archer, in their main event: the rated category they shot most recently
(a tie on the day keeps the rating order, as the squad page does). The big number is the
VBF rating; the card's metal is the world level it reaches. Six stats, all already on
the archer's page: the rating's Potential, Average and Form points, best score of the
last 12 months, qualification arrow average (12 months) and elimination win %.
Read from the archer documents and the "all" leaderboards; nothing is recomputed.
"""

from __future__ import annotations

#: A card's metal: the world benchmark level its rating reaches (90 world #3, 75 #8, 50 #32).
TIERS = ((90.0, "gold"), (75.0, "silver"), (50.0, "bronze"))


def tier(points: float) -> str:
    return next((name for floor, name in TIERS if points >= floor), "iron")


def _ranks(boards: list[tuple[str, str, dict]]) -> dict[tuple[str, str], int]:
    return {(row["id"], key): row["rank"] for key, value, board in boards if value == "all" for row in board["ranked"]}


def _main(doc: dict) -> dict | None:
    rated = [c for c in doc["categories"] if c["rating"] and c["rating"]["final_points"] is not None]
    if not rated:
        return None
    return max(rated, key=lambda c: c["results"][0]["day"] if c["results"] else "")


def _card(doc: dict, c: dict, ranks: dict[tuple[str, str], int]) -> dict:
    rating = c["rating"]
    stats = c["stats"].get("all", {})
    best, arrow, elim = stats.get("best_12m"), stats.get("qual_arrow_avg"), stats.get("elimination")
    return {
        "id": doc["aai_id"], "name": doc["name"], "state": doc["state"], "age": doc["age"], "vbf": doc["vbf"],
        "photo": doc.get("photo"), "category": c["key"], "label": c["label"],
        "rating": rating["final_points"], "tier": tier(rating["final_points"]), "provisional": rating["provisional"],
        # The card's big number, whole as game cards show it: rounded down, so a card never overstates.
        "overall": int(rating["final_points"]),
        "rank": ranks.get((doc["aai_id"], c["key"])),
        "potential": rating["potential"]["points"], "average": rating["average"]["points"], "form": rating["form"]["points"],
        "best": best["score"] if best else None, "arrow": arrow["value"] if arrow else None,
        "win": elim["win_pct"] if elim else None,
    }


def build_cards(archer_docs: list[dict], boards: list[tuple[str, str, dict]]) -> dict:
    ranks = _ranks(boards)
    cards = [_card(d, main, ranks) for d in archer_docs if (main := _main(d)) is not None]
    cards.sort(key=lambda k: (-k["rating"], k["name"]))
    return {"cards": cards, "tiers": [{"from": floor, "tier": name} for floor, name in TIERS]}
