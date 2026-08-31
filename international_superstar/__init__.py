"""International Superstar - incremental World Archery updates, on demand.

The orchestration layer over the existing World Archery pipeline. It decides
which competitions need which stage; `scrapers/worldarchery/` does the fetching
and parsing and `database/international.py` does the loading, unchanged.

    .venv/Scripts/python.exe -m international_superstar --dry-run
"""

from international_superstar.runner import RunReport, Superstar
from international_superstar.state import (
    CURRENT, EXCLUDED, INCOMPLETE, NEW, UNLOADED, CompetitionPlan, assess,
)

__all__ = [
    "Superstar", "RunReport", "CompetitionPlan", "assess",
    "NEW", "INCOMPLETE", "UNLOADED", "CURRENT", "EXCLUDED",
]
