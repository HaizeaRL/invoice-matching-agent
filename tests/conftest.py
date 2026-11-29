import pytest
from db.init_db import create_database, connect_to_database, DB_FOLDER_PATH

@pytest.fixture
def conn(tmp_path):                      # new path for each est
    db_path = tmp_path / "test.db"
    create_database(db_path, DB_FOLDER_PATH / "schema.sql")
    connection = connect_to_database(db_path)   #  PRAGMA foreign_keys active
    yield connection                   
    connection.close()                   # clear database connection