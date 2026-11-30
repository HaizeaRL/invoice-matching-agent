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

def insert_order_line(conn):
    insert_purchase_order(conn)                 # subsidiary + purchase_order
    insert_product(conn)
    conn.execute("""
        INSERT INTO order_line (order_id, line_no, product_id, description, quantity, unit_price)
        VALUES (1, 1, '1234', 'DESCRIPTION', 22, '13.15')
    """)

def insert_invoice(conn):
    conn.execute("""
        INSERT INTO invoice (id, file_path, file_hash, reception_date)
        VALUES (1, 'invoices/inv_001.md', \
            '3CBCFDDEC145E3382D592266BE193E5BE53443138EE6AB6CA09FF20DF609E268','2026-11-29')
        """)

def insert_invoice_decision(conn):
    insert_invoice(conn)
    conn.execute("""
            INSERT INTO invoice_decision (invoice_id, subsidiary_id, status, reason)
            VALUES (1, 1, 'matched' , '')
        """)


def insert_invoice_match(conn):    
    insert_order_line(conn)
    insert_invoice_decision(conn)
    conn.execute("""
            INSERT INTO invoice_match (invoice_id, order_id, line_no, quantity, unit_price)
            VALUES (1, 1, 1, 12, '5.23')
        """)



# --- control tests ---

# FOREIGN KEY ENABLED TEST
def test_foreign_keys_enabled(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1

# VALID SUBSIDIARY INSERTION TEST
def test_valid_subsidiary_insert(conn):
    insert_subsidiary(conn)
    assert count_rows(conn, "subsidiary") == 1

# VALID PRODUCT INSERTION TEST
def test_valid_product_insert(conn):
    insert_product(conn)
    assert count_rows(conn, "product") == 1

# VALID PURCHASE ORDER INSERTION TEST (need subsidiary insertion first)
def test_valid_purchase_order_insert(conn):
    insert_purchase_order(conn)
    assert count_rows(conn, "purchase_order") == 1

# INTEGRITY ERROR: DUPLICATE PURCHASE ORDER INSERTION TEST (need subsidiary insertion and same po_number)
def test_duplicates(conn):
    insert_purchase_order(conn)
    with pytest.raises(sqlite3.IntegrityError, match="purchase_order.po_number"):
        conn.execute("""
            INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date)
            VALUES (2, 'B1234', 1, 'TEST_PROVIDER', '2026-11-29')
        """)

# INVALID PURCHASE ORDER: subsidiary_id references a non-existent subsidiary (FK)
def test_invalid_subsidary_purchase_order(conn):
    insert_purchase_order(conn)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("""
        INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date)
        VALUES (2, 'B9999', 99, 'TEST_PROVIDER', '2026-11-29')
        """)

# VALID ORDER LINE INSERT (need purchase order and product data)
def test_valid_order_line_insert(conn):
    insert_purchase_order(conn)                 # subsidiary + purchase_order
    insert_product(conn)
    conn.execute("""
        INSERT INTO order_line (order_id, line_no, product_id, description, quantity, unit_price)
        VALUES (1, 1, '1234', 'DESCRIPTION', 22, '13.15')
    """)
    assert count_rows(conn, "order_line") == 1
    
# VALID INVOICE DATA INSERTION
def test_valid_invoice_insert(conn):
    insert_invoice(conn)
    assert count_rows(conn, "invoice") == 1

# VALID INVOICE DECISION INSERTION (need subsidiary and invoice data)
def test_valid_invoice_decision_insert(conn):
    insert_subsidiary(conn)
    insert_invoice_decision(conn)
    assert count_rows(conn, "invoice_decision") == 1

# INVALID INVOICE DECISION STATUS (no permited value)
def test_invalid_status_invoice_decision(conn):
    insert_subsidiary(conn)
    insert_invoice(conn)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute("""
                INSERT INTO invoice_decision (invoice_id, subsidiary_id, status, reason)
                VALUES (1, 1, 'OK' , '')
            """)

# VALID INVOICE MATCH INSERTION (need order line and invoice decision data)
def test_valid_invoice_match_insert(conn):
    insert_invoice_match(conn)
    assert count_rows(conn, "invoice_match") == 1


# INVALID INVOICE MATCH QUANTITY VALUE (0 as quantity)
def test_invalid_quantity_invoice_match(conn):
    insert_order_line(conn)
    insert_invoice_decision(conn)        
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute("""
            INSERT INTO invoice_match (invoice_id, order_id, line_no, quantity, unit_price)
            VALUES (1, 1, 1, 0, '5.23')
            """)

# INVALID INVOICE MATCH FOREIGN KEY (need order line and invoice desicion and invalida FK)
def test_invalid_invoice_match(conn):

    insert_order_line(conn)
    insert_invoice_decision(conn)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("""
            INSERT INTO invoice_match (invoice_id, order_id, line_no, quantity, unit_price)
            VALUES (1, 1, 99, 12, '5.23')
            """)
