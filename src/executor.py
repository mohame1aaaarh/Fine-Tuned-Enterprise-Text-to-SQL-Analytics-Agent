"""Run a validated query and return its rows, with a time limit."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field

import pandas as pd

from .db import Database


class QueryError(RuntimeError):
    """Raised when the database refuses or fails to run the query."""


@dataclass
class QueryResult:
    sql: str
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    elapsed_ms: float = 0.0

    @property
    def row_count(self) -> int:
        return len(self.rows)

    def to_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=self.columns)


def run_query(db: Database, sql: str, *, timeout_s: int = 15) -> QueryResult:
    started = time.monotonic()
    if db.dialect == "sqlite":
        columns, rows = _run_sqlite(db, sql, timeout_s)
    else:
        columns, rows = _run_postgres(db, sql, timeout_s)
    return QueryResult(
        sql=sql,
        columns=list(columns),
        rows=[tuple(row) for row in rows],
        elapsed_ms=round((time.monotonic() - started) * 1000, 1),
    )


def _run_sqlite(db: Database, sql: str, timeout_s: int) -> tuple[list[str], list[tuple]]:
    deadline = time.monotonic() + timeout_s
    with db.connect(timeout_s=timeout_s) as conn:
        # Abort a runaway query instead of hanging the app.
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 5000)
        try:
            cursor = conn.execute(sql)
            columns = [description[0] for description in (cursor.description or [])]
            rows = cursor.fetchall()
        except sqlite3.OperationalError as exc:
            message = str(exc)
            if "interrupt" in message.lower():
                raise QueryError(f"the query ran longer than {timeout_s}s and was stopped") from exc
            raise QueryError(message) from exc
        except sqlite3.DatabaseError as exc:
            raise QueryError(str(exc)) from exc
    return columns, rows


def _run_postgres(db: Database, sql: str, timeout_s: int) -> tuple[list[str], list[tuple]]:
    with db.connect(timeout_s=timeout_s) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
                columns = [description[0] for description in (cur.description or [])]
                rows = cur.fetchall()
        except Exception as exc:  # psycopg2 errors carry useful text
            raise QueryError(str(exc)) from exc
    return columns, rows
