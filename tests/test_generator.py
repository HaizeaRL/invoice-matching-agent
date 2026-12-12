import hashlib
import copy
from config import paths
from samples_generator import run_generator
from db.init_db import connect_to_database


# --- helpers: paths constructor ---
def run_in (tmp_dir, y):

    # create new paths
    test_paths = {
        "project_path": tmp_dir,
        "data_path": tmp_dir / "data",
        "database_path":  tmp_dir / "data" / "database.db",
        "schema_path": paths["schema_path"]
    }

    # create data
    run_generator(y, test_paths)

    return compute_hashes(test_paths["data_path"])

def get_database_hash(data_path):
    conn = connect_to_database(data_path / "database.db")
    try:
        dump = "\n".join(conn.iterdump())
    finally:
        conn.close()
    return hashlib.sha256(dump.encode("utf-8")).hexdigest()


    
def compute_hashes(data_path):    
        
    # database data
    db_hash = get_database_hash(data_path)

    # invoice files 
    invoices_hashes = []
    for filename in sorted((data_path / "invoices").glob("*.md")):
        invoices_hashes.append(hashlib.sha256(filename.read_bytes()).hexdigest())


    # gt file
    gt_file_path = data_path / "eval" / "ground_truth.json"
    gt_hash = hashlib.sha256(gt_file_path.read_bytes()).hexdigest()

    return {"db": db_hash, "invoices": invoices_hashes, "gt": gt_hash}


    

# SAME SEED - SAME DATA TEST (reproducibily)
def test_generator_is_reproducible(tmp_path, config):

    first = run_in(tmp_path / "run1", config)
    second = run_in(tmp_path / "run2", config)

    # same? could be without any result
    assert first == second
    # count invoices files
    assert len(first["invoices"]) == config["samples"]["n_orders"]

# WITH DIFF SEED - DIFFERENT DATA TEST 
def test_generator_different_seed(tmp_path, config):

    first = run_in(tmp_path / "run1", config)

    # change seed
    config2 = copy.deepcopy(config)
    config2["samples"]["seed"] = config["samples"]["seed"] + 1

    other = run_in(tmp_path / "run2", config2)

    # distinct hashes
    assert first["invoices"] != other["invoices"]
    assert first["db"] != other["db"]