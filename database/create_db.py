"""Build the demo SQLite database from schema.sql and mock_data.sql.

Usage:
    python database/create_db.py [--out database/ecommerce.db]
"""
from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "schema.sql"
MOCK_DATA_PATH = HERE / "mock_data.sql"
DB_PATH = HERE / "ecommerce.db"


def build_database(db_path: Path = DB_PATH) -> Path:
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        print(f"tables created from {SCHEMA_PATH.name}")
        conn.executescript(MOCK_DATA_PATH.read_text(encoding="utf-8"))
        print(f"demo rows loaded from {MOCK_DATA_PATH.name}")
        conn.commit()
    finally:
        conn.close()

    print(f"database ready: {db_path}")
    return db_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(DB_PATH), help="output .db path")
    args = parser.parse_args()
    build_database(Path(args.out))
