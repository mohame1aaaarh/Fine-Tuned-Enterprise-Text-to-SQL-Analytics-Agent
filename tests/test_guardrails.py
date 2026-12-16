import pytest

from src.guardrails import UnsafeQuery, extract_sql, validate_sql

SAFE = [
    "SELECT * FROM orders",
    "select country, count(*) as n from customers group by country",
    "WITH totals AS (SELECT customer_id, SUM(total_amount) AS s FROM orders GROUP BY customer_id) "
    "SELECT * FROM totals ORDER BY s DESC",
    "SELECT 1 UNION SELECT 2",
    "SELECT * FROM orders LIMIT 10",
]

UNSAFE = [
    "DROP TABLE orders",
    "DELETE FROM orders",
    "UPDATE orders SET status = 'Paid'",
    "INSERT INTO orders (customer_id) VALUES (1)",
    "CREATE TABLE x (a INTEGER)",
    "ALTER TABLE orders ADD COLUMN x TEXT",
    "PRAGMA table_info(orders)",
    "ATTACH DATABASE '/tmp/x.db' AS x",
    "SELECT 1; DROP TABLE orders",
    "SELECT 1; SELECT 2",
    "VALUES (1)",
    "SELECT load_extension('evil')",
    "SELECT readfile('/etc/passwd')",
    "delete from orders where order_id in (select order_id from orders)",
]


@pytest.mark.parametrize("sql", SAFE)
def test_safe_queries_pass(sql):
    out = validate_sql(sql, dialect="sqlite", max_rows=100)
    assert out.upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize("sql", UNSAFE)
def test_unsafe_queries_are_rejected(sql):
    with pytest.raises(UnsafeQuery):
        validate_sql(sql, dialect="sqlite", max_rows=100)


def test_limit_is_added_when_missing():
    out = validate_sql("SELECT * FROM orders", dialect="sqlite", max_rows=100)
    assert "LIMIT 100" in out.upper()


def test_limit_is_capped_when_too_large():
    out = validate_sql("SELECT * FROM orders LIMIT 999999", dialect="sqlite", max_rows=250)
    assert "LIMIT 250" in out.upper()


def test_existing_small_limit_is_kept():
    out = validate_sql("SELECT * FROM orders LIMIT 5", dialect="sqlite", max_rows=250)
    assert "LIMIT 5" in out.upper()


def test_extract_sql_unwraps_markdown_fence():
    assert extract_sql("```sql\nSELECT 1\n```") == "SELECT 1"


def test_extract_sql_drops_leading_prose():
    assert extract_sql("Here is the query: SELECT 1").startswith("SELECT")


def test_empty_output_is_rejected():
    with pytest.raises(UnsafeQuery):
        validate_sql("   ", dialect="sqlite")
