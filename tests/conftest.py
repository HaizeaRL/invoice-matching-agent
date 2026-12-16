import pytest
from db.init_db import create_database, connect_to_database
from config import paths, load_config

@pytest.fixture
def conn(tmp_path):                      # new path for each est
    db_path = tmp_path / "test.db"
    create_database(db_path, paths["schema_path"])
    connection = connect_to_database(db_path)   #  PRAGMA foreign_keys active
    yield connection                   
    connection.close()       
    
@pytest.fixture
def config():
    return load_config(paths["config_path"])