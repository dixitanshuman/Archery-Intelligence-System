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
