"""National Hero - national results from Drive to a verified database.

The orchestration layer over the existing national pipeline. Drive access is
`sync_drive.py`'s, extraction is `processors.pipeline`, and the sweeps,
corrections and refresh are the scripts already in the project root. What is new
is running them in the right order and refusing to call a file done until the
database says so.

    .venv/Scripts/python.exe -m national_hero --dry-run
"""

from national_hero.checks import Snapshot, Verdict, compare, take_snapshot
from national_hero.runner import FileOutcome, HeroReport, NationalHero
from national_hero.stages import CORRECTIONS, EXTRACTION, REFRESH, Stage

__all__ = [
    "NationalHero", "HeroReport", "FileOutcome",
    "Snapshot", "Verdict", "take_snapshot", "compare",
    "Stage", "EXTRACTION", "CORRECTIONS", "REFRESH",
]
