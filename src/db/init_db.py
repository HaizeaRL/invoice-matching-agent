import sqlite3
import logging
from config import  paths, setup_logging

# get logger
logger = logging.getLogger(__name__)


def connect_to_database(db_path):    

    # connect and create database
    connection = sqlite3.connect(db_path)
    # activate foreign keys
    connection.execute("PRAGMA foreign_keys = ON")
   
    return connection

def create_database(db_path, schema_path):
    conn = None
    try:

        # create data folder if not exist
        db_path.parent.mkdir(parents=True, exist_ok=True)


        # read schema first: fail before touching the DB
        with open(schema_path, encoding="utf-8") as f:
            # get schema
            schema_sql = f.read()

        # remove bbdd if exist
        db_path.unlink(missing_ok=True)    
            
        # create bbdd with foreign keys ativate
        conn = connect_to_database(db_path) 
        conn.executescript(schema_sql)
        
    except sqlite3.Error:
        logger.exception("Database error, removing database file")
        # if connection is open, close and remove ddbb
        if conn is not None:
            conn.close()
            conn = None
            db_path.unlink(missing_ok=True)
        raise
    finally:
        if conn is not None:
            conn.close()

# main
if __name__ == "__main__":

    setup_logging(paths["project_path"])
    create_database(paths["database_path"], paths["schema_path"])
