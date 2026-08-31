"""Finding the competitions each benchmark source draws on.

Pure selection: this module turns the full World Archery catalogue into an
ordered shortlist of candidates per source. It decides nothing about whether a
competition's scores are usable - that needs the results themselves and belongs
to :mod:`benchmarks.rounds`.

Candidates are ordered newest first, because every rule in
:mod:`benchmarks.rules` counts backwards from today.
"""

from __future__ import annotations

from benchmarks.rules import EXCLUDED_COMPETITION_IDS, CompetitionSource
from scrapers.worldarchery.api import Competition, WorldArcheryApi
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["CompetitionCatalogue"]


class CompetitionCatalogue:
    """The World Archery competition archive, indexed by source tag.

    Fetched once and reused, so a full benchmark run makes exactly one request
    for the competition list however many sources and categories it walks.
    """

    def __init__(self, api: WorldArcheryApi, *, competitions: list[Competition] | None = None):
        self._api = api
        self._all: list[Competition] | None = competitions

    @property
    def competitions(self) -> list[Competition]:
        """Every outdoor target competition with results, newest first."""
        if self._all is None:
            self._all = self._api.catalogue()
        return self._all

    def candidates(self, source: CompetitionSource, category_code: str) -> list[Competition]:
        """Competitions that could supply *category_code* scores for *source*.

        A competition qualifies as a candidate when it carries the source's tag
        and actually ran that category. It has not yet been checked for a valid
        720 round, so the caller must keep walking this list until it has
        collected ``source.count`` competitions that pass.

        Excluded ids are dropped here so they can never be counted, whatever the
        results say.
        """
        wanted = source.tag.casefold()
        matches = [
            competition
            for competition in self.competitions
            if competition.sub_level.casefold() == wanted
            and category_code in competition.categories
            and competition.id not in EXCLUDED_COMPETITION_IDS
        ]
        logger.debug(
            "%s / %s: %d candidate competitions", source.key, category_code, len(matches)
        )
        return matches

    def tagged(self, tag: str) -> list[Competition]:
        """Every competition carrying *tag*, newest first. Used by reporting."""
        wanted = tag.casefold()
        return [c for c in self.competitions if c.sub_level.casefold() == wanted]
