import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = BACKEND_DIR / "data" / "atoms_demo.db"
load_dotenv(BACKEND_DIR / ".env")


def get_database_path():
    configured_path = os.getenv("DATABASE_PATH", "").strip()
    if not configured_path:
        return DEFAULT_DATABASE_PATH

    path = Path(configured_path)
    if not path.is_absolute():
        path = BACKEND_DIR / path
    return path
