import sqlite3
import pytest


# --- helpers: prerequisites for each entity ---

def insert_subsidiary(conn):
    conn.execute("""
        INSERT INTO subsidiary (id, nif, name)
        VALUES (1, 'B12345678', 'TEST_SUBSIDIARY')
    """)

def insert_product(conn):
    conn.execute("""
        INSERT INTO product (sku, description, ref_price)
        VALUES ('1234', 'PROD_DESCRIPT', '23.56')
    """)

def insert_purchase_order(conn):
    insert_subsidiary(conn)                     # FK: subsidiary must exist
    conn.execute("""
        INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date)
        VALUES (1, 'B1234', 1, 'TEST_PROVIDER', '2026-11-29')
    """)

def count_rows(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# --- control tests: valid data is accepted ---

def test_foreign_keys_enabled(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1

def test_valid_subsidiary_insert(conn):
    insert_subsidiary(conn)
    assert count_rows(conn, "subsidiary") == 1

def test_valid_product_insert(conn):
    insert_product(conn)
    assert count_rows(conn, "product") == 1

def test_valid_purchase_order_insert(conn):
    insert_purchase_order(conn)
    assert count_rows(conn, "purchase_order") == 1

def test_valid_order_line_insert(conn):
    insert_purchase_order(conn)                 # subsidiary + purchase_order
    insert_product(conn)
    conn.execute("""
        INSERT INTO order_line (order_id, line_no, product_id, description, quantity, unit_price)
        VALUES (1, 1, '1234', 'DESCRIPTION', 22, '13.15')
    """)
    assert count_rows(conn, "order_line") == 1
    
def test_invalid_subsidary_purchase_order(conn):

    insert_purchase_order(conn)

    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("""
        INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date)
        VALUES (2, 'B9999', 99, 'TEST_PROVIDER', '2026-11-29')
        """)

def test_duplicates(conn):
    insert_purchase_order(conn)
    with pytest.raises(sqlite3.IntegrityError, match="purchase_order.po_number"):
        conn.execute("""
            INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date)
            VALUES (2, 'B1234', 1, 'TEST_PROVIDER', '2026-11-29')
        """)
