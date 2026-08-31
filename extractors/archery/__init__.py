"""Archery result extraction.

Importing this package registers :class:`ArcheryResultsExtractor`, which then
takes precedence over the generic schema-driven engine for any document
containing AAI registration numbers.

The modules split along the questions they answer:

``layout``            where are the columns? (geometry, gap segmentation)
``headings``          what event is this? (gender, bow, level, distance)
``document_header``   which competition, where and when?
``rows``              which numbers are scores? (arithmetic group detection)
``extractor``         assembling those into output rows
"""

from extractors.archery.extractor import (
    COLUMNS,
    DOCUMENT_COLUMNS,
    RECORD_TYPE,
    ArcheryResultsExtractor,
)

__all__ = ["ArcheryResultsExtractor", "COLUMNS", "DOCUMENT_COLUMNS", "RECORD_TYPE"]
