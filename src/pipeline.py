"""Question in, report out: generate, validate, run, repair once, summarise."""
from __future__ import annotations

from dataclasses import dataclass, field

from .db import Database
from .executor import QueryError, QueryResult, run_query
from .guardrails import UnsafeQuery, validate_sql
from .report import Report, build_report


def _looks_suspicious(result: QueryResult) -> bool:
    """An empty result, or a single zero, usually means the filters missed the data.

    A wrong text value ('مصر' instead of the stored 'Egypt') comes back as
    "0 rows" or "0", never as an error, so it deserves one repair attempt.
    """
    if result.row_count == 0:
        return True
    if result.row_count == 1 and len(result.columns) == 1:
        value = result.rows[0][0]
        return value is None or value == 0
    return False


class PipelineError(RuntimeError):
    """Raised when no safe query could be produced within the attempt budget."""

    def __init__(self, message: str, warnings: list[str] | None = None):
        super().__init__(message)
        self.warnings = warnings or []


@dataclass
class Answer:
    question: str
    sql: str
    attempts: int
    result: QueryResult
    report: Report
    warnings: list[str] = field(default_factory=list)


class Pipeline:
    def __init__(
        self,
        db: Database,
        llm,
        *,
        max_rows: int = 500,
        max_attempts: int = 2,
        query_timeout_s: int = 15,
        summarize: bool = True,
    ):
        self.db = db
        self.llm = llm
        self.max_rows = max_rows
        self.max_attempts = max(1, max_attempts)
        self.query_timeout_s = query_timeout_s
        self.summarize = summarize
        self._schema: str | None = None

    @property
    def schema(self) -> str:
        if self._schema is None:
            self._schema = self.db.schema_text()
        return self._schema

    def ask(self, question: str) -> Answer:
        question = (question or "").strip()
        if not question:
            raise PipelineError("the question is empty")

        warnings: list[str] = []
        previous_sql: str | None = None
        feedback: str | None = None

        for attempt in range(1, self.max_attempts + 1):
            raw_sql = self.llm.sql_for(
                question,
                self.schema,
                self.db.dialect,
                previous_sql=previous_sql,
                feedback=feedback,
            )

            try:
                sql = validate_sql(raw_sql, dialect=self.db.dialect, max_rows=self.max_rows)
            except UnsafeQuery as exc:
                warnings.append(f"attempt {attempt}: unsafe query rejected ({exc.reason})")
                previous_sql = raw_sql
                feedback = (
                    f"The safety layer rejected that query: {exc.reason}. "
                    "Return one read-only SELECT statement."
                )
                continue

            try:
                result = run_query(self.db, sql, timeout_s=self.query_timeout_s)
            except QueryError as exc:
                warnings.append(f"attempt {attempt}: query failed ({exc})")
                previous_sql = sql
                feedback = f"The previous query failed with: {exc}. Fix it and return one query."
                continue

            if _looks_suspicious(result) and attempt < self.max_attempts:
                warnings.append(f"attempt {attempt}: empty or zero result, retrying once")
                previous_sql = sql
                feedback = (
                    "The previous query ran but returned no rows, or a single zero. "
                    "Check the text values and date ranges against the values stored in the schema "
                    "(the data may be in another language than the question), then return one corrected query."
                )
                continue

            report = build_report(question, sql, result, llm=self.llm if self.summarize else None)
            return Answer(
                question=question,
                sql=sql,
                attempts=attempt,
                result=result,
                report=report,
                warnings=warnings,
            )

        raise PipelineError(
            "could not produce a working query for that question", warnings
        )
