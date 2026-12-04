import sqlite3
from pathlib import Path
import yaml
from faker import Faker
from db.init_db import create_database, connect_to_database
import random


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

    # return (id, name) built from the inserted rows
    return [(idx, name) for idx, _, name in rows]


def create_products(conn, products):
    sql = "INSERT INTO product (sku, description, ref_price) VALUES (?, ?, ?)"

    rows = [(f"{sku_prefix}-{str(size).replace('.', '_')}", f"{size}mm {value['description_ref']} product", price)
            for sku_prefix, value in products.items()
            for size, price in value["sizes"].items()]
    conn.executemany(sql, rows)
    conn.commit()

    # return (sku, price) for order lines
    return [(sku, price) for sku, _, price in rows]


def create_purchase_order(conn, r, fake, subsidiaries, y):

    sql = "INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date) VALUES (?, ?, ?, ?, ?)"

    rows = []
    providers= get_providers(fake, y["samples"]["n_providers"])
    for order_id in range(1, y["samples"]["n_orders"] + 1):
        subsidiary_id, _ = r.choice(subsidiaries)
        order_date = fake.date_between(start_date="-1y", end_date="today")
        provider = r.choice(providers)
        po_number = f"PO-{order_date.year}-{order_id:05d}"
        rows.append((order_id, po_number, subsidiary_id, provider, order_date.isoformat()))

    conn.executemany(sql, rows)
    conn.commit()

    # return po_numbers to relate in order lines
    return [order_id for order_id, *_ in rows]

def get_providers(fake, n_providers ):
    return [fake.company()  for _ in range(n_providers)]

def create_order_lines (conn,r,y):

    sql = "INSERT INTO order_line (order_id, line_no, product_id, quantity, unit_price) VALUES (?, ?, ?, ?, ?)"

    rows = []
    for purchase in purchase_orders:
        lines = r.randint(y["samples"]["lines"][0], y["samples"]["lines"][1])
        product = r.sample(products, lines)
        for idx,prod in enumerate(product, start=1):
            rows.append((purchase, idx, prod[0], r.choice(y["samples"]["quantities"]), prod[1]))

    # execute query and commit
    conn.executemany(sql, rows)
    conn.commit()

    # close connection
    conn.close()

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
            create_order_lines(conn,r,y)

            

                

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