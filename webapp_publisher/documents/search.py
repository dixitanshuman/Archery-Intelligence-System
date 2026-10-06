"""The search index: every archer with a page, for type-ahead search."""

from __future__ import annotations

from typing import Iterable


def build_search_index(archer_docs: Iterable[dict]) -> dict:
    return {"archers": [
        {"id": d["aai_id"], "name": d["name"], "state": d["state"],
         "cats": [c["key"] for c in d["categories"]], "vbf": d["vbf"], "prov": d["provisional_id"]}
        for d in sorted(archer_docs, key=lambda d: (d["name"], d["aai_id"]))
    ]}
