"""Document loaders.

Importing this package registers every built-in loader. To add a format, create
a module here that subclasses :class:`~extractors.loaders.base.DocumentLoader`,
register the instance in ``LOADERS``, and import it below.
"""

from extractors.loaders import ocr_loader  # noqa: F401  (registers OcrPdfLoader)
from extractors.loaders import pdf_loader  # noqa: F401  (registers PdfLoader)
from extractors.loaders.base import (
    LOADERS,
    DocumentLoader,
    LoadedDocument,
    PageContent,
    Table,
    Word,
    get_loader_for,
)

__all__ = [
    "LOADERS",
    "DocumentLoader",
    "LoadedDocument",
    "PageContent",
    "Table",
    "Word",
    "get_loader_for",
]
