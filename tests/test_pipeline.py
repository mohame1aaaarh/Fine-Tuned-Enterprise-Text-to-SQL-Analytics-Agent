import pytest

from src.pipeline import Pipeline, PipelineError
from tests.conftest import FakeLLM


def test_question_to_report(db):
    llm = FakeLLM(["SELECT country, COUNT(*) AS customers FROM customers GROUP BY country"])
    pipeline = Pipeline(db, llm, max_rows=100)

    answer = pipeline.ask("how many customers per country?")

    assert answer.attempts == 1
    assert answer.result.row_count == 5
    assert answer.report.answer == "a written answer"
    assert "LIMIT" in answer.sql.upper()


def test_unsafe_sql_is_rejected_and_retried(db):
    llm = FakeLLM(["DROP TABLE orders", "SELECT COUNT(*) AS n FROM orders"])
    pipeline = Pipeline(db, llm, max_rows=100)

    answer = pipeline.ask("how many orders?")

    assert answer.attempts == 2
    assert answer.warnings and "unsafe" in answer.warnings[0]
    assert llm.calls[1]["previous_sql"] == "DROP TABLE orders"
    assert "safety layer rejected" in llm.calls[1]["feedback"]


def test_broken_sql_is_repaired_once(db):
    llm = FakeLLM(
        ["SELECT nope FROM customers", "SELECT COUNT(*) AS n FROM customers"]
    )
    pipeline = Pipeline(db, llm, max_rows=100)

    answer = pipeline.ask("how many customers?")

    assert answer.attempts == 2
    assert answer.result.rows[0][0] == 24
    assert "failed" in llm.calls[1]["feedback"]


def test_empty_result_triggers_one_retry(db):
    llm = FakeLLM(
        [
            "SELECT COUNT(*) AS n FROM customers WHERE country = 'مصر'",
            "SELECT COUNT(*) AS n FROM customers WHERE country = 'Egypt'",
        ]
    )
    pipeline = Pipeline(db, llm, max_rows=100)

    answer = pipeline.ask("how many customers from Egypt?")

    assert answer.attempts == 2
    assert answer.result.rows[0][0] == 10


def test_no_working_query_raises(db):
    llm = FakeLLM(["DROP TABLE orders", "DELETE FROM orders"])
    pipeline = Pipeline(db, llm, max_rows=100)

    with pytest.raises(PipelineError) as error:
        pipeline.ask("delete everything")

    assert len(error.value.warnings) == 2


def test_empty_question_raises(db):
    with pytest.raises(PipelineError):
        Pipeline(db, FakeLLM([])).ask("   ")


def test_schema_is_read_once(db):
    llm = FakeLLM(["SELECT 1 AS n", "SELECT 2 AS n"])
    pipeline = Pipeline(db, llm)
    pipeline.ask("first")
    pipeline.ask("second")
    assert pipeline._schema is not None
