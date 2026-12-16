import sqlite3

import pytest

from src.db import Database, DatabaseError


def test_tables_are_discovered(db):
    names = [table.name for table in db.tables()]
    assert {"customers", "products", "orders", "order_items"} <= set(names)


def test_columns_and_types_are_discovered(db):
    products = next(table for table in db.tables() if table.name == "products")
    columns = {column.name: column for column in products.columns}
    assert columns["product_id"].primary_key
    assert "cost_price" in columns
    assert products.row_count == 15


def test_sample_values_are_collected(db):
    customers = next(table for table in db.tables() if table.name == "customers")
    assert "Egypt" in customers.sample_values["country"]


def test_schema_text_describes_tables_and_joins(db):
    schema = db.schema_text()
    assert "TABLE orders" in schema
    assert "FOREIGN KEY customer_id -> customers.customer_id" in schema
    assert "JOIN PATHS" in schema


def test_connection_is_read_only(demo_db_url):
    database = Database(demo_db_url)
    with database.connect() as conn:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM orders")


def test_missing_database_raises():
    database = Database("sqlite:///does/not/exist.db")
    with pytest.raises(DatabaseError):
        database.tables()
