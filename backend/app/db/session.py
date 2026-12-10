from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_database_path

database_path = get_database_path()
Path(database_path).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    "sqlite:///" + str(database_path).replace("\\", "/"),
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
