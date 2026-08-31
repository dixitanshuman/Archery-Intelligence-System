"""Organisation identity on the report.

The logo is embedded as a base64 ``data:`` URI rather than referenced as a file.
That is what keeps the rendered HTML a single self-contained document: headless
Chrome prints it from a temporary location, and a relative image reference would
resolve to nothing there and print a broken-image box onto the cover of a
document going to management.

Branding is optional by construction. A missing or unreadable logo produces an
unbranded report and a log line, never a failed run - the report's value is in
its numbers, and refusing to produce one because an image is missing would be the
wrong trade.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from utils.logger import get_logger
from utils.paths import long_path, path_exists

logger = get_logger(__name__)

__all__ = [
    "Brand",
    "load_brand",
    "ORGANISATION",
    "ORGANISATION_LONG",
    "ANALYST_NAME",
    "ANALYST_ROLE",
]

#: Taken from the supplied logo artwork. Kept here rather than written into the
#: templates so it can be corrected in one place.
ORGANISATION: Final[str] = "Vijayi Bharat"
ORGANISATION_LONG: Final[str] = "Vijayi Bharat, Gujarat"

#: Who the analysis is credited to. Every report carries this on its first page.
#: Kept here beside the organisation identity, rather than in the templates, so
#: an author change is one edit and cannot leave one report crediting the wrong
#: person.
ANALYST_NAME: Final[str] = "Anshuman Dixit"
ANALYST_ROLE: Final[str] = "Data Scientist"

#: Extension -> the media type a data URI needs.
_MEDIA_TYPES: Final[dict[str, str]] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}


@dataclass(frozen=True, slots=True)
class Brand:
    """The organisation's identity, and the analyst credited for the work."""

    name: str = ORGANISATION
    long_name: str = ORGANISATION_LONG
    #: A ``data:`` URI, or empty when no usable logo was found.
    logo_uri: str = ""
    analyst_name: str = ANALYST_NAME
    analyst_role: str = ANALYST_ROLE

    @property
    def has_logo(self) -> bool:
        return bool(self.logo_uri)

    @property
    def byline(self) -> str:
        """``Name · Role``, or just whichever of the two is set."""
        return " · ".join(p for p in (self.analyst_name, self.analyst_role) if p)


def load_brand(logo_path: Path | None) -> Brand:
    """Read the logo into a data URI, or return an unbranded :class:`Brand`."""
    if logo_path is None or not path_exists(logo_path):
        logger.info(
            "No logo at %s; the report will be generated unbranded",
            logo_path if logo_path else "(not configured)",
        )
        return Brand()

    media_type = _MEDIA_TYPES.get(logo_path.suffix.lower())
    if media_type is None:
        logger.warning(
            "%s is not an image type the report can embed (%s); skipping the logo",
            logo_path.name,
            ", ".join(sorted(_MEDIA_TYPES)),
        )
        return Brand()

    try:
        raw = long_path(logo_path).read_bytes()
    except OSError as exc:
        logger.warning("Could not read %s: %s; skipping the logo", logo_path.name, exc)
        return Brand()

    encoded = base64.b64encode(raw).decode("ascii")
    logger.info("Embedded %s (%s bytes) into the report", logo_path.name, f"{len(raw):,}")
    return Brand(logo_uri=f"data:{media_type};base64,{encoded}")
