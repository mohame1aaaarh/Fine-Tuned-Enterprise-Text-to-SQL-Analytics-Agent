from pathlib import Path

import pytest

from src.db import Database

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_DB = REPO_ROOT / "database" / "ecommerce.db"


@pytest.fixture(scope="session")
def demo_db_url() -> str:
    if not DEMO_DB.exists():
        pytest.skip("demo database missing; run python database/create_db.py")
    return f"sqlite:///{DEMO_DB}"


@pytest.fixture
def db(demo_db_url) -> Database:
    return Database(demo_db_url)


class FakeLLM:
    """Stands in for the model: returns canned SQL and a canned written answer."""

    def __init__(self, sqls, answer="a written answer"):
        self.sqls = list(sqls)
        self.answer = answer
        self.calls = []

    def sql_for(self, question, schema, dialect="sqlite", *, previous_sql=None, feedback=None):
        self.calls.append({"question": question, "previous_sql": previous_sql, "feedback": feedback})
        if not self.sqls:
            raise AssertionError("FakeLLM ran out of canned SQL")
        return self.sqls.pop(0)

    def answer_for(self, question, sql, dataframe, language="en", *, row_count=None):
        return self.answer
