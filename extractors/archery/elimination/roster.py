"""Re-export of the national roster reader, which now lives one level up.

The roster is not specific to match play: the qualification extractor consults
it too, to check a heading against the archers printed under it. Keeping the
module inside ``elimination`` meant the qualification extractor had to import the
elimination package to reach it, which is backwards - the layering has
``elimination`` depending on ``archery``, not the reverse.

The module moved to :mod:`extractors.archery.roster`. Every name it used to
export is re-exported here, so no existing caller changed. Import from the new
location in new code.
"""

from __future__ import annotations

from extractors.archery.roster import (  # noqa: F401
    ProfileRoster,
    load_profile_roster,
    read_document_ids,
    roster_key,
)

__all__ = ["ProfileRoster", "load_profile_roster", "read_document_ids", "roster_key"]
