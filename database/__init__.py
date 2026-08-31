"""PostgreSQL storage for the archery datasets.

A self-contained phase package, following the same discipline as ``benchmarks``
and ``analysis``: it owns its own domain logic, reuses ``config`` and ``utils``,
and has a thin CLI on top (``build_database.py``).

The workbooks remain the system of record for extraction. This database is
loaded from them, and is what a webapp reads.
"""

from database.settings import DatabaseSettings, ConfigError, redact
from database.connection import connect, fetch_all, fetch_one

__all__ = [
    "DatabaseSettings",
    "ConfigError",
    "redact",
    "connect",
    "fetch_all",
    "fetch_one",
]
