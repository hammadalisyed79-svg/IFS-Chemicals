"""Changing a product's standard weight must not rewrite saved invoice lines."""
import sqlite3

from db_commercial import enrich_line_weights


def _conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, standard_weight REAL)")
    conn.execute("INSERT INTO products (id, standard_weight) VALUES (1, 9.5)")
    return conn


def test_saved_line_with_no_weight_stays_empty():
    lines = enrich_line_weights(_conn(), [{
        "id": 5,
        "item_id": 1,
        "quantity": 10,
        "net_weight": 0,
        "unit_weight": 0,
        "_weight_locked": True,
    }])
    assert lines[0]["net_weight"] == 0
    assert lines[0]["unit_weight"] == 0


def test_saved_unit_weight_is_kept_when_product_weight_changes():
    lines = enrich_line_weights(_conn(), [{
        "item_id": 1,
        "quantity": 4,
        "net_weight": 5,
        "unit_weight": 1.25,
        "_weight_locked": True,
    }])
    assert lines[0]["net_weight"] == 5
    assert lines[0]["unit_weight"] == 1.25


def test_quantity_change_scales_the_saved_unit_weight():
    lines = enrich_line_weights(_conn(), [{
        "item_id": 1,
        "quantity": 8,
        "net_weight": 0,
        "unit_weight": 1.25,
        "_weight_locked": True,
    }])
    assert lines[0]["net_weight"] == 10.0
    assert lines[0]["unit_weight"] == 1.25


def test_new_line_uses_the_current_product_weight():
    lines = enrich_line_weights(_conn(), [{
        "item_id": 1,
        "quantity": 2,
        "net_weight": 0,
    }])
    assert lines[0]["net_weight"] == 19.0
    assert lines[0]["unit_weight"] == 9.5
