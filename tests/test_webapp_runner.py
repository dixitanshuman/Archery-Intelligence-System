"""The guards that refuse a publish before anything is written."""

from __future__ import annotations

import subprocess

from webapp_publisher.runner import Document, add_photos, guard, tracked_photos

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


def test_an_archer_has_a_photo_only_when_its_file_exists(tmp_path):
    (tmp_path / "AAI-2416.jpg").write_bytes(b"jpg")
    docs = [{"aai_id": "AAI-2416"}, {"aai_id": "AAI-7464"}]
    assert add_photos(docs, tmp_path) == 1
    assert [d["photo"] for d in docs] == ["/photos/AAI-2416.jpg", None]
    assert add_photos([{"aai_id": "X"}], tmp_path / "missing") == 0


def test_a_cut_out_is_preferred_to_a_plain_photo(tmp_path):
    for name in ("AAI-1.jpg", "AAI-1.webp", "AAI-2.png", "AAI-2.jpg", "AAI-3.gif"):
        (tmp_path / name).write_bytes(b"x")
    docs = [{"aai_id": "AAI-1"}, {"aai_id": "AAI-2"}, {"aai_id": "AAI-3"}]
    assert add_photos(docs, tmp_path) == 2
    assert [d["photo"] for d in docs] == ["/photos/AAI-1.webp", "/photos/AAI-2.png", None]

def test_a_photo_not_committed_to_git_is_not_linked(tmp_path):
    for name in ("AAI-1.webp", "AAI-2.webp"):
        (tmp_path / name).write_bytes(b"x")
    docs = [{"aai_id": "AAI-1"}, {"aai_id": "AAI-2"}]
    assert add_photos(docs, tmp_path, tracked={"AAI-1.webp"}) == 1
    assert [d["photo"] for d in docs] == ["/photos/AAI-1.webp", None]


def test_tracked_photos_lists_only_the_committed_files(tmp_path):
    git = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    photos = tmp_path / "photos"
    photos.mkdir()
    (photos / "AAI-1.webp").write_bytes(b"x")
    (photos / "AAI-2.webp").write_bytes(b"x")
    git("add", "photos/AAI-1.webp")
    assert tracked_photos(photos) == {"AAI-1.webp"}
    assert tracked_photos(tmp_path / "not-a-dir") is None
