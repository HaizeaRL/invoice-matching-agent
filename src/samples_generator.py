import sqlite3
import json
import logging
import random
import time
import hashlib
from datetime import date, timedelta
from collections import defaultdict,Counter
from decimal import Decimal
import yaml
from faker import Faker
from db.init_db import create_database, connect_to_database
from config import paths, setup_logging


# load logger
logger = logging.getLogger(__name__)

def get_dataset_name(y):

    # base name from yaml + suffix from the flags (no need to rename when a flag changes)
    mode = "variants" if y["invoices"]["variants_enabled"] else "standard"

    return f"{y["samples"]["dataset_name"]}_{mode}"


def build_dataset_paths(paths, dataset_name):

    # one folder per dataset: db + invoices + eval (GT)
    data_path = paths["data_path"] / dataset_name

    # new dict, base paths are not modified (tests pass tmp_path here)
    dataset_paths = dict(paths)
    dataset_paths["data_path"] = data_path
    dataset_paths["database_path"] = data_path / paths["database_path"].name

    return dataset_paths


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

    rows = [(f"{sku_prefix}-{str(size).replace(".", "_")}", f"{size}mm {value["description_ref"]} product", price)
            for sku_prefix, value in products.items()
            for size, price in value["sizes"].items()]
    conn.executemany(sql, rows)
    conn.commit()

    return rows


def create_purchase_order(conn, r, fake, subsidiaries, y, ref_date):

    sql = "INSERT INTO purchase_order (id, po_number, subsidiary_id, provider, order_date) VALUES (?, ?, ?, ?, ?)"

    rows = []
    providers = get_providers(fake, y["samples"]["n_providers"])
    for order_id in range(1, y["samples"]["n_orders"] + 1):
        subsidiary = r.choice(subsidiaries)
        # orders within the year before the fixed reference date
        order_date = fake.date_between(start_date=ref_date - timedelta(days=365), end_date=ref_date)
        provider = r.choice(providers)
        po_number = f"PO-{order_date.year}-{order_id:05d}"
        rows.append((order_id, po_number, subsidiary[0], provider, order_date.isoformat()))

    conn.executemany(sql, rows)
    conn.commit()

    return rows


def get_providers(fake, n_providers):
    return [fake.company() for _ in range(n_providers)]


def create_order_lines(conn, r, y, products, purchase_orders):

    sql = "INSERT INTO order_line (order_id, line_no, product_id, quantity, unit_price) VALUES (?, ?, ?, ?, ?)"

    rows = []
    for purchase in purchase_orders:
        lines = r.randint(y["samples"]["lines"][0], y["samples"]["lines"][1])
        product = r.sample(products, lines)
        for idx, prod in enumerate(product, start=1):
            rows.append((purchase[0], idx, prod[0], r.choice(y["samples"]["quantities"]), prod[2]))

    # execute query and commit
    conn.executemany(sql, rows)
    conn.commit()

    return rows


def get_invoice_destination(y, rv, subs_by_id, subsidiary_id):

    nif, name = subs_by_id[subsidiary_id]

    # default values (standard mode)
    destination = f"{name} ({nif})"
    recipient_format = "both"

    if y["invoices"]["variants_enabled"]:

        sub_formats = y["invoices"]["subsidiary_format"]   # {"name": 1, "nif": 1, "both": 1}
        recipient_format = rv.choices(list(sub_formats.keys()),
                                weights=list(sub_formats.values()))[0]
        if recipient_format == "name":
            destination = name
        elif recipient_format == "nif":
            destination = nif
        else: # "both"
            destination = f"{name} ({nif})"

    # return text + format drawn (for GT variants)
    return destination, recipient_format


def build_invoice_lines(lines_by_order_id, order_id, product_format):
    invoice_lines = []
    for _, sku, description, quantity, unit_price in lines_by_order_id[order_id]:
        if product_format == "sku_desc":
            product_text = f"{sku} - {description}"
        else:                                   # "desc"
            product_text = description
        amount = Decimal(unit_price) * quantity
        invoice_lines.append((product_text, quantity, unit_price, f"{amount:.2f}"))
    return invoice_lines


def get_order_lines_data(y, r, rv, lines_by_order_id, order_id):

    # default value (standard mode)
    product_format = "sku_desc"

    if y["invoices"]["variants_enabled"]:
        prod_formats = y["invoices"]["product_format"]      # {"sku_desc": 1, "desc": 1}
        product_format = rv.choices(list(prod_formats.keys()),
                                weights=list(prod_formats.values()))[0]

    # create invoice lines according to product_format
    invoice_lines = build_invoice_lines(lines_by_order_id, order_id, product_format)

    # shuffle with main rng: same order in both modes
    r.shuffle(invoice_lines)

    # return lines + format drawn (for GT variants)
    return invoice_lines, product_format


def get_po_visibility(y, rv):

    # default value (standard mode): po_number always shown
    show_po = True

    if y["invoices"]["variants_enabled"]:
        show_po = rv.random() < y["invoices"]["p_po_number"]

    return show_po


def build_invoice_data(fake, y, r, rv, idx, order, subs_by_id, lines_by_order_id, ref_date):
    order_id, po_number, subsidiary_id, provider, order_date = order

    # invoice date between order date and fixed reference date
    start_date = date.fromisoformat(order_date)
    invoice_date = fake.date_between(start_date=start_date, end_date=ref_date)

    # create invoice number
    invoice_number = f"INV-{invoice_date.year}-{idx:05d}"

    # get destination data (text + format)
    destination, recipient_format = get_invoice_destination(y, rv, subs_by_id, subsidiary_id)

    # get all lines of order with product pattern & amount calculated
    lines, product_format = get_order_lines_data(y, r, rv, lines_by_order_id, order_id)

    # calculate and format total result
    total = sum(Decimal(amount) for _, _, _, amount in lines)

    # po_number shown or not in the invoice
    show_po = get_po_visibility(y, rv)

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


def render_invoice_md(invoice):
    lines = []

    # TITLE
    lines.append(f"# INVOICE {invoice["invoice_number"]}")
    lines.append("")

    # ISSUER & DESTINATION
    lines.append("| ISSUER | BILL TO |")
    lines.append("|---|---|")
    lines.append(f"| {invoice["issuer"]} | {invoice["recipient"]} |")
    lines.append("")

    # DATE & ORDER NUMBER
    if invoice["po_number"]:
        lines.append("| DATE | ORDER REF. |")
        lines.append("|---|---|")
        lines.append(f"| {invoice["date"]} | {invoice["po_number"]} |")
    else:
        lines.append("| DATE |")
        lines.append("|---|")
        lines.append(f"| {invoice["date"]} |")
    lines.append("")

    # ORDER LINES
    lines.append("| PRODUCT | QUANTITY | UNIT PRICE | AMOUNT |")
    lines.append("|---|---|---|---|")
    for product_text, quantity, unit_price, amount in invoice["lines"]:
        lines.append(f"| {product_text} | {quantity} | {unit_price} | {amount} |")

    # TOTAL (same 4 columns)
    lines.append(f"| | | TOTAL | {invoice["total"]} |")

    return "\n".join(lines) + "\n"


def create_invoice_files(data_path, invoices):

    # create invoices folder if not exist
    invoice_folder = data_path / "invoices"
    invoice_folder.mkdir(parents=True, exist_ok=True)

    for invoice in invoices:
        # create markdown text and write file
        md_text = render_invoice_md(invoice)
        md_path = invoice_folder / f"{invoice["invoice_number"]}.md"
        md_path.write_text(md_text, encoding="utf-8")

        # store file data in the invoice itself (for DB insert and GT)
        invoice["file_path"] = md_path.relative_to(data_path).as_posix()
        invoice["file_hash"] = hashlib.sha256(md_text.encode("utf-8")).hexdigest()


def save_invoice_reception(conn, r, y, invoices, ref_date):

    sql = """
        INSERT INTO invoice (id, file_path, file_hash, reception_date)
        VALUES (?, ?, ?, ?)
        """

    rows = []
    for idx, invoice in enumerate(invoices, start=1):
        invoice["invoice_id"] = idx
        # reception = invoice date + small delay, never after the reference date
        delay = r.randint(0, y["invoices"]["max_reception_delay_days"])
        reception_date = min(date.fromisoformat(invoice["date"]) + timedelta(days=delay), ref_date)

        # append row data (date as ISO text, like the other dates)
        rows.append((idx, invoice["file_path"], invoice["file_hash"], reception_date.isoformat()))

    # execute query and commit
    conn.executemany(sql, rows)
    conn.commit()

    return rows


def save_invoice_gt(data_path, y, invoices, lines_by_order_id):

    # create folder to save
    eval_folder = data_path / "eval"
    eval_folder.mkdir(parents=True, exist_ok=True)

    # header: everything needed to know which dataset this GT belongs to
    out = {
        "dataset_name": get_dataset_name(y),
        "seed": y["samples"]["seed"],
        "reference_date": y["samples"]["reference_date"].isoformat(),
        "n_orders": y["samples"]["n_orders"],
        "variants_enabled": y["invoices"]["variants_enabled"],
        "tricks_activated": y["samples"]["tricks_activated"],
        "invoices": []
    }

    # complete with invoice data
    for invoice in invoices:
        out["invoices"].append({
            "invoice_id": invoice["invoice_id"],
            "file_path": invoice["file_path"],
            "expected": {
                "status": "matched",
                "subsidiary_id": invoice["subsidiary_id"],
                "order_id": invoice["order_id"],
                "lines": [
                    {"order_id": invoice["order_id"], "line_no": line_no, "quantity": quantity, "unit_price": unit_price}
                    for line_no, _, _, quantity, unit_price in lines_by_order_id[invoice["order_id"]]
                ],
                "expected_order_balance": "0.00"
            },
            "variants": invoice["variants"]
        })

    with open(eval_folder / "ground_truth.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=2))
    return eval_folder / "ground_truth.json"


def run_generator(y, paths):
    conn = None
    try:

        # Get config data
        ref_date = y["samples"]["reference_date"]
        seed = y["samples"]["seed"]

        # create and connect to database
        create_database(paths["database_path"], paths["schema_path"])
        conn = connect_to_database(paths["database_path"])
        logger.info("Database created at %s", paths["database_path"])

        # obtain faker
        fake = Faker("es_ES")
        fake.seed_instance(seed)

        # obtain random: main rng for data, separate rng for invoice variants
        # (variants on/off does not change orders, line order or reception dates)
        r = random.Random(seed)
        rv = random.Random(f"{seed}-variants")

        # summary configuration
        config_summary = {
            "dataset_name": get_dataset_name(y),
            "seed": seed,
            "reference_date": ref_date.isoformat(),
            "n_orders": y["samples"]["n_orders"],
            "n_providers": y["samples"]["n_providers"],
            "variants_enabled": y["invoices"]["variants_enabled"],
            "tricks_activated": y["samples"]["tricks_activated"]
        }
        logger.info("Dataset created with config: %s", config_summary)

        # insert subsidiary data
        subsidiaries = create_subsidiaries(fake, conn)
        logger.info("%s subsidiaries added", len(subsidiaries))

        # insert product data
        products = create_products(conn, y["products"])
        logger.info("%s products added", len(products))

        # insert purchase_order
        purchase_orders = create_purchase_order(conn, r, fake, subsidiaries, y, ref_date)

        # insert purchase_order_lines
        orders_lines = create_order_lines(conn, r, y, products, purchase_orders)
        logger.info("%s purchase orders and %s order lines added", len(purchase_orders), len(orders_lines))

        # prepare dictionaries for invoices
        subs_by_id = {sub_id: (nif, name) for sub_id, nif, name in subsidiaries}
        prods_by_sku = {sku: description for sku, description, _ in products}
        lines_by_order_id = defaultdict(list)
        for order_id, line_no, product_id, quantity, unit_price in orders_lines:
            lines_by_order_id[order_id].append((line_no, product_id, prods_by_sku[product_id], quantity, unit_price))

        # build invoice data
        invoices = []
        for idx, order in enumerate(purchase_orders, start=1):
            invoices.append(build_invoice_data(fake, y, r, rv, idx, order, subs_by_id, lines_by_order_id, ref_date))

        # create invoice files (adds file_path and file_hash to each invoice)
        create_invoice_files(paths["data_path"], invoices)

        # summary variants
        variants_summary = {
            key: dict(Counter(inv["variants"][key] for inv in invoices))
            for key in ("po_number", "subsidiary", "product")
        }
        invoice_folder = paths["data_path"] / "invoices"
        logger.info("%s invoice files created in: %s with variants: %s",
                    len(invoices), invoice_folder, variants_summary)

        # save invoice reception
        save_invoice_reception(conn, r, y, invoices, ref_date)
        logger.info("%s invoice receipt saved in database", len(invoices))

        # save invoice gt for eval
        gt_path = save_invoice_gt(paths["data_path"], y, invoices, lines_by_order_id)
        logger.info("Ground truth for %s invoices saved in %s",
                    len(invoices), gt_path)
    except sqlite3.Error:
        logger.exception("Database error, removing database file")
        # if connection is open, close and remove ddbb
        if conn is not None:
            conn.close()
            conn = None
            paths["database_path"].unlink(missing_ok=True)
        raise
    finally:
        if conn is not None:
            conn.close()


# main
if __name__ == "__main__":

    setup_logging(paths["project_path"])

    logger.info("INIT")
    start_time = time.perf_counter()
    with open(paths["project_path"] / "config.yaml", encoding="utf-8") as stream:

        try:
            # open yaml
            y = yaml.safe_load(stream)

            # paths of this dataset (one folder per dataset)
            dataset_paths = build_dataset_paths(paths, get_dataset_name(y))

            # create generator
            run_generator(y, dataset_paths)

            end_time = time.perf_counter()
            logger.info("EXECUTION TIME: %.2f seconds. END.", (end_time - start_time))

        except yaml.YAMLError:
            logger.exception("Invalid config.yaml")
            raise
