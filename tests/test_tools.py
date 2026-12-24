import pytest
import sqlite3
import agent.tools as tools
from agent.tools import find_subsidiary, get_orders, get_order_lines, register_decision
   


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

     # 5. Insert 3 invoices
    cursor.executemany("""
        INSERT INTO invoice (id, file_path, file_hash, reception_date)
        VALUES (?, ?, ?, ?)
    """, [
        (1, "invoices/invoice_001.pdf", "hash_001", "2026-01-20"),
        (2, "invoices/invoice_002.pdf", "hash_002", "2026-01-21"),
        (3, "invoices/invoice_003.pdf", "hash_003", "2026-01-22")
    ])

    # 6. Commit changes
    conn.commit()

    return conn


# --- find_subsidiary ---

def test_find_subsidiary_error(seeded_conn):

    result = find_subsidiary(seeded_conn, nif=None, name=None)

    # error is presented
    assert "error" in result
    assert result["error"] == "nif or name needed."


@pytest.mark.parametrize("nif, name, expected_ids", [
    ("B12345678", None, [1]),
    (None, "Test S.A.", [2]),
    ("B99999999", None, []),
    ("B12345678", "Test S.A.", [])
])
def test_find_subsidiary(seeded_conn, nif, name, expected_ids):

    result = find_subsidiary(seeded_conn, nif=nif, name=name)

    assert [row["subsidiary_id"] for row in result] == expected_ids


# --- get_orders ---
@pytest.mark.parametrize("po_number, subs_id, expected_order_id", [
    ("PO-002", None, [2]),
    (None, 1, [1]),
    ("PO-001", 1, [1]),
    ("PO-002", 1, []),
    ("", 1, [1])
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


# --- register_decision & matches ---

@pytest.mark.parametrize(
    "status, subsidiary_id, order_id, lines, reason, expected_error",
    [
        # 1. Purchase order belongs to another subsidiary
        (
            "matched",
            2,
            1,
            [{"line_no": 1, "quantity": 5, "unit_price": "1150.00"}],
            None,
            "Order: 1 does not exist or does not belong to this subsidiary: 2"
        ),
        # 2. Invoice line does not exist in purchase order
        (
            "matched",
            1,
            1,
            [{"line_no": 99, "quantity": 5, "unit_price": "1150.00"}],
            None,
            "Invalid invoice lines"
        ),
        # 3. no_match without reason
        (
            "no_match",
            None,
            None,
            None,
            None,
            "reason is compulsory for 'no_match' status"
        )
    ]
)
def test_register_decision_validation_errors_do_not_save(
    seeded_conn, status, subsidiary_id, order_id,
    lines, reason, expected_error
):
    # 1. Attempt to register an invalid decision
    result = register_decision(
        seeded_conn,
        invoice_id=3,
        status=status,
        subsidiary_id=subsidiary_id,
        order_id=order_id,
        lines=lines,
        reason=reason
    )

    # 2. Check the expected validation error
    assert result.get("error") == expected_error

    # 3. Check that invoice_decision remains empty
    decisions = seeded_conn.execute("""
        SELECT *
        FROM invoice_decision
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    assert decisions == []

    # 4. Check that invoice_match remains empty
    matches = seeded_conn.execute("""
        SELECT *
        FROM invoice_match
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    assert matches == []



def test_register_decision_matched_saves_in_both_tables(seeded_conn):

    # 1. Retrieve the subsidiary ID
    cursor = seeded_conn.cursor()
    cursor.execute(
        "SELECT id FROM subsidiary WHERE nif = ?",
        ("B12345678",)
    )
    subsidiary_id = cursor.fetchone()[0]

    # 2. Retrieve the purchase order ID
    cursor.execute(
        "SELECT id FROM purchase_order WHERE po_number = ?",
        ("PO-001",)
    )
    order_id = cursor.fetchone()[0]

    # 3. Register a matched decision
    result = register_decision(
        seeded_conn,
        invoice_id=1,
        status="matched",
        subsidiary_id=subsidiary_id,
        order_id=order_id,
        lines=[
            {
                "line_no": 1,
                "quantity": 5,
                "unit_price": "1150.00"
            }
        ]
    )

    # 4. Check successful result
    assert result["success"] is True

    # 5. Check invoice_decision
    decision = seeded_conn.execute("""
        SELECT invoice_id, subsidiary_id, status
        FROM invoice_decision
        WHERE invoice_id = ?
    """, (1,)).fetchone()

    assert decision is not None
    assert decision[0] == 1
    assert decision[1] == subsidiary_id
    assert decision[2] == "matched"

    # 6. Check invoice_match
    match = seeded_conn.execute("""
        SELECT invoice_id, order_id, line_no, quantity, unit_price
        FROM invoice_match
        WHERE invoice_id = ?
    """, (1,)).fetchone()

    assert match is not None
    assert match[0] == 1
    assert match[1] == order_id
    assert match[2] == 1
    assert match[3] == 5
    assert match[4] == "1150.00"


def test_register_decision_no_match_does_not_save_invoice_match(seeded_conn):

    # 1. Register a no_match decision
    result = register_decision(
        seeded_conn,
        invoice_id=2,
        status="no_match",
        reason="No matching purchase order found"
    )

    # 2. Check successful result
    assert result["success"] is True

    # 3. Check invoice_decision
    decision = seeded_conn.execute("""
        SELECT invoice_id, status, reason
        FROM invoice_decision
        WHERE invoice_id = ?
    """, (2,)).fetchone()

    assert decision is not None
    assert decision[0] == 2
    assert decision[1] == "no_match"
    assert decision[2] == "No matching purchase order found"

    # 4. Check invoice_match has no records for this invoice
    matches = seeded_conn.execute("""
        SELECT *
        FROM invoice_match
        WHERE invoice_id = ?
    """, (2,)).fetchall()

    assert matches == []

def test_register_decision_duplicate_invoice_does_not_overwrite(seeded_conn):

    # 1. Retrieve subsidiary ID
    subsidiary_id = seeded_conn.execute(
        "SELECT id FROM subsidiary WHERE nif = ?",
        ("B12345678",)
    ).fetchone()[0]

    # 2. Retrieve purchase order ID
    order_id = seeded_conn.execute(
        "SELECT id FROM purchase_order WHERE po_number = ?",
        ("PO-001",)
    ).fetchone()[0]

    # 3. First registration: matched
    first_result = register_decision(
        seeded_conn,
        invoice_id=3,
        status="matched",
        subsidiary_id=subsidiary_id,
        order_id=order_id,
        lines=[
            {
                "line_no": 1,
                "quantity": 5,
                "unit_price": "1150.00"
            }
        ]
    )

    assert first_result["success"] is True

    # 4. Save database state after first registration
    decisions_before = seeded_conn.execute("""
        SELECT * FROM invoice_decision
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    matches_before = seeded_conn.execute("""
        SELECT * FROM invoice_match
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    # 5. Second registration: different decision (no_match)
    second_result = register_decision(
        seeded_conn,
        invoice_id=3,
        status="no_match",
        reason="No matching purchase order found"
    )

    # 6. Check that the second registration returns an error
    assert "error" in second_result

    # 7. Check that database state has not changed
    decisions_after = seeded_conn.execute("""
        SELECT * FROM invoice_decision
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    matches_after = seeded_conn.execute("""
        SELECT * FROM invoice_match
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    assert decisions_before == decisions_after
    assert matches_before == matches_after

    # 8. Verify that the original decision is still matched
    assert decisions_after[0][2] == "matched"
    
def test_register_decision_rollbacks_on_invoice_match_error(
    seeded_conn, monkeypatch
):
  
    # 1. Retrieve subsidiary ID
    subsidiary_id = seeded_conn.execute(
        "SELECT id FROM subsidiary WHERE nif = ?",
        ("B12345678",)
    ).fetchone()[0]

    # 2. Retrieve purchase order ID
    order_id = seeded_conn.execute(
        "SELECT id FROM purchase_order WHERE po_number = ?",
        ("PO-001",)
    ).fetchone()[0]

    # 3. Force an IntegrityError when saving invoice matches
    def raise_integrity_error(conn, invoice_id, order_id, lines):
        raise sqlite3.IntegrityError("Simulated database error")

    monkeypatch.setattr(
        tools,
        "save_invoice_match",
        raise_integrity_error
    )

    # 4. Attempt to register a matched decision
    result = tools.register_decision(
        seeded_conn,
        invoice_id=3,
        status="matched",
        subsidiary_id=subsidiary_id,
        order_id=order_id,
        lines=[
            {
                "line_no": 1,
                "quantity": 5,
                "unit_price": "1150.00"
            }
        ]
    )

    # 5. Check that an error was returned
    assert "error" in result
    assert result["error"] == "Database integrity error"

    # 6. Check that invoice_decision was rolled back
    decisions = seeded_conn.execute("""
        SELECT *
        FROM invoice_decision
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    assert decisions == []

    # 7. Check that invoice_match is also empty
    matches = seeded_conn.execute("""
        SELECT *
        FROM invoice_match
        WHERE invoice_id = ?
    """, (3,)).fetchall()

    assert matches == []