"""The rating model has a recorded baseline, and v1 must still reproduce it.

This is the safety net for the whole v2 change: the rename must not move a
number, and selecting v1 afterwards must give back exactly what the system gave
before v2 existed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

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

    assert capture() == _load()


def test_the_golden_file_is_not_empty():
    rows = _load()
    assert len(rows) > 2500, "a baseline this small means the sources were not found"
    assert all(set(r) == {"id", "cat", "final", "peak", "consistency", "form"} for r in rows)
