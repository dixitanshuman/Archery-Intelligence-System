"""Exception hierarchy.

Every failure the framework raises on purpose descends from
:class:`DocumentExtractionError`, so the pipeline can distinguish *expected*
failures (bad input, unreadable file, missing schema) from genuine bugs. The
pipeline catches ``Exception`` regardless - one bad file must never stop a run -
but it reports the two categories differently, and only unexpected errors count
towards the consecutive-error circuit breaker.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:  # Avoids a circular import; models does not import errors.
    from core.models import ClarificationRequest

__all__ = [
    "DocumentExtractionError",
    "ConfigurationError",
    "SchemaNotConfiguredError",
    "UnsupportedDocumentError",
    "DocumentLoadError",
    "UnreadableDocumentError",
    "ExtractionError",
    "ValidationError",
    "ClarificationRequired",
    "OutputWriteError",
    "MasterWorkbookError",
    "FileMoveError",
]


class DocumentExtractionError(Exception):
    """Base class for every error raised deliberately by this framework."""


# --- Configuration -------------------------------------------------------


class ConfigurationError(DocumentExtractionError):
    """Settings, registry wiring or schema definition is invalid."""


class SchemaNotConfiguredError(ConfigurationError):
    """No extraction schema has been supplied yet.

    Raised by the schema-driven extractor until field definitions are added.
    It is the expected state of a freshly-built framework and is reported as
    ``NEEDS_CONFIGURATION`` rather than as a crash.
    """


# --- Input ---------------------------------------------------------------


class UnsupportedDocumentError(DocumentExtractionError):
    """No registered loader or extractor handles this file type."""


class DocumentLoadError(DocumentExtractionError):
    """The document could not be opened or parsed at all."""


class UnreadableDocumentError(DocumentLoadError):
    """The document opened but yielded no usable machine-readable content.

    Typically a scanned/image-only PDF needing OCR, or an encrypted file. This
    is explicitly *not* treated as a successful extraction of zero rows.
    """


# --- Extraction ----------------------------------------------------------


class ExtractionError(DocumentExtractionError):
    """An extractor failed while pulling fields out of a document."""


class ValidationError(DocumentExtractionError):
    """Extracted data failed one or more blocking validation rules."""


class ClarificationRequired(DocumentExtractionError):
    """Processing cannot continue without an answer from the operator.

    Carries the outstanding questions so the caller can present or persist them.
    """

    def __init__(
        self, message: str, requests: Sequence["ClarificationRequest"] | None = None
    ) -> None:
        super().__init__(message)
        self.requests: list["ClarificationRequest"] = list(requests or ())


# --- Output --------------------------------------------------------------


class OutputWriteError(DocumentExtractionError):
    """An output workbook could not be written."""


class MasterWorkbookError(OutputWriteError):
    """The master workbook could not be opened, appended to or saved."""


class FileMoveError(DocumentExtractionError):
    """The source document could not be moved after successful processing."""
