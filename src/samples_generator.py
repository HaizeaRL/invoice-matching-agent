import sqlite3
from pathlib import Path
import yaml
from faker import Faker
from db.init_db import create_database, connect_to_database
import random
from datetime import date
from collections import defaultdict
from decimal import Decimal


# set schema file and db file paths
PROJECT_PATH = Path(__file__).resolve().parents[1]
DB_FOLDER_PATH = PROJECT_PATH / "src" / "db" / "schema.sql"
DATA_PATH = PROJECT_PATH / "data"
DATABASE_PATH = DATA_PATH / "database.db"


def create_subsidiaries(fake, conn):

    countries = ["North", "South", "East"]
    filial = fake.company()

    sql = "INSERT INTO subsidiary (id, nif, name) VALUES (?, ?, ?)"
    rows = [
        (idx, fake.cif(), f"{filial} ({country})")
        for idx, country in enumerate(countries, start=1)
    ]
    conn.executemany(sql, rows)
    conn.commit()

    return rows


def create_products(conn, products):
    sql = "INSERT INTO product (sku, description, ref_price) VALUES (?, ?, ?)"

    rows = [(f"{sku_prefix}-{str(size).replace('.', '_')}", f"{size}mm {value['description_ref']} product", price)
            for sku_prefix, value in products.items()
            for size, price in value["sizes"].items()]
    conn.executemany(sql, rows)
    conn.commit()

    return rows


def create_purchase_order(conn, r, fake, subsidiaries, y):

    sql = "INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date) VALUES (?, ?, ?, ?, ?)"

    rows = []
    providers= get_providers(fake, y["samples"]["n_providers"])
    for order_id in range(1, y["samples"]["n_orders"] + 1):
        subsidiary= r.choice(subsidiaries)
        order_date = fake.date_between(start_date="-1y", end_date="today")
        provider = r.choice(providers)
        po_number = f"PO-{order_date.year}-{order_id:05d}"
        rows.append((order_id, po_number, subsidiary[0], provider, order_date.isoformat()))

    conn.executemany(sql, rows)
    conn.commit()

    return rows

def get_providers(fake, n_providers ):
    return [fake.company()  for _ in range(n_providers)]

def create_order_lines (conn,r,y, products, purchase_orders):

    sql = "INSERT INTO order_line (order_id, line_no, product_id, quantity, unit_price) VALUES (?, ?, ?, ?, ?)"

    rows = []
    for purchase in purchase_orders:
        lines = r.randint(y["samples"]["lines"][0], y["samples"]["lines"][1])
        product = r.sample(products, lines)
        for idx,prod in enumerate(product, start=1):
            rows.append((purchase[0], idx, prod[0], r.choice(y["samples"]["quantities"]), prod[2]))

    # execute query and commit
    conn.executemany(sql, rows)
    conn.commit()

    return rows

def get_invoice_destination(y, r, subs_by_id, subsidiary_id):
    sub_formats = y["invoices"]["subsidiary_format"]   # {"name": 1, "nif": 1, "both": 1}
    recipient_format = r.choices(list(sub_formats.keys()),
                                 weights=list(sub_formats.values()))[0]
    nif, name = subs_by_id[subsidiary_id]
    if recipient_format == "name":
        destination = name
    elif recipient_format == "nif":
        destination = nif
    else:                       # "both"
        destination = f"{name} ({nif})"

    # return text + format drawn (for GT variants)
    return destination, recipient_format

def get_order_lines_data(y, r, lines_by_order_id, order_id):
    prod_formats = y["invoices"]["product_format"]      # {"sku_desc": 1, "desc": 1}
    product_format = r.choices(list(prod_formats.keys()),
                               weights=list(prod_formats.values()))[0]

    invoice_lines = []
    for _, sku, description, quantity, unit_price in lines_by_order_id[order_id]:
        if product_format == "sku_desc":
            product_text = f"{sku} - {description}"
        else:                                   # "desc"
            product_text = description
        amount = Decimal(unit_price) * quantity
        invoice_lines.append((product_text, quantity, unit_price, f"{amount:.2f}"))

    r.shuffle(invoice_lines)

    # return lines + format drawn (for GT variants)
    return invoice_lines, product_format

def build_invoice_data(fake, y, r, idx, order, subs_by_id, lines_by_order_id):
    order_id, po_number, subsidiary_id, provider, order_date = order

    # get and convert date string into date
    start_date = date.fromisoformat(order_date)
    invoice_date = fake.date_between(start_date=start_date, end_date="today")

    # create invoice number
    invoice_number = f"INV-{invoice_date.year}-{idx:05d}"

    # get destination data (text + format)
    destination, recipient_format = get_invoice_destination(y, r, subs_by_id, subsidiary_id)

    # get all lines of order with product pattern & amount calculated
    lines, product_format = get_order_lines_data(y, r, lines_by_order_id, order_id)

    # calculate and format total result
    total = sum(Decimal(amount) for _, _, _, amount in lines)

    # po_number shown or not in the invoice
    show_po = r.random() < y["invoices"]["p_po_number"]

    return {
        "order_id": order_id,                 # for GT
        "subsidiary_id": subsidiary_id,       # for GT
        "invoice_number": invoice_number,
        "date": invoice_date.isoformat(),
        "issuer": provider,
        "recipient": destination,
        "po_number": po_number if show_po else None,
        "lines": lines,
        "total": f"{total:.2f}",
        "variants": {
            "po_number": show_po,
            "subsidiary": recipient_format,
            "product": product_format,
        },
    }

# main
if __name__ == "__main__":
    with open(PROJECT_PATH / "config.yaml", encoding="utf-8") as stream:
        conn = None
        try:

            # open yaml
            y = yaml.safe_load(stream)

            # create and connect to database
            create_database(DATABASE_PATH, DB_FOLDER_PATH)
            conn = connect_to_database(DATABASE_PATH)

            # obtain faker
            fake = Faker("es_ES")
            fake.seed_instance(y["samples"]["seed"])

            # obtain random
            r = random.Random(y["samples"]["seed"])

            # insert subsidiary data
            subsidiaries = create_subsidiaries(fake, conn)

            # insert product data
            products = create_products(conn, y["products"])

            # insert purchase_order
            purchase_orders = create_purchase_order(conn, r, fake, subsidiaries, y)

            # insert purchase_order_lines 
            orders_lines = create_order_lines(conn,r,y, products, purchase_orders)

            
            # prepare dictionaries for invoices
            subs_by_id = {sub_id: (nif, name) for sub_id, nif, name in subsidiaries}
            prods_by_sku = {sku: description for sku, description, _ in products} 
            lines_by_order_id = defaultdict(list)
            for order_id, line_no, product_id, quantity, unit_price in orders_lines:
                lines_by_order_id[order_id].append((line_no, product_id, prods_by_sku[product_id], quantity, unit_price))

            # build invoice data
            invoices = []
            for idx, order in enumerate(purchase_orders, start=1):
                invoices.append(build_invoice_data(fake, y, r, idx, order, subs_by_id, lines_by_order_id))
                       
        except yaml.YAMLError as exc:
            print(exc)
            raise
        except sqlite3.Error as exc:
            print(exc)
            # if connection is open, close and remove ddbb
            if conn is not None:
                conn.close()
                conn = None
                DATABASE_PATH.unlink(missing_ok=True)
            raise
        finally:
            if conn is not None:
                conn.close()