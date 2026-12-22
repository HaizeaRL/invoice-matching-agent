
import pytest
from agent.tools import find_subsidiary, get_orders, get_order_lines


@pytest.fixture
def seeded_conn(conn):

    cursor = conn.cursor()

    # 1. Insert 2 subsidiaries
    cursor.executemany("""
        INSERT INTO subsidiary (nif, name)
        VALUES (?, ?)
    """, [
        ("B12345678", "Demo S.L."),
        ("B87654321", "Test S.A.")
    ])

    # Retrieve subsidiary IDs
    cursor.execute("SELECT id, nif FROM subsidiary")
    subsidiaries = {nif: sub_id for sub_id, nif in cursor.fetchall()}

    # 2. Insert 1 product
    cursor.execute("""
        INSERT INTO product (sku, description, ref_price)
        VALUES (?, ?, ?)
    """, ("PROD001", "Laptop Dell Latitude", "1200.00"))

    # 3. Insert 2 purchase orders (one per subsidiary)
    cursor.executemany("""
        INSERT INTO purchase_order
            (po_number, subsidiary_id, provider, order_date)
        VALUES (?, ?, ?, ?)
    """, [
        ("PO-001", subsidiaries["B12345678"], "Provider A", "2026-01-10"),
        ("PO-002", subsidiaries["B87654321"], "Provider B", "2026-01-15")
    ])

    # Retrieve the first purchase order ID
    cursor.execute("""
        SELECT id FROM purchase_order WHERE po_number = ?
    """, ("PO-001",))
    order_id = cursor.fetchone()[0]

    # 4. Insert 1 order line for the first purchase order
    # product_id references product(sku), not product(id)
    cursor.execute("""
        INSERT INTO order_line
            (order_id, line_no, product_id, quantity, unit_price)
        VALUES (?, ?, ?, ?, ?)
    """, (order_id, 1, "PROD001", 10, "1150.00"))

    # 5. Commit changes
    conn.commit()

    return conn


# --- find_subsidiary ---
@pytest.mark.parametrize("nif, name, expected_ids", [
    ("B12345678", None, [1]),
    (None, "Test S.A.", [2]),
    ("B99999999", None, [])
])
def test_find_subsidiary(seeded_conn, nif, name, expected_ids):

    result = find_subsidiary(seeded_conn, nif=nif, name=name)

    assert [row["subsidiary_id"] for row in result] == expected_ids


# --- get_orders ---
@pytest.mark.parametrize("po_number, subs_id, expected_order_id", [
    ("PO-002", None, [2]),
    (None, 1, [1]),
    ("PO-001", 1, [1]),
    ("PO-002", 1, [])
])
def test_get_orders(seeded_conn, po_number, subs_id, expected_order_id):

    result = get_orders(seeded_conn, po_number=po_number, subsidiary_id=subs_id)

    assert [row["order_id"] for row in result] == expected_order_id


def test_get_orders_without_filters_returns_error(seeded_conn):

    result = get_orders(seeded_conn)

    assert "error" in result


# --- get_order_lines ---
def test_get_order_lines_returns_sku_and_description(seeded_conn):

    result = get_orders(seeded_conn, po_number="PO-001")
    order_id = result[0]["order_id"]

    lines = get_order_lines(seeded_conn, order_id)

    assert len(lines) == 1
    assert lines[0]["sku"] == "PROD001"
    assert lines[0]["description"] == "Laptop Dell Latitude"
    assert lines[0]["quantity"] == 10
    assert lines[0]["unit_price"] == "1150.00"
