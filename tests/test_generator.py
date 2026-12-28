import pytest
import hashlib
import copy
import json
from config import paths
from db.init_db import connect_to_database
from samples_generator import run_generator, get_dataset_name, build_dataset_paths
from pathlib import Path


# --- helpers: paths constructor ---
def run_in(tmp_dir, y):

    # base paths in tmp (same structure as config.paths)
    base_paths = {
        "project_path": tmp_dir,
        "data_path": tmp_dir / "data",
        "database_path": tmp_dir / "data" / "database.db",
        "schema_path": paths["schema_path"]
    }

    # dataset paths: same function as main -> data/<dataset>/
    dataset_paths = build_dataset_paths(base_paths, get_dataset_name(y))

    # create data
    run_generator(y, dataset_paths)

    return dataset_paths

def get_table_rows(dataset_paths, table):
    conn = connect_to_database(dataset_paths["database_path"])
    try:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
    finally:
        conn.close()
    return rows


def load_gt(dataset_paths):
    gt_path = dataset_paths["data_path"] / "eval" / "ground_truth.json"
    return json.loads(gt_path.read_text(encoding="utf-8"))



def get_database_hash(dataset_paths):
    conn = connect_to_database(dataset_paths["database_path"])
    try:
        dump = "\n".join(conn.iterdump())
    finally:
        conn.close()
    return hashlib.sha256(dump.encode("utf-8")).hexdigest()


    
def compute_hashes(dataset_paths):    
        
    # database data
    db_hash = get_database_hash(dataset_paths)

    # invoice files 
    invoices_hashes = []
    for filename in sorted((dataset_paths["data_path"] / "invoices").glob("*.md")):
        invoices_hashes.append(hashlib.sha256(filename.read_bytes()).hexdigest())


    # gt file
    gt_file_path = dataset_paths["data_path"] / "eval" / "ground_truth.json"
    gt_hash = hashlib.sha256(gt_file_path.read_bytes()).hexdigest()

    return {"db": db_hash, "invoices": invoices_hashes, "gt": gt_hash}


# --- tests ---

# SAME SEED - SAME DATA TEST (reproducibily)
@pytest.mark.parametrize("variants_enabled", [False, True])
def test_generator_is_reproducible(tmp_path, config, variants_enabled):

    # config with the corresponding parameterized value
    y = copy.deepcopy(config)
    y["invoices"]["variants_enabled"] = variants_enabled

    first = compute_hashes(run_in(tmp_path / "run1", y))
    second = compute_hashes(run_in(tmp_path / "run2", y))

    # same? could be without any result
    assert first == second
    # count invoices files
    assert len(first["invoices"]) == y["samples"]["n_orders"]

# WITH DIFF SEED - DIFFERENT DATA TEST 
@pytest.mark.parametrize("variants_enabled", [False, True])
def test_generator_different_seed(tmp_path, config, variants_enabled):

    # config with the corresponding parameterized value
    y = copy.deepcopy(config)
    y["invoices"]["variants_enabled"] = variants_enabled

    first = compute_hashes(run_in(tmp_path / "run1", y))

    # change seed
    y2 = copy.deepcopy(y)
    y2["samples"]["seed"] = y["samples"]["seed"] + 1

    other = compute_hashes(run_in(tmp_path / "other", y2))

    # distinct hashes
    assert first["invoices"] != other["invoices"]
    assert first["db"] != other["db"]


# OUTPUT LOCATION TEST (one folder per dataset)
@pytest.mark.parametrize("variants_enabled", [False, True])
def test_generator_writes_in_dataset_folder(tmp_path, config, variants_enabled):

    # config with the corresponding parameterized value
    y = copy.deepcopy(config)
    y["invoices"]["variants_enabled"] = variants_enabled

    dataset_paths = run_in(tmp_path, y)
    data_path = dataset_paths["data_path"]

    # folder name with the flag suffix
    expected_suffix = "_variants" if variants_enabled else "_standard"
    assert data_path.name.endswith(expected_suffix)

    # db, invoices and gt inside the dataset folder
    assert dataset_paths["database_path"].parent == data_path
    assert dataset_paths["database_path"].exists()
    assert len(list((data_path / "invoices").glob("*.md"))) == y["samples"]["n_orders"]
    assert (data_path / "eval" / "ground_truth.json").exists()

    # nothing written outside: only this dataset folder in data/
    assert [p.name for p in (tmp_path / "data").iterdir()] == [data_path.name]

    # gt header matches the requested dataset
    gt = load_gt(dataset_paths)
    assert gt["dataset_name"] == data_path.name
    assert gt["variants_enabled"] is variants_enabled


# FLAG CONTENT TEST (standard vs variants, same orders)
def test_variants_flag_content(tmp_path, config):

    y_std = copy.deepcopy(config)
    y_std["invoices"]["variants_enabled"] = False
    y_var = copy.deepcopy(config)
    y_var["invoices"]["variants_enabled"] = True

    std = run_in(tmp_path / "std", y_std)
    var = run_in(tmp_path / "var", y_var)

    # standard: every invoice in the easy format
    for invoice in load_gt(std)["invoices"]:
        assert invoice["variants"] == {"po_number": True, "subsidiary": "both", "product": "sku_desc"}

    # variants: more than one value per dimension (the flag really does something)
    gt_var = load_gt(var)
    for key in ("po_number", "subsidiary", "product"):
        assert len({invoice["variants"][key] for invoice in gt_var["invoices"]}) > 1

    # same seed: same orders and lines in both modes (separate rng for variants)
    assert get_table_rows(std, "purchase_order") == get_table_rows(var, "purchase_order")
    assert get_table_rows(std, "order_line") == get_table_rows(var, "order_line")

# INVOICE NUMBERS TEST (no leakage: INV number does not reveal the order)
@pytest.mark.parametrize("variants_enabled", [False, True])
def test_invoice_numbers_do_not_follow_orders(tmp_path, config, variants_enabled):

    # config with the corresponding parameterized value
    y = copy.deepcopy(config)
    y["invoices"]["variants_enabled"] = variants_enabled

    gt = load_gt(run_in(tmp_path, y))

    # same position in both lists = same invoice
    numbers = [int(Path(inv["file_path"]).stem.split("-")[-1]) for inv in gt["invoices"]]
    order_ids = [inv["expected"]["order_id"] for inv in gt["invoices"]]

    # unique and complete: 1..n_orders
    assert sorted(numbers) == list(range(1, y["samples"]["n_orders"] + 1))

    # shuffled: numbers do not follow the orders
    assert numbers != order_ids