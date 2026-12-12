import pytest
import hashlib
import copy
from config import paths
from db.init_db import connect_to_database
from samples_generator import run_generator, get_dataset_name, build_dataset_paths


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