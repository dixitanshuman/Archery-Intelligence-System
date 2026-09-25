"""The guards that refuse a publish before anything is written."""

from __future__ import annotations

from webapp_publisher.runner import Document, guard

GOOD = {"aai_id": "A", "name": "A", "categories": [{"key": "RM70", "rating": {"final_points": 1}}]}


def archers(n, doc=GOOD):
    return [Document("archer", f"A{i}", "all", {**doc, "aai_id": f"A{i}"}) for i in range(n)]


def test_a_healthy_publish_passes():
    assert guard(archers(100), previous_archers=100, rated={("A1", "RM70")},
                 limit_bytes=10**9) == []


def test_losing_more_than_two_percent_of_archers_is_refused():
    reasons = guard(archers(97), previous_archers=100, rated=set(), limit_bytes=10**9)
    assert any("97 archer documents" in r for r in reasons)
    assert guard(archers(98), previous_archers=100, rated=set(), limit_bytes=10**9) == []


def test_the_first_publish_has_nothing_to_compare_with():
    assert guard(archers(5), previous_archers=None, rated=set(), limit_bytes=10**9) == []


def test_a_document_missing_its_keys_is_refused():
    reasons = guard([Document("archer", "A0", "all", {"aai_id": "A0"})], previous_archers=None,
                    rated=set(), limit_bytes=10**9)
    assert any("missing" in r for r in reasons)


def test_too_big_for_the_site_project_is_refused():
    reasons = guard(archers(10), previous_archers=None, rated=set(), limit_bytes=100)
    assert any("80%" in r for r in reasons)


def test_rated_archers_without_their_rating_are_refused_past_one_percent():
    rated = {(f"A{i}", "RW70") for i in range(10)}
    reasons = guard(archers(10), previous_archers=None, rated=rated, limit_bytes=10**9)
    assert any("rating" in r for r in reasons)


def test_a_rated_archer_with_no_document_at_all_counts_as_unrated():
    rated = {(f"A{i}", "RM70") for i in range(10)} | {("B0", "RM70")}
    reasons = guard(archers(10), previous_archers=None, rated=rated, limit_bytes=10**9)
    assert any("rating" in r for r in reasons)


def test_a_null_final_points_counts_as_unrated():
    null_rating = {"aai_id": "A", "name": "A",
                   "categories": [{"key": "RM70", "rating": {"final_points": None}}]}
    docs = archers(10, doc=null_rating)
    rated = {(f"A{i}", "RM70") for i in range(10)}
    reasons = guard(docs, previous_archers=None, rated=rated, limit_bytes=10**9)
    assert any("rating" in r for r in reasons)
