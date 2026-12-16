"""Connect to any SQLite or PostgreSQL database and describe it.

The assistant never needs a hand-written schema: it reads tables, columns,
types, keys and a few sample values straight from the database, which is also
what lets the model filter on the values that are actually stored
('Egypt', not the Arabic word for Egypt).
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator


class DatabaseError(RuntimeError):
    """Raised when the database cannot be opened or described."""


@dataclass
class Column:
    name: str
    type: str
    nullable: bool = True
    primary_key: bool = False


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    row_count: int | None = None
    sample_values: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class ForeignKey:
    table: str
    column: str
    ref_table: str
    ref_column: str


SAMPLE_ROW_LIMIT = 200_000  # skip sampling on very large tables


class Database:
    """A read-only handle on a SQLite file or a PostgreSQL database."""

    def __init__(self, url: str, *, timeout_s: int = 15, sample_values: bool = True):
        self.url = url
        self.timeout_s = timeout_s
        self.sample_values = sample_values
        self.dialect, self._target = self._parse(url)

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _parse(url: str) -> tuple[str, str]:
        url = (url or "").strip()
        if not url:
            raise DatabaseError("no database given")
        if url.startswith(("postgres://", "postgresql://")):
            return "postgres", url
        if url.startswith("sqlite:///"):
            return "sqlite", url[len("sqlite:///"):]
        if url.startswith("sqlite://"):
            return "sqlite", url[len("sqlite://"):]
        return "sqlite", url

    @contextmanager
    def connect(self, *, timeout_s: int | None = None) -> Iterator[object]:
        """Open a read-only connection (writes are impossible, not just blocked)."""
        timeout = timeout_s or self.timeout_s
        if self.dialect == "sqlite":
            path = Path(self._target).expanduser()
            if not path.exists():
                raise DatabaseError(f"SQLite database not found: {path}")
            conn = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()
            return

        try:
            import psycopg2
        except ImportError as exc:  # pragma: no cover - depends on install
            raise DatabaseError(
                "PostgreSQL needs psycopg2: pip install psycopg2-binary"
            ) from exc

        conn = psycopg2.connect(
            self._target,
            options=f"-c default_transaction_read_only=on -c statement_timeout={timeout * 1000}",
        )
        try:
            yield conn
        finally:
            conn.close()

    # ------------------------------------------------------------- structure
    def tables(self) -> list[Table]:
        if self.dialect == "sqlite":
            return self._sqlite_tables()
        return self._postgres_tables()

    def foreign_keys(self) -> list[ForeignKey]:
        if self.dialect == "sqlite":
            return self._sqlite_foreign_keys()
        return self._postgres_foreign_keys()

    def _sqlite_tables(self) -> list[Table]:
        tables: list[Table] = []
        with self.connect() as conn:
            names = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' "
                    "ORDER BY name"
                )
            ]
            for name in names:
                columns = [
                    Column(
                        name=row[1],
                        type=(row[2] or "TEXT").upper(),
                        nullable=not row[3],
                        primary_key=bool(row[5]),
                    )
                    for row in conn.execute(f'PRAGMA table_info("{name}")')
                ]
                tables.append(Table(name=name, columns=columns))
        for table in tables:
            self._fill_counts_and_samples(table)
        return tables

    def _postgres_tables(self) -> list[Table]:
        tables: list[Table] = []
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_schema, table_name
                    FROM information_schema.tables
                    WHERE table_type IN ('BASE TABLE', 'VIEW')
                      AND table_schema NOT IN ('pg_catalog', 'information_schema')
                    ORDER BY table_schema, table_name
                    """
                )
                for schema, name in cur.fetchall():
                    cur.execute(
                        """
                        SELECT column_name, data_type, is_nullable,
                               EXISTS (
                                   SELECT 1 FROM information_schema.table_constraints tc
                                   JOIN information_schema.key_column_usage kcu
                                     ON kcu.constraint_name = tc.constraint_name
                                   WHERE tc.constraint_type = 'PRIMARY KEY'
                                     AND tc.table_schema = %s AND tc.table_name = %s
                                     AND kcu.column_name = c.column_name
                               )
                        FROM information_schema.columns c
                        WHERE table_schema = %s AND table_name = %s
                        ORDER BY ordinal_position
                        """,
                        (schema, name, schema, name),
                    )
                    columns = [
                        Column(
                            name=col,
                            type=(dtype or "text").upper(),
                            nullable=(is_nullable == "YES"),
                            primary_key=bool(pk),
                        )
                        for col, dtype, is_nullable, pk in cur.fetchall()
                    ]
                    full = name if schema in ("public", "") else f"{schema}.{name}"
                    tables.append(Table(name=full, columns=columns))
        for table in tables:
            self._fill_counts_and_samples(table)
        return tables

    def _sqlite_foreign_keys(self) -> list[ForeignKey]:
        keys: list[ForeignKey] = []
        with self.connect() as conn:
            for table in self._table_names():
                for row in conn.execute(f'PRAGMA foreign_key_list("{table}")'):
                    keys.append(ForeignKey(table, row[3], row[2], row[4]))
        return keys

    def _postgres_foreign_keys(self) -> list[ForeignKey]:
        keys: list[ForeignKey] = []
        query = """
            SELECT tc.table_name, kcu.column_name,
                   ccu.table_name, ccu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON kcu.constraint_name = tc.constraint_name
            JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = tc.constraint_name
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema NOT IN ('pg_catalog', 'information_schema')
        """
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                keys = [ForeignKey(*row) for row in cur.fetchall()]
        return keys

    def _table_names(self) -> list[str]:
        with self.connect() as conn:
            return [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') "
                    "AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ]

    def _fill_counts_and_samples(self, table: Table) -> None:
        try:
            with self.connect() as conn:
                if self.dialect == "sqlite":
                    table.row_count = conn.execute(
                        f'SELECT COUNT(*) FROM "{table.name}"'
                    ).fetchone()[0]
                else:
                    with conn.cursor() as cur:
                        cur.execute(f'SELECT COUNT(*) FROM {table.name}')
                        table.row_count = cur.fetchone()[0]

                if not self.sample_values or (table.row_count or 0) > SAMPLE_ROW_LIMIT:
                    return

                for column in table.columns:
                    if column.primary_key:
                        continue
                    if not self._is_textual(column.type):
                        continue
                    values = self._sample_column(table.name, column.name)
                    if values:
                        table.sample_values[column.name] = values
        except Exception:  # pragma: no cover - a broken view must not stop everything
            table.row_count = table.row_count if table.row_count is not None else None

    def _sample_column(self, table: str, column: str) -> list[str]:
        try:
            with self.connect() as conn:
                if self.dialect == "sqlite":
                    rows = conn.execute(
                        f'SELECT DISTINCT "{column}" FROM "{table}" '
                        f'WHERE "{column}" IS NOT NULL LIMIT 5'
                    ).fetchall()
                else:
                    with conn.cursor() as cur:
                        cur.execute(
                            f'SELECT DISTINCT "{column}" FROM {table} '
                            f'WHERE "{column}" IS NOT NULL LIMIT 5'
                        )
                        rows = cur.fetchall()
        except Exception:  # pragma: no cover
            return []
        values = []
        for row in rows:
            text = str(row[0]).strip()
            if text:
                values.append(text[:40])
        return values

    @staticmethod
    def _is_textual(sql_type: str) -> bool:
        sql_type = (sql_type or "").upper()
        return any(token in sql_type for token in ("CHAR", "TEXT", "CLOB", "DATE", "TIME", "UUID"))

    # ---------------------------------------------------------------- output
    def schema_text(self) -> str:
        """A compact schema description for the prompt."""
        tables = self.tables()
        keys = self.foreign_keys()
        fk_by_table: dict[str, list[ForeignKey]] = {}
        for key in keys:
            fk_by_table.setdefault(key.table, []).append(key)

        lines = [
            f"Database engine: {self.dialect}",
            f"Tables: {len(tables)}",
            "",
        ]
        for table in tables:
            count = "" if table.row_count is None else f" ({table.row_count} rows)"
            lines.append(f"TABLE {table.name}{count}")
            for column in table.columns:
                flags = []
                if column.primary_key:
                    flags.append("PRIMARY KEY")
                if not column.nullable:
                    flags.append("NOT NULL")
                flag_text = f"  [{', '.join(flags)}]" if flags else ""
                lines.append(f"  {column.name} {column.type}{flag_text}")
                sample = table.sample_values.get(column.name)
                if sample:
                    shown = ", ".join(f"'{value}'" for value in sample)
                    lines.append(f"    stored values include: {shown}")
            for key in fk_by_table.get(table.name, []):
                lines.append(f"  FOREIGN KEY {key.column} -> {key.ref_table}.{key.ref_column}")
            lines.append("")

        if keys:
            lines.append("JOIN PATHS")
            for key in keys:
                lines.append(f"  {key.table}.{key.column} = {key.ref_table}.{key.ref_column}")
        return "\n".join(lines).strip()
