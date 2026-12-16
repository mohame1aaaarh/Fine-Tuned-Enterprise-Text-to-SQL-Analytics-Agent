from src.evaluation import accuracy, canonical, results_match
from src.evaluation import QuestionResult


def test_column_order_is_ignored():
    assert results_match(["a", "b"], [(1, "x")], ["b", "a"], [("x", 1)])


def test_row_order_is_ignored():
    assert results_match(["a"], [(1,), (2,)], ["a"], [(2,), (1,)])


def test_floats_are_compared_at_two_decimals():
    assert results_match(["v"], [(4982.9500001,)], ["value"], [(4982.95,)])


def test_integer_and_float_compare_equal():
    assert results_match(["v"], [(14821,)], ["v"], [(14821.0,)])


def test_different_values_do_not_match():
    assert not results_match(["v"], [(1,)], ["v"], [(2,)])


def test_missing_row_does_not_match():
    assert not results_match(["a"], [(1,), (2,)], ["a"], [(1,)])


def test_same_column_names_in_another_order_match():
    assert results_match(["status", "orders"], [("Completed", 45)], ["orders", "status"], [(45, "Completed")])


def test_different_column_names_in_another_order_do_not_match():
    assert not results_match(["status", "orders"], [("Completed", 45)], ["حالة", "عدد"], [(45, "Completed")])


def test_canonical_keeps_column_position():
    counter = canonical(["b", "a"], [(1, 2)])
    assert counter[(1, 2)] == 1


def test_accuracy():
    results = [
        QuestionResult(id=1, question="q", passed=True),
        QuestionResult(id=2, question="q", passed=False),
    ]
    assert accuracy(results) == 0.5
    assert accuracy([]) == 0.0


def test_benchmark_harness_runs_against_the_demo_database(db):
    from src.evaluation import load_questions, run_benchmark
    from src.pipeline import Pipeline
    from tests.conftest import FakeLLM

    questions = load_questions("eval/questions.json")[:3]
    # A model that answers each question with the reference query must score 3/3.
    llm = FakeLLM([question["gold_sql"] for question in questions])
    results = run_benchmark(Pipeline(db, llm, max_rows=500), questions)

    assert len(results) == 3
    assert accuracy(results) == 1.0
