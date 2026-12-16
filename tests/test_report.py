import pandas as pd

from src.report import build_report, detect_language, fallback_answer, pick_chart
from src.executor import QueryResult


def test_language_detection():
    assert detect_language("إجمالي المبيعات") == "ar"
    assert detect_language("total sales") == "en"


def test_single_number_becomes_kpi():
    frame = pd.DataFrame({"revenue": [4982.95]})
    chart = pick_chart(frame)
    assert chart.kind == "kpi"


def test_category_and_number_becomes_bar():
    frame = pd.DataFrame({"category": ["A", "B"], "revenue": [10.0, 20.0]})
    chart = pick_chart(frame)
    assert chart.kind == "bar"
    assert chart.x == "category"


def test_month_and_number_becomes_line():
    frame = pd.DataFrame({"month": ["2026-09", "2026-10"], "revenue": [10.0, 20.0]})
    chart = pick_chart(frame)
    assert chart.kind == "line"


def test_text_only_result_has_no_chart():
    frame = pd.DataFrame({"customer_name": ["A", "B"]})
    assert pick_chart(frame) is None


def test_empty_result_has_no_chart():
    assert pick_chart(pd.DataFrame()) is None


def test_fallback_answer_is_used_without_a_model():
    result = QueryResult(sql="SELECT 1", columns=["revenue"], rows=[(4982.95,)])
    report = build_report("إجمالي المبيعات", "SELECT 1", result, llm=None)
    assert report.answer
    assert report.row_count == 1


def test_model_answer_is_used_when_available():
    class FakeLLM:
        def answer_for(self, **kwargs):
            return "Sales were 4,982.95 in November."

    result = QueryResult(sql="SELECT 1", columns=["revenue"], rows=[(4982.95,)])
    report = build_report("revenue in november", "SELECT 1", result, llm=FakeLLM())
    assert report.answer == "Sales were 4,982.95 in November."
