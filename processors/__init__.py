"""The processing pipeline.

These components handle everything that happens *around* extraction: finding
work, writing workbooks, moving files, recording what was done and managing
outstanding questions. None of them knows what a field is - they operate purely
on the types in :mod:`core.models`, which is what lets the extraction schema
evolve without any of this changing.
"""

from processors.clarification import (
    ClarificationService,
    ClarificationStore,
    DeferredProvider,
    InteractiveConsoleProvider,
)
from processors.excel_writer import (
    IndividualExcelWriter,
    MasterExcelWriter,
    build_master_rows,
)
from processors.file_processor import FileProcessor
from processors.ledger import LedgerEntry, ProcessingLedger
from processors.mover import FileMover
from processors.pipeline import Pipeline
from processors.scanner import scan_directory

__all__ = [
    "Pipeline",
    "FileProcessor",
    "IndividualExcelWriter",
    "MasterExcelWriter",
    "build_master_rows",
    "FileMover",
    "ProcessingLedger",
    "LedgerEntry",
    "ClarificationService",
    "ClarificationStore",
    "DeferredProvider",
    "InteractiveConsoleProvider",
    "scan_directory",
]
