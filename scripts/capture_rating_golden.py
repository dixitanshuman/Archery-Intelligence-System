"""Record every archer's rating, so a later model change can prove what moved.

Run before any change to the rating model, and again under RATING_MODEL=v1
afterwards: the two must agree exactly. The keys are the new measure names even
though this runs against the old code, so the file survives the rename.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from webapp_publisher.rating import ratings_from_pipeline, run_pipeline

#: Fixed so the file is reproducible: a moving "today" would move the two-year
#: window and make every rerun disagree with the last for no reason.
AS_AT = date(2026, 9, 29)
OUT = Path("tests/golden/rating_v1.json")


def capture(today: date = AS_AT) -> list[dict]:
    ratings = ratings_from_pipeline(run_pipeline(today))
    rows = [
        {
            "id": aai_id,
            "cat": key,
            "final": value["final_points"],
            "peak": value["potential"]["points"],
            "consistency": value["average"]["points"],
            "form": value["form"]["points"],
        }
        for (aai_id, key), value in ratings.items()
    ]
    rows.sort(key=lambda r: (r["id"], r["cat"]))
    return rows


if __name__ == "__main__":
    rows = capture()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"wrote {len(rows)} ratings to {OUT}")
