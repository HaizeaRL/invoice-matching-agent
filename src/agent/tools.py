import sqlite3
from decimal import Decimal, InvalidOperation

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_orders",
            "description": "Finds purchase orders by po_number or subsidiary_id. At least one is required.",
            "parameters": {
                "type": "object",
                "properties": {
                    "po_number": {
                        "type": "string",
                        "description": "Purchase order number."
                    },
                    "subsidiary_id": {
                        "type": "integer",
                        "description": "The subsidiary's id."
                    }
                },
                "required": [],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "find_subsidiary",
            "description": "Finds subsidiaries by NIF or name. At least one is required. If both are given, both must match.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nif": {
                        "type": "string",
                        "description": "The subsidiary's NIF (Tax Identification Number)."
                    },
                    "name": {
                        "type": "string",
                        "description": "The subsidiary's name."
                    }
                },
                "required": [],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_lines",
            "description": "Returns the lines of a purchase order by order_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "integer",
                        "description": "Purchase order identifier."
                    }
                },
                "required": ["order_id"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "register_decision",
            "description": "Validates and registers the model's decision for an invoice. Supports 'matched' and 'no_match' statuses. For 'matched', requires a subsidiary, purchase order and invoice lines. For 'no_match', requires a reason and allows an optional subsidiary, but no purchase order or invoice lines.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["matched", "no_match"],
                        "description": "Invoice matching decision."
                    },
                    "subsidiary_id": {
                        "type": ["integer", "null"],
                        "description": "Subsidiary identifier. Required for matched; optional for no_match."
                    },
                    "order_id": {
                        "type": ["integer", "null"],
                        "description": "Purchase order identifier. Required for matched; must be null for no_match."
                    },
                    "lines": {
                        "type": ["array", "null"],
                        "description": "Invoice lines. Required for matched (at least one); must be empty or null for no_match.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "line_no": {
                                    "type": "integer",
                                    "description": "Purchase order line number."
                                },
                                "quantity": {
                                    "type": "integer",
                                    "description": "Invoiced quantity. Must be a positive integer."
                                },
                                "unit_price": {
                                    "type": "string",
                                    "description": "Invoiced unit price. Must be a valid non-negative number."
                                }
                            },
                            "required": ["line_no", "quantity", "unit_price"],
                            "additionalProperties": False
                        }
                    },
                    "reason": {
                        "type": ["string", "null"],
                        "description": "Explanation for the no_match decision. Required for no_match; optional for matched."
                    }
                },
                "required": ["status"],
                "additionalProperties": False
            }
        }
    }
]

def get_orders(conn, po_number = None, subsidiary_id = None):

    """
    Searches for purchase orders in the database using their
    purchase order number (po_number) or subsidiary ID.

    At least one search criterion must be provided.
    If both are provided, both conditions must match.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        po_number (str, optional): Purchase order number.
        subsidiary_id (int, optional): ID of the associated subsidiary.

    Returns:
        list[dict]: Matching purchase orders, each containing order_id,
            po_number, subsidiary_id, provider and order_date.
        dict: Error message if neither search criterion is provided.
    """

    if not po_number and subsidiary_id is None:
        return {"error": "po_number or subsidiary_id needed."}

    query = "SELECT id, po_number, subsidiary_id, provider, order_date FROM purchase_order"
    conditions = []
    params = []

    # Añadir condiciones según los parámetros recibidos
    if po_number:
        conditions.append("po_number = ?")
        params.append(po_number)

    if subsidiary_id is not None:
        conditions.append("subsidiary_id = ?")
        params.append(subsidiary_id)

    # Añadir WHERE si hay condiciones
    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    cursor = conn.cursor()
    cursor.execute(query, params)

    rows = cursor.fetchall()

    return [
        {
            "order_id": row[0],
            "po_number": row[1],
            "subsidiary_id": row[2],
            "provider": row[3],
            "order_date":row[4]
        }
        for row in rows
    ]


def get_order_lines(conn, order_id):

    """
    Searches for order lines in the database using order_id.

    If order_id is provided and exists its lines are returned.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        order_id (int, required): Purchase order identifier.

    Returns:
        list[dict]: Matching order lines.
    """
      
    # query limit to optimize the calling
    if order_id is None:
        return {"error": "order_id needed."}

    query = """
        SELECT
            ol.order_id,
            ol.line_no,
            p.sku,
            p.description,
            ol.quantity,
            ol.unit_price
        FROM order_line ol
        JOIN product p ON ol.product_id = p.sku
        WHERE ol.order_id = ?
        ORDER BY ol.line_no
    """

    cursor = conn.cursor()
    cursor.execute(query, (order_id,))

    rows = cursor.fetchall()

    return [
        {
            "order_id": row[0],
            "line_no": row[1],
            "sku": row[2],
            "description": row[3],
            "quantity": row[4],
            "unit_price": row[5]
        }
        for row in rows
    ]


def find_subsidiary(conn, nif=None, name=None):
    """
    Searches for subsidiaries in the database using their NIF or name.

    At least one search criterion must be provided.
    If both are provided, both conditions must match.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        nif (str, optional): Subsidiary's NIF (Tax Identification Number).
        name (str, optional): Subsidiary's name.

    Returns:
        list[dict]: Matching subsidiaries, each containing subsidiary_id,
            nif and name. Empty list if no match is found.
        dict: Error message if neither search criterion is provided.
    """

    if not nif and not name:
        return {"error": "nif or name needed."}

    conditions = []
    params = []

    if nif:
        conditions.append("nif = ?")
        params.append(nif)

    if name:
        conditions.append("name = ?")
        params.append(name)

    query = (
        "SELECT id, nif, name FROM subsidiary WHERE "
        + " AND ".join(conditions)
    )

    rows = conn.execute(query, params).fetchall()

    return [
        {"subsidiary_id": row[0], "nif": row[1], "name": row[2]}
        for row in rows
    ]


def save_invoice_decision(conn, invoice_id, subsidiary_id, status, reason):   
    """
    Saves the model's decision for an invoice in invoice_decision.

    Records the decision status, associated subsidiary and reason.
    Supports both 'matched' and 'no_match' decisions.

    Assumes that input parameters have already been validated.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        invoice_id (int): ID of the invoice being processed.
        subsidiary_id (int, optional): ID of the associated subsidiary.
            Can be None for invoices with no identified subsidiary.
        status (str): Decision status ('matched' or 'no_match').
        reason (str, optional): Explanation for the decision.

    Raises:
        sqlite3.IntegrityError: If a database constraint is violated.
    """

    sql = """
        INSERT INTO invoice_decision (
            invoice_id,
            subsidiary_id,
            status,
            reason
        )
        VALUES (?, ?, ?, ?)
    """

    conn.execute(sql, (invoice_id, subsidiary_id, status, reason))

def is_correct_order(conn, order_id, subsidiary_id):
    """
    Checks whether the specified purchase order exists and belongs
    to the given subsidiary.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        order_id (int): ID of the purchase order to check.
        subsidiary_id (int): ID of the subsidiary expected to own the order.

    Returns:
        bool: True if the purchase order exists and belongs to the
            specified subsidiary, False otherwise.
    """
    sql = """
        SELECT 1
        FROM purchase_order
        WHERE id = ?
          AND subsidiary_id = ?
    """

    result = conn.execute(sql, (order_id, subsidiary_id)).fetchone()

    return result is not None

def validate_invoice_lines(conn, order_id, lines):

    """
    Checks that:
        - Each invoice line exists in the purchase order.
        - No invoice line is repeated.
        - Quantities are positive integers.
        - Unit prices are valid non-negative numbers.

    Validation errors are collected in a list, allowing multiple
    errors to be returned in a single response.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        order_id (int): ID of the purchase order.
        lines (list): Invoice lines to validate, containing
            line_no, quantity and unit_price.

    Returns:
        dict: Validation result containing:
            - valid (bool): True if all invoice lines pass validation,
                False otherwise.
            - errors (list[str]): List of validation error messages.
                Empty if all lines are valid.
    """

    errors = []
    seen_lines = set()

    for i, line in enumerate(lines, start=1):

        line_no = line.get("line_no")
        quantity = line.get("quantity")
        unit_price = line.get("unit_price")

        # 1. Check line number
        if line_no is None:
            errors.append(f"Line {i}: line_no is compulsory")
            continue

        # 2. Check duplicated lines
        if line_no in seen_lines:
            errors.append(f"Line {line_no}: duplicated line")
            continue

        seen_lines.add(line_no)

        # 3. Check line exists in order
        sql = """
            SELECT quantity
            FROM order_line
            WHERE order_id = ?
              AND line_no = ?
        """

        result = conn.execute(sql, (order_id, line_no)).fetchone()

        if result is None:
            errors.append(
                f"Line {line_no}: does not exist in order {order_id}"
            )
            continue

        # 4. Check quantity
        try:
            invoice_quantity = Decimal(str(quantity))

            if not invoice_quantity.is_finite() or invoice_quantity <= 0:
                errors.append(
                    f"Line {line_no}: quantity must be greater than 0"
                )

            elif invoice_quantity != invoice_quantity.to_integral_value():
                errors.append(
                    f"Line {line_no}: quantity must be an integer"
                )

        except (InvalidOperation, ValueError, TypeError):
            errors.append(
                f"Line {line_no}: invalid quantity"
            )

        # 5. Check unit price
        try:
            price = Decimal(str(unit_price))

            if not price.is_finite() or price < 0:
                errors.append(
                    f"Line {line_no}: price must be a valid non-negative number"
                )

        except (InvalidOperation, ValueError, TypeError):
            errors.append(
                f"Line {line_no}: invalid price"
            )

    return {
        "valid": len(errors) == 0,
        "errors": errors
    }


def save_invoice_match(conn, invoice_id, order_id, lines):
    """
    Saves the validated invoice lines associated with a purchase order.

    Inserts one record into invoice_match for each invoice line,
    linking it to the corresponding invoice and purchase order.

    Assumes that all lines have already passed validation.

    Args:
        conn (sqlite3.Connection): SQLite database connection.
        invoice_id (int): ID of the invoice being processed.
        order_id (int): ID of the matched purchase order.
        lines (list): Validated invoice lines, containing
            line_no, quantity and unit_price.

    Raises:
        sqlite3.IntegrityError: If a database constraint is violated.
    """

    sql = """
        INSERT INTO invoice_match (
            invoice_id,
            order_id,
            line_no,
            quantity,
            unit_price
        )
        VALUES (?, ?, ?, ?, ?)
    """

    rows = []

    for line in lines:
        rows.append((
            invoice_id,
            order_id,
            line["line_no"],
            line["quantity"],
            str(line["unit_price"])
        ))

    conn.executemany(sql, rows)


def register_decision(conn, invoice_id, status, subsidiary_id=None,
                    order_id=None, lines=None, reason=None):

    """
    Registers and validates the model's decision for an invoice,
    supporting both 'matched' and 'no_match' statuses.

    For 'no_match' decisions:
        - Validates that order_id and lines are empty.
        - Requires a reason explaining why no match was found.
        - Allows subsidiary_id to be NULL.
        - Saves the decision in invoice_decision only.

    For 'matched' decisions:
        - Validates the subsidiary and purchase order.
        - Checks that the purchase order belongs to the subsidiary.
        - Validates invoice lines, including line existence, duplicates,
        positive integer quantities and valid prices.
        - Saves the decision in invoice_decision and each matched
        invoice line in invoice_match.
    

    All database writes are performed within a single transaction.
    If validation or database integrity checks fail, returns an error
    without leaving partial records in the database.

    Args:
        conn: SQLite database connection.
        invoice_id (int): ID of the invoice being processed.
        status (str): Decision status ('matched' or 'no_match').
        subsidiary_id (int, optional): ID of the subsidiary.
        order_id (int, optional): ID of the matched purchase order.
        lines (list, optional): Invoice lines associated with the order.
        reason (str, optional): Explanation for a 'no_match' decision.

    Returns:
        dict: Success confirmation or error details.
    """

    # 1. Status validation
    if status not in ("matched", "no_match"):
        return {"error": "status must be 'matched' or 'no_match'"}

    # 2. Invoice ID validation
    if invoice_id is None:
        return {"error": "invoice_id is compulsory"}

    # No match validations
    if status == "no_match":

        if not reason:
            return {"error": "reason is compulsory for 'no_match' status"}

        if order_id is not None:
            return {"error": "order_id must be empty for 'no_match' status"}

        if lines:
            return {"error": "lines must be empty for 'no_match' status"}       

    # 4. Matched validations
    if status == "matched":

        if order_id is None:
            return {"error": "order_id must not be empty for 'matched' status"}

        if subsidiary_id is None:
            return {"error": "subsidiary_id must not be empty for 'matched' status"}

        if lines is None or len(lines) == 0:
            return {"error": "lines must not be empty at least one line is needed for 'matched' status"}
        
        # check if order exist and is from subsidiary_id
        if not is_correct_order(conn, order_id, subsidiary_id):
            return {"error": f"Order: {order_id} does not exist or does not belong to this subsidiary: {subsidiary_id}"}

        # validate invoice lines
        validation = validate_invoice_lines(conn, order_id, lines)
        if not validation["valid"]:
            return {"error": "Invalid invoice lines","details": validation["errors"]}

    # Save decision & invoice_match
    try:
        with conn:
            
            save_invoice_decision(conn, invoice_id, subsidiary_id, status, reason)

            if status == "matched":
                save_invoice_match( conn, invoice_id, order_id, lines)    
        return {"success": True, "status": status}            
    
    except sqlite3.IntegrityError as e:
        return {
            "error": "Database integrity error",
            "details": str(e)
        }

# name the model uses -> function to run
TOOL_FUNCTIONS = {
    "get_orders": get_orders,
    "find_subsidiary": find_subsidiary,
    "get_order_lines": get_order_lines,
    "register_decision": register_decision,
}

