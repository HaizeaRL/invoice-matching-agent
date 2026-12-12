import logging
from pathlib import Path

# set schema file and db file paths
PROJECT_PATH = Path(__file__).resolve().parents[1]
SCHEMA_PATH = PROJECT_PATH / "src" / "db" / "schema.sql"
DATA_PATH = PROJECT_PATH / "data"
DATABASE_PATH = DATA_PATH / "database.db"

paths = {
        "project_path": PROJECT_PATH,
        "schema_path": SCHEMA_PATH,
        "data_path": DATA_PATH,
        "database_path": DATABASE_PATH
    }

def setup_logging(project_path, level=logging.INFO):

    # Logger loading
    logger = logging.getLogger()

    if not logger.handlers:
      
        logger.setLevel(level)

        log_folder = project_path / "logs" 
        log_folder.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_folder / "app.log", encoding="utf-8")
        stream_handler = logging.StreamHandler()

        formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")
        file_handler.setFormatter(formatter)
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)
