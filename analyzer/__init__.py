"""Analyzer - rebuilds what new results made stale.

    python -m analyzer --status     # what changed, and what that makes stale
    python -m analyzer --dry-run    # the plan, in order, executed not at all
    python -m analyzer              # rebuild it
    python -m analyzer --force      # rebuild everything regardless

Runs after National Hero or International Superstar. See `analyzer.runner` for
the dependency order and why it is not negotiable.
"""

from analyzer.runner import STAGES, Fingerprint, Plan, Stage, run, status, survey

__all__ = ["STAGES", "Fingerprint", "Plan", "Stage", "run", "status", "survey"]
