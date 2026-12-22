import logging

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
            "description": "Finds subsidiary information in the database using its NIF or name.",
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
    }
]

def get_orders(conn, po_number = None, subsidiary_id = None):

    if po_number is None and subsidiary_id is None:
        return {"error": "po_number or subsidiary_id needed."}

    query = "SELECT id, po_number, subsidiary_id, provider, order_date FROM purchase_order"
    conditions = []
    params = []

    # Añadir condiciones según los parámetros recibidos
    if po_number is not None:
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

    query = "SELECT id, nif, name FROM subsidiary"
    params = []

    if nif is not None:
        query += " WHERE nif = ?"
        params.append(nif)

    elif name is not None:
        query += " WHERE name = ?"
        params.append(name)

    cursor = conn.cursor()
    cursor.execute(query, params)

    rows = cursor.fetchall()

    return [
        {
            "subsidiary_id": row[0],
            "nif": row[1],
            "name": row[2]
        }
        for row in rows
    ]

def register_decision(conn, invoice_id, status, subsidiary_id=None,
                      order_id=None, lines=None, reason=None):
    
    if status not in ("matched", "no_match"):
        return {"error": "status must be 'matched' or 'no_match'"}

    if status == "no_match":
       if order_id is not None or lines:
           return {"error": "no_match must not include order_id or lines"}

    elif status == "matched":
        # return error if the order does not exist
        if order_id is None:
            return {"error": "matched requires order_id"}

        # return error if there are no lines
        if lines is None:
            return {"error": "matched requires at least one line"}

        # return error if any line_no is not in that order
        # order_lines = get_order_lines(...)
        # if empty -> error: order_id does not exist
        # valid = set of line_no from order_lines
        # invalid = line_no sent by the model that are not in valid
        # if invalid -> error with invalid and valid ones            
      

    # reaching this point means everything is valid
    # insert decision (+ matches if "matched")
    # return ok

