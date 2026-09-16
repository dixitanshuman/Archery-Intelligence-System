"""World Witcher - World Archery's world rankings, fetched when called.

    .venv/Scripts/python.exe -m world_witcher --status
    .venv/Scripts/python.exe -m world_witcher --dry-run
    .venv/Scripts/python.exe -m world_witcher

Stores every issue of the four senior individual lists in
``wa_world_ranking_history``; ``wa_world_rankings`` is the view of each list's
newest issue. See `world_witcher.runner` for how a run decides what to store.
"""

from world_witcher.runner import (
    FAILED, REFUSED, ListOutcome, RunReport, StatusLine, WorldWitcher,
    run_data_singh,
)

__all__ = [
    "FAILED", "REFUSED", "ListOutcome", "RunReport", "StatusLine",
    "WorldWitcher", "run_data_singh",
]
