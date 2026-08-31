"""Logging setup.

Two sinks, deliberately:

* a **human** sink (console + rotating text file) for reading during a run;
* a **machine** sink (JSON Lines, one file per run) for debugging at scale.
  When 53 files become 5,000, "easy to debug" means greppable, filterable,
  structured records - not prose.

Every record carries a ``run_id`` and the file currently being processed, so a
single document's story can be pulled out of an interleaved log with one filter.
Those two values are propagated with :mod:`contextvars` rather than threaded
through every call signature.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Iterator
from uuid import uuid4

from config import LoggingConfig, PathConfig
from utils.paths import ensure_dir, long_path

__all__ = [
    "setup_logging",
    "get_logger",
    "new_run_id",
    "current_run_id",
    "processing_file",
    "log_event",
]

_run_id: ContextVar[str] = ContextVar("run_id", default="-")
_current_file: ContextVar[str] = ContextVar("current_file", default="-")

#: Attributes present on every LogRecord by default; anything else attached to
#: a record is treated as structured payload by the JSONL formatter.
_STANDARD_ATTRS: Final[frozenset[str]] = frozenset(
    logging.LogRecord("", 0, "", 0, "", None, None).__dict__
) | {"message", "asctime", "taskName"}


def new_run_id() -> str:
    """Generate and install a run identifier for the current context."""
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid4().hex[:6]}"
    _run_id.set(run_id)
    return run_id


def current_run_id() -> str:
    """Return the active run identifier."""
    return _run_id.get()


@contextmanager
def processing_file(name: str) -> Iterator[None]:
    """Tag every log record emitted inside the block with *name*."""
    token = _current_file.set(name)
    try:
        yield
    finally:
        _current_file.reset(token)


class _ContextFilter(logging.Filter):
    """Inject the run id and current file onto every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = _run_id.get()
        record.current_file = _current_file.get()
        return True


class _JsonlFormatter(logging.Formatter):
    """Render a record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "run_id": getattr(record, "run_id", "-"),
            "file": getattr(record, "current_file", "-"),
            "message": record.getMessage(),
        }

        # Anything passed via logger.info(..., extra={...}) becomes queryable.
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and key not in payload:
                payload[key] = _json_safe(value)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False, default=str)


def _json_safe(value: Any) -> Any:
    """Best-effort conversion of *value* into something JSON-serialisable."""
    if isinstance(value, (str, int, float, bool, type(None))):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


class _SafeStreamHandler(logging.StreamHandler):
    """Console handler that survives un-encodable characters.

    Document names in this corpus contain en-dashes and other non-ASCII
    characters. On a legacy Windows console those raise ``UnicodeEncodeError``
    mid-run; losing the whole run to a logging error would be absurd.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            super().emit(record)
        except UnicodeEncodeError:
            encoding = getattr(self.stream, "encoding", "ascii") or "ascii"
            try:
                message = self.format(record).encode(encoding, "replace").decode(encoding)
                self.stream.write(message + self.terminator)
                self.flush()
            except Exception:  # pragma: no cover - never let logging kill a run
                self.handleError(record)


def setup_logging(
    logging_config: LoggingConfig,
    path_config: PathConfig,
    *,
    run_id: str | None = None,
    verbose: bool = False,
) -> str:
    """Configure root logging for a run and return the run identifier.

    Safe to call more than once: existing handlers installed by this function
    are removed first, so repeated calls in tests do not duplicate output.

    Args:
        logging_config: Levels, formats and rotation policy.
        path_config: Supplies the log directories.
        run_id: Reuse an existing identifier instead of generating one.
        verbose: Force DEBUG on the console sink.

    Returns:
        The active run identifier.
    """
    ensure_dir(path_config.logs_dir)
    ensure_dir(path_config.run_logs_dir)

    active_run_id = run_id or new_run_id()
    _run_id.set(active_run_id)

    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_docex_managed", False):
            root.removeHandler(handler)
            handler.close()

    root.setLevel(logging.DEBUG)  # Handlers do the real level filtering.
    context_filter = _ContextFilter()

    console = _SafeStreamHandler(stream=sys.stdout)
    console.setLevel(logging.DEBUG if verbose else logging_config.console_level)
    console.setFormatter(
        logging.Formatter(logging_config.console_format, datefmt=logging_config.date_format)
    )
    console.addFilter(context_filter)

    text_file = logging.handlers.RotatingFileHandler(
        filename=long_path(path_config.logs_dir / logging_config.log_filename),
        maxBytes=logging_config.max_bytes,
        backupCount=logging_config.backup_count,
        encoding="utf-8",
    )
    text_file.setLevel(logging_config.file_level)
    text_file.setFormatter(
        logging.Formatter(logging_config.file_format, datefmt=logging_config.date_format)
    )
    text_file.addFilter(context_filter)

    handlers: list[logging.Handler] = [console, text_file]

    if logging_config.jsonl_enabled:
        jsonl = logging.FileHandler(
            filename=long_path(path_config.run_logs_dir / f"{active_run_id}.jsonl"),
            encoding="utf-8",
        )
        jsonl.setLevel(logging.DEBUG)
        jsonl.setFormatter(_JsonlFormatter())
        jsonl.addFilter(context_filter)
        handlers.append(jsonl)

    for handler in handlers:
        handler._docex_managed = True  # type: ignore[attr-defined]
        root.addHandler(handler)

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    logging.getLogger("pdfplumber").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)

    return active_run_id


def get_logger(name: str) -> logging.Logger:
    """Return a module logger. Use ``get_logger(__name__)``."""
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    level: int = logging.INFO,
    message: str | None = None,
    **fields: Any,
) -> None:
    """Emit a structured event.

    The text sinks show *message*; the JSONL sink additionally captures
    ``event`` and every keyword as queryable fields.

    >>> log_event(log, "extraction.failed", message="bad file", pages=0)  # doctest: +SKIP
    """
    logger.log(level, message or event, extra={"event": event, **fields})
