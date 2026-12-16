"""Execution accuracy: does the generated query return the same rows as the reference query?

Column order and column names are ignored, row order is ignored, floats are
compared at two decimal places. Everything else must match.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .executor import QueryError, run_query


def _normalize_value(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, int):
        return value
    text = str(value).strip()
    try:
        return round(float(text), 2)
    except ValueError:
        return text


def canonical(columns: list[str], rows: list[tuple]) -> Counter:
    """A multiset of rows, with columns aligned by name instead of position."""
    names = [str(column).strip().lower() for column in columns]
    order = sorted(range(len(names)), key=lambda index: names[index])
    aligned = [tuple(_normalize_value(row[index]) for index in order) for row in rows]
    return Counter(aligned)


def results_match(columns_a, rows_a, columns_b, rows_b) -> bool:
    if len(columns_a) != len(columns_b):
        return False
    if len(rows_a) != len(rows_b):
        return False
    return canonical(columns_a, rows_a) == canonical(columns_b, rows_b)


@dataclass
class QuestionResult:
    id: int
    question: str
    passed: bool
    generated_sql: str = ""
    attempts: int = 0
    error: str = ""
    warnings: list[str] = field(default_factory=list)


def load_questions(path: str | Path) -> list[dict]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return payload["questions"] if isinstance(payload, dict) else payload


def run_benchmark(pipeline, questions: list[dict], on_progress=None) -> list[QuestionResult]:
    results: list[QuestionResult] = []
    for item in questions:
        outcome = QuestionResult(id=item["id"], question=item["question"], passed=False)
        try:
            answer = pipeline.ask(item["question"])
        except Exception as exc:  # noqa: BLE001 - a failed question is a failed question
            outcome.error = str(exc)
            results.append(outcome)
            if on_progress:
                on_progress(outcome)
            continue

        outcome.generated_sql = answer.sql
        outcome.attempts = answer.attempts
        outcome.warnings = list(answer.warnings)

        try:
            reference = run_query(pipeline.db, item["gold_sql"], timeout_s=pipeline.query_timeout_s)
        except QueryError as exc:
            outcome.error = f"reference query failed: {exc}"
            results.append(outcome)
            if on_progress:
                on_progress(outcome)
            continue

        outcome.passed = results_match(
            answer.result.columns, answer.result.rows, reference.columns, reference.rows
        )
        results.append(outcome)
        if on_progress:
            on_progress(outcome)
    return results


def accuracy(results: list[QuestionResult]) -> float:
    if not results:
        return 0.0
    return sum(1 for result in results if result.passed) / len(results)


def to_markdown(results: list[QuestionResult], *, model: str, database: str) -> str:
    passed = sum(1 for result in results if result.passed)
    lines = [
        "# Text-to-SQL evaluation",
        "",
        f"- model: `{model}`",
        f"- database: `{database}`",
        f"- questions: {len(results)}",
        f"- **execution accuracy: {passed}/{len(results)} ({accuracy(results) * 100:.1f}%)**",
        "",
        "| # | passed | attempts | question |",
        "| --- | --- | --- | --- |",
    ]
    for result in results:
        mark = "yes" if result.passed else "no"
        question = result.question.replace("|", "\\|")
        lines.append(f"| {result.id} | {mark} | {result.attempts or '-'} | {question} |")

    failures = [result for result in results if not result.passed]
    if failures:
        lines += ["", "## Failures", ""]
        for result in failures:
            lines.append(f"### {result.id}. {result.question}")
            if result.error:
                lines.append(f"- error: {result.error}")
            if result.generated_sql:
                lines += ["- generated SQL:", "", "```sql", result.generated_sql, "```", ""]
    return "\n".join(lines) + "\n"
