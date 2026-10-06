"""The rating model has a recorded baseline, and v1 must still reproduce it.

This is the safety net for the whole v2 change: the rename must not move a
number, and selecting v1 afterwards must give back exactly what the system gave
before v2 existed.

The baseline is a *post-age-rule* v1 baseline, not a pre-branch reference: it was
rewritten at commit 7183d34, when the calendar-year age rule moved 74 archers
(that rule is a correction and applies under v1 too). It is real evidence that v1
has not drifted since then, but only the branch history is the pre-branch record.

The golden file is committed but the source workbooks under ``Results/`` are
git-ignored, so on a fresh clone the corpus is absent: the pipeline test skips
there rather than erroring.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.errors import ExtractionError

GOLDEN = Path("tests/golden/rating_v1.json")

pytestmark = pytest.mark.skipif(
    not GOLDEN.exists(), reason="golden file not captured; run scripts/capture_rating_golden.py"
)


def _load() -> list[dict]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


@pytest.mark.slow
def test_v1_reproduces_the_recorded_ratings(monkeypatch):
    monkeypatch.setenv("DOCEX_RATING_MODEL", "v1")
    from scripts.capture_rating_golden import capture

    try:
        recomputed = capture()
    except ExtractionError as exc:
        # Only the "inputs not found" case is a missing corpus; any other
        # failure, with the workbooks present, is a real error and must show.
        if "Could not find these inputs" not in str(exc):
            raise
        pytest.skip(f"source workbooks are not present (Results/ is git-ignored): {exc}")

    assert recomputed == _load()


def test_the_golden_file_is_not_empty():
    rows = _load()
    assert len(rows) > 2500, "a baseline this small means the sources were not found"
    assert all(set(r) == {"id", "cat", "final", "peak", "consistency", "form"} for r in rows)
