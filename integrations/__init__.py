"""Outside services this project reads from or writes to.

Today: Google Drive, which is where national result PDFs arrive. Each
integration is self-contained and imports only ``utils`` and ``config``, so a
missing optional dependency cannot break the extraction pipeline.
"""
