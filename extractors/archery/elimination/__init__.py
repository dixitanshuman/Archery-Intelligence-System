"""Reading elimination (match-play) brackets from AAI competition documents.

The qualification extractor in :mod:`extractors.archery.extractor` reads the
ranking-round tables; this package reads the brackets that follow them, in the
same run and from the same document. Nothing here duplicates it - the loaders,
the geometry helpers in :mod:`extractors.archery.layout`, the competition header
parser and the event-heading rules are all reused, so a competition's name, date
and categories are read once and mean the same thing in both datasets.

The parts, in the order a page passes through them:

``rounds``
    What a bracket column is called, and where it sits in the progression.
``tokens``
    The small shapes a bracket is made of: scores, shoot-offs, byes, ordinals.
``columns``
    Which column of the bracket a fragment of a line belongs to.
``bracket``
    Pairing a column's archers into matches and deciding who won.
``reader``
    Walking the document, holding categories together across pages.
``records``
    The output schema: one row per match, one row per final placing.
``extractor``
    The entry point, and the questions raised when a page cannot be read.
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import Entry, Match, Placing
from extractors.archery.elimination.extractor import (
    EliminationExtractor,
    extract_eliminations,
)
from extractors.archery.elimination.reader import (
    CategoryBracket,
    EliminationData,
    PageProblem,
    read_eliminations,
)
from extractors.archery.elimination.records import (
    MATCH_COLUMNS,
    MATCH_RECORD_TYPE,
    PLACING_COLUMNS,
    PLACING_RECORD_TYPE,
    build_records,
)
from extractors.archery.elimination.rounds import Round, parse_round_label

__all__ = [
    "CategoryBracket",
    "EliminationData",
    "EliminationExtractor",
    "Entry",
    "MATCH_COLUMNS",
    "MATCH_RECORD_TYPE",
    "Match",
    "PLACING_COLUMNS",
    "PLACING_RECORD_TYPE",
    "PageProblem",
    "Placing",
    "Round",
    "build_records",
    "extract_eliminations",
    "parse_round_label",
    "read_eliminations",
]
