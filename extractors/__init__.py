"""Extraction engine.

Importing this package wires up every extension point: loaders, extraction
strategies, record locators, validators and normalisers all register themselves
as a side effect of import, so the pipeline can resolve them by name.

The four things you extend, and where:

===========================  =====================================
What you want to add         Where it goes
===========================  =====================================
A new file format            ``extractors/loaders/``
A new way to find a value    ``extractors/strategies.py``
A new rule                   ``extractors/validators.py``
Field definitions            ``extractors/schema.py``
===========================  =====================================

None of them require touching ``processors/`` or ``main.py``.
"""

from extractors import loaders, strategies, validators  # noqa: F401  (registration)
from extractors import archery  # noqa: F401  (registers ArcheryResultsExtractor)
from extractors.extractor import (
    EXTRACTORS,
    BaseExtractor,
    SchemaDrivenExtractor,
    select_extractor,
)
from extractors.loaders.base import LOADERS, LoadedDocument, get_loader_for
from extractors.schema import SCHEMA, DocumentSchema, FieldSpec, RecordSpec, ValidatorSpec
from extractors.strategies import RECORD_LOCATORS, STRATEGIES, ExtractionContext, Scope
from extractors.validators import NORMALISERS, VALIDATORS, ValidationEngine

__all__ = [
    "SCHEMA",
    "DocumentSchema",
    "FieldSpec",
    "RecordSpec",
    "ValidatorSpec",
    "BaseExtractor",
    "SchemaDrivenExtractor",
    "EXTRACTORS",
    "select_extractor",
    "LOADERS",
    "LoadedDocument",
    "get_loader_for",
    "STRATEGIES",
    "RECORD_LOCATORS",
    "ExtractionContext",
    "Scope",
    "VALIDATORS",
    "NORMALISERS",
    "ValidationEngine",
]
