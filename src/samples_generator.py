import sqlite3
from pathlib import Path
import yaml
from faker import Faker
from db.init_db import create_database, connect_to_database


# set schema file and db file paths
PROJECT_PATH = Path(__file__).resolve().parents[1] 
DB_FOLDER_PATH = PROJECT_PATH / "src" / "db" / "schema.sql"
DATA_PATH = PROJECT_PATH / "data"
DATABASE_PATH = DATA_PATH / "database.db"

def create_subsidiaries(fake, conn):
 
    countries =  ["North", "South", "East"]
    filial = fake.company()

    sql = "INSERT INTO subsidiary (id, nif, name) VALUES (?, ?, ?)"
    rows = [
       (idx,  fake.cif(), f"{filial} ({country})",)
        for idx, country in enumerate(countries, start=1)
    ]
    conn.executemany(sql, rows)
    conn.commit()


# main
if __name__ == "__main__":
    with open(PROJECT_PATH / "config.yaml", encoding ="utf-8") as stream:
        conn = None
        try:

            # open yaml
            y  = yaml.safe_load(stream)

            # create and connect to database
            create_database(DATABASE_PATH, DB_FOLDER_PATH)
            conn = connect_to_database(DATABASE_PATH)

            # obtain faker
            fake = Faker("es_ES")
            fake.seed_instance(y["samples"]["seed"])

            # insert subsidiary data
            create_subsidiaries(fake, conn)
            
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
        

