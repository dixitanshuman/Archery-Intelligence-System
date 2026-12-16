"""Movement: how each rating changed with the most recent competition (+, - or =).

The ratings are computed twice, as of the same day: once with everything, and once
without the reference competition and anything after it. The difference is what
that competition did to each number - Final Points, and the points and score of
Peak, Consistency and Form. Using the same day for both runs keeps the age bands,
benchmarks and the 2-year window identical, so an archer who did not shoot it
shows "=" on every number, and only their rank can move as others pass them.

The reference is the latest national competition in the rating's data unless
one is named (`--since`, matched against the competition's published name), so
the movement rolls forward by itself after every competition is loaded.
"""

from __future__ import annotations

from analysis.pipeline import PipelineOutput
from analysis.records import Competition

PARTS = ("peak", "consistency", "form")


class ReferenceNotFound(LookupError):
    pass


def reference_competition(output: PipelineOutput, name: str | None = None) -> Competition | None:
    """The competition the movement is measured across: its first day and its name.

    A competition is one entry per age level, so the earliest day among the entries
    that share the chosen name is the day it began."""
    national = [c for c in (output.merge.competitions.values() if output.merge else ())
                if c.source == "National"]
    if name:
        wanted = name.casefold()
        chosen = [c for c in national if wanted in c.display_name.casefold()]
        if not chosen:
            raise ReferenceNotFound(f"No national competition in the rating's data is named like {name!r}.")
        latest = max(chosen, key=lambda c: c.day)
    elif national:
        latest = max(national, key=lambda c: (c.day, c.display_name))
    else:
        return None
    same = [c for c in national if c.display_name == latest.display_name
            and abs((c.day - latest.day).days) <= 14]
    return min(same, key=lambda c: c.day)


def describe(reference: Competition) -> dict:
    return {"competition": reference.display_name, "day": reference.day.isoformat()}


def _delta(now: float | None, before: float | None) -> float | None:
    if now is None or before is None:
        return None
    d = round(now - before, 1)
    return 0.0 if d == 0 else d


def change(now: dict, before: dict | None) -> dict | None:
    """Each number's change, or None for a rating this competition created ("new")."""
    if before is None or before.get("final_points") is None:
        return None
    out: dict = {"final_points": _delta(now.get("final_points"), before.get("final_points"))}
    for part in PARTS:
        a, b = now.get(part) or {}, before.get(part) or {}
        out[part] = {"score": _delta(a.get("score"), b.get("score")),
                     "points": _delta(a.get("points"), b.get("points"))}
    return out


def attach(ratings: dict[tuple[str, str], dict], previous: dict[tuple[str, str], dict]) -> int:
    """Write each rating's `change` in place. Returns how many ratings moved at all."""
    moved = 0
    for key, rating in ratings.items():
        rating["change"] = c = change(rating, previous.get(key))
        if c is None or c["final_points"] or any(v for p in PARTS for v in c[p].values()):
            moved += 1
    return moved
