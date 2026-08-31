"""Looking up player details.

Matching is by AAI id first, because that is the identifier both qualification
datasets carry and the one the profile file is keyed on. Name is a fallback
only: roughly three per cent of national athletes have an id the profile file
does not know, and dropping them would silently lose real competitors.

The name fallback is deliberately strict. It matches on a normalised full name
and only when that name is unique in the profile file - two archers sharing a
name is exactly the case where a confident guess would attach the wrong date of
birth, gender and state to somebody's results.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable

from analysis.records import normalise_name
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["PlayerProfile", "ProfileIndex"]


def _clean(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in {"none", "nan"} else text


def _parse_dob(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for pattern in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


@dataclass(frozen=True, slots=True)
class PlayerProfile:
    """What the profile file knows about one athlete."""

    aai_id: str
    name: str
    dob: date | None
    gender: str
    state: str
    association: str
    playing_category: str
    #: How this profile was found, for the audit trail.
    matched_by: str = "aai_id"

    def age_on(self, today: date) -> int | None:
        """Completed years at *today*, or ``None`` without a date of birth."""
        if self.dob is None:
            return None
        years = today.year - self.dob.year
        if (today.month, today.day) < (self.dob.month, self.dob.day):
            years -= 1
        return years if years >= 0 else None


class ProfileIndex:
    """AAI id and name lookups over the profile file."""

    def __init__(self, rows: Iterable[dict]) -> None:
        self._by_id: dict[str, PlayerProfile] = {}
        by_name: dict[str, list[PlayerProfile]] = defaultdict(list)

        for row in rows:
            aai_id = _clean(row.get("aai_member_id"))
            if not aai_id:
                continue
            profile = PlayerProfile(
                aai_id=aai_id,
                name=" ".join(_clean(row.get("player_name")).split()),
                dob=_parse_dob(row.get("dob")),
                gender=_clean(row.get("gender")),
                state=_clean(row.get("state_association")),
                association=_clean(row.get("association_name")),
                playing_category=_clean(row.get("playing_category")),
            )
            self._by_id.setdefault(aai_id, profile)
            if profile.name:
                by_name[normalise_name(profile.name)].append(profile)

        # Only unambiguous names are usable as a fallback.
        self._by_name = {
            name: profiles[0] for name, profiles in by_name.items() if len(profiles) == 1
        }
        self._ambiguous = {name for name, profiles in by_name.items() if len(profiles) > 1}

        logger.info(
            "Profile index: %d athletes, %d unique names usable as fallback, %d ambiguous",
            len(self._by_id),
            len(self._by_name),
            len(self._ambiguous),
        )

    def lookup(self, aai_id: str, name: str) -> PlayerProfile | None:
        """Find an athlete by id, then by an unambiguous name."""
        profile = self._by_id.get(_clean(aai_id))
        if profile is not None:
            return profile

        key = normalise_name(name)
        if key in self._ambiguous:
            logger.debug("Name %r is not unique in the profile file; not matched", name)
            return None

        fallback = self._by_name.get(key)
        if fallback is None:
            return None
        logger.debug("Matched %r by name (id %s not in profile file)", name, aai_id)
        return PlayerProfile(
            aai_id=fallback.aai_id,
            name=fallback.name,
            dob=fallback.dob,
            gender=fallback.gender,
            state=fallback.state,
            association=fallback.association,
            playing_category=fallback.playing_category,
            matched_by="name",
        )
