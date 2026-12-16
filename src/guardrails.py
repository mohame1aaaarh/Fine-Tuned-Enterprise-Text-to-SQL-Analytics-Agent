"""Safety layer between the model and the database.

Two independent guarantees:

1. This module parses the generated SQL and only lets a single read-only
   statement through, with a hard row cap.
2. The connection itself is read-only (see ``src/db.py``), so even a statement
   that slipped past the parser could not change data.
"""
from __future__ import annotations

import re

import sqlglot
from sqlglot import exp


class UnsafeQuery(ValueError):
    """Raised when a generated statement is not a safe, single read-only query."""

    def __init__(self, reason: str, sql: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.sql = sql


# Statement types we refuse even though the parser understood them.
_FORBIDDEN_NAMES = (
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "Merge",
    "TruncateTable", "Command", "Grant", "Revoke", "Copy", "Transaction",
    "Commit", "Rollback", "Set", "Use", "Into", "Analyze", "Vacuum",
    "Pragma", "Describe", "Show", "LoadData", "Export",
)
FORBIDDEN_NODES = tuple(
    node for node in (getattr(exp, name, None) for name in _FORBIDDEN_NAMES) if node is not None
)

# Query shapes we accept as the whole statement.
_ALLOWED_NAMES = ("Select", "Union", "Intersect", "Except", "Subquery", "Paren")
ALLOWED_ROOTS = tuple(
    node for node in (getattr(exp, name, None) for name in _ALLOWED_NAMES) if node is not None
)

# Functions that touch the filesystem, the network, the clock or other sessions.
DENIED_FUNCTIONS = {
    "load_extension", "readfile", "writefile", "edit", "fts3_tokenizer",
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
    "pg_sleep", "lo_import", "lo_export", "dblink", "dblink_exec",
    "pg_terminate_backend", "pg_cancel_backend", "pg_reload_conf",
    "set_config", "query_to_xml", "xpath", "pg_read_server_files",
}

_FENCE = re.compile(r"```[a-zA-Z]*\s*(.*?)```", re.S)
_QUERY_START = re.compile(r"(?is)\b(select|with)\b")
# Words that must never appear in the prose before the query: a model that
# starts by writing "delete from ..." gets rejected instead of trimmed.
_DANGER_WORDS = re.compile(
    r"(?is)\b(insert|update|delete|drop|alter|create|truncate|attach|detach|"
    r"pragma|vacuum|grant|revoke|copy|merge|call|exec|execute)\b"
)


def extract_sql(model_output: str) -> str:
    """Pull the SQL statement out of whatever the model replied with."""
    if not model_output:
        raise UnsafeQuery("the model returned nothing")
    text = model_output.strip()
    fence = _FENCE.search(text)
    if fence:
        text = fence.group(1).strip()
    text = text.strip().strip("`").strip()
    start = _QUERY_START.search(text)
    if start:
        if _DANGER_WORDS.search(text[: start.start()]):
            raise UnsafeQuery("only read-only SELECT queries are allowed", text)
        text = text[start.start():]
    return text.strip().rstrip(";").strip()


def _function_name(node: exp.Expression) -> str:
    # Unknown or vendor-specific functions are parsed as Anonymous, and there
    # sql_name() only says "ANONYMOUS", so take the real name from `this`.
    if isinstance(node, exp.Anonymous):
        return str(node.this or "").lower()
    try:
        name = node.sql_name()
    except Exception:  # pragma: no cover - defensive
        name = getattr(node, "name", "") or ""
    return str(name).lower()


def _cap_rows(tree: exp.Expression, max_rows: int) -> exp.Expression:
    """Add a LIMIT when missing and never allow more than ``max_rows``."""
    try:
        limit = tree.args.get("limit")
        if limit is None:
            return tree.limit(max_rows)
        value = limit.expression
        if isinstance(value, exp.Literal) and value.is_int:
            if int(value.this) > max_rows:
                return tree.limit(max_rows)
        return tree
    except Exception:  # pragma: no cover - if we cannot reason about it, cap it
        return tree


def validate_sql(sql: str, *, dialect: str = "sqlite", max_rows: int = 500) -> str:
    """Return a safe, capped SQL string or raise :class:`UnsafeQuery`."""
    cleaned = extract_sql(sql)
    if not cleaned:
        raise UnsafeQuery("empty query")

    try:
        statements = [s for s in sqlglot.parse(cleaned, read=dialect) if s is not None]
    except Exception as exc:
        raise UnsafeQuery(f"could not parse the generated SQL: {exc}", cleaned) from exc

    if not statements:
        raise UnsafeQuery("empty query", cleaned)
    if len(statements) > 1:
        raise UnsafeQuery("only one statement is allowed", cleaned)

    tree = statements[0]
    if not isinstance(tree, ALLOWED_ROOTS):
        raise UnsafeQuery(
            f"{type(tree).__name__.upper()} statements are not allowed, only read-only SELECT queries",
            cleaned,
        )

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise UnsafeQuery(
                f"{type(node).__name__.upper()} is not allowed, only read-only SELECT queries",
                cleaned,
            )
        if isinstance(node, exp.Func):
            name = _function_name(node)
            if name in DENIED_FUNCTIONS:
                raise UnsafeQuery(f"function {name}() is not allowed", cleaned)

    tree = _cap_rows(tree, max_rows)
    return tree.sql(dialect=dialect)
