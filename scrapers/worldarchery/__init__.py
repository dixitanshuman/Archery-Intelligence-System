"""World Archery international results.

Reads the public JSON API behind worldarchery.sport rather than scraping
rendered HTML, and writes Indian qualification results into a separate
international master workbook using the domestic output schema.
"""

from scrapers.worldarchery.api import Competition, WorldArcheryApi
from scrapers.worldarchery.categories import ELIGIBLE_CODES, EventCategory, categorise

__all__ = [
    "WorldArcheryApi",
    "Competition",
    "categorise",
    "EventCategory",
    "ELIGIBLE_CODES",
]
