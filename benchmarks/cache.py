"""Persisting a collection run so it can be recomputed without re-scraping.

A full run makes a few hundred requests to a public site. Recomputing statistics
or regenerating the workbook should not repeat them, and validation should be
able to re-derive every number offline from exactly the data the run saw. So the
raw records and the selection decisions are written verbatim to JSON and can be
loaded straight back into a :class:`~benchmarks.pipeline.PipelineResult`.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from benchmarks.extraction import ScoreRecord
from benchmarks.pipeline import PipelineResult, SelectionDecision
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path, path_exists

logger = get_logger(__name__)

__all__ = ["save_dataset", "load_dataset"]

_VERSION = 1


def save_dataset(result: PipelineResult, path: Path) -> Path:
    """Write *result* to *path* as JSON."""
    payload = {
        "version": _VERSION,
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duration_seconds": round(result.duration_seconds, 1),
        "shortfalls": result.shortfalls,
        "failures": result.failures,
        "records": [asdict(record) for record in result.records],
        "decisions": [asdict(decision) for decision in result.decisions],
    }
    ensure_dir(path.parent)
    with open(long_path(path), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1)
    logger.info("Cached %d records to %s", len(result.records), path.name)
    return path


def load_dataset(path: Path) -> PipelineResult:
    """Rebuild a :class:`PipelineResult` from a file written by :func:`save_dataset`."""
    if not path_exists(path):
        raise FileNotFoundError(f"No cached benchmark dataset at {path}")

    with open(long_path(path), encoding="utf-8") as handle:
        payload = json.load(handle)

    version = payload.get("version")
    if version != _VERSION:
        raise ValueError(f"Cached dataset is version {version}, expected {_VERSION}")

    result = PipelineResult(
        records=[ScoreRecord(**raw) for raw in payload.get("records", [])],
        decisions=[
            SelectionDecision(
                **{
                    **raw,
                    "ranks_found": tuple(raw.get("ranks_found") or ()),
                    "ranks_missing": tuple(raw.get("ranks_missing") or ()),
                }
            )
            for raw in payload.get("decisions", [])
        ],
        shortfalls=list(payload.get("shortfalls") or []),
        failures=[tuple(f) for f in payload.get("failures") or []],
        duration_seconds=float(payload.get("duration_seconds") or 0.0),
    )
    logger.info("Loaded %d cached records from %s", len(result.records), path.name)
    return result
