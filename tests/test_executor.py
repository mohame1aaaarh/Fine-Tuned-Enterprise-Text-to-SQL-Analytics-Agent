import pytest

from src.executor import QueryError, run_query


def test_query_returns_rows_and_columns(db):
    result = run_query(db, "SELECT country, COUNT(*) AS n FROM customers GROUP BY country")
    assert result.columns == ["country", "n"]
    assert result.row_count == 5
    frame = result.to_dataframe()
    assert list(frame.columns) == ["country", "n"]


def test_broken_sql_raises_query_error(db):
    with pytest.raises(QueryError):
        run_query(db, "SELECT no_such_column FROM customers")


def test_runaway_query_is_stopped(db):
    runaway = (
        "WITH RECURSIVE counter(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM counter) "
        "SELECT COUNT(*) FROM counter"
    )
    with pytest.raises(QueryError):
        run_query(db, runaway, timeout_s=1)
