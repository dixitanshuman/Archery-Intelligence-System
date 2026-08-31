"""Athlete identity, as used by the rating engine.

The rules themselves live in :mod:`utils.names`. They moved there when the
elimination extractor needed them too: brackets print an athlete's name and
unit but never an AAI id, so a bracket name has to be matched against the
qualification entries of the same competition to acquire one - and that match
has to be decided by exactly the same rules the rating engine uses, or the same
two spellings would be one archer in one phase and two in another.

``extractors`` may not import ``analysis`` (see SYSTEM_ARCHITECTURE.md, the
dependency rule), so the shared rules sit in the foundation layer and this
module re-exports them. Every existing ``from analysis.identity import ...``
keeps working, and the rules have exactly one definition.
"""

from __future__ import annotations

from utils.names import MatchTier, name_tokens, same_person, search_roster

__all__ = ["name_tokens", "same_person", "search_roster", "MatchTier"]
