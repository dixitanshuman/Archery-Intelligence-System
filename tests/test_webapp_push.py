import pytest

from webapp_publisher import push


def test_rows_to_copy_carries_every_column_the_site_table_needs():
    rows = [("archer", "AAI-1387", "all", '{"x":1}')]
    assert push.copy_columns() == ("kind", "key", "filter", "doc", "run_id")
    assert push.row_for(rows[0], run_id=7) == ("archer", "AAI-1387", "all", '{"x":1}', 7)


def test_nothing_to_push_is_an_error_not_an_empty_site():
    with pytest.raises(push.PushError, match="no finished publish"):
        push.check_source(None)


def test_a_publish_with_no_documents_is_refused():
    with pytest.raises(push.PushError, match="0 documents"):
        push.check_source({"run_id": 4, "documents": 0, "bytes": 0})


def test_a_sound_publish_passes_the_check():
    row = {"run_id": 4, "documents": 1200, "bytes": 10_800_000}
    assert push.check_source(row) is row


def test_every_insert_parameter_is_one_psycopg_will_adapt():
    """A source row shaped like ``latest_run`` returns it (dict_row: notes is a dict).

    Inserted into the LOCAL publish_runs and rolled back, so adaptation is proved for
    real. Without it only a live push would find a parameter psycopg refuses.
    """
    from datetime import date, datetime, timezone

    from database.connection import connect

    source = {"run_id": 50, "documents": 2585, "bytes": 45_300_000,
              "national_as_of": datetime(2026, 9, 1, 12, 30, tzinfo=timezone.utc),
              "world_as_of": date(2026, 8, 30),
              "notes": {"archers": 1200, "photos": 3, "seconds": 41.5}}
    with connect() as conn:
        try:
            run_id = conn.execute(push.INSERT_RUN, push.run_params(source)).fetchone()["run_id"]
            stored = conn.execute("select documents, bytes, notes, world_as_of "
                                  "from webapp.publish_runs where run_id = %s", (run_id,)).fetchone()
        finally:
            conn.rollback()
    assert stored["documents"] == 2585 and stored["bytes"] == 45_300_000
    assert stored["notes"] == source["notes"]
    assert stored["world_as_of"] == date(2026, 8, 30)


def test_a_document_under_review_goes_to_staging_and_not_to_the_live_site(monkeypatch):
    monkeypatch.setattr(push, "HELD", ("under-review",))
    assert push.held_for("live") == ["under-review"]
    assert push.held_for("staging") == []


def test_the_national_ranking_is_released_to_the_live_site():
    assert "national-ranking" not in push.held_for("live")
