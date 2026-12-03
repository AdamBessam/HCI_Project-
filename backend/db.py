"""Database connection (SQLite through SQLModel)."""

import time
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

from backend import config


def now_ms() -> int:
    """Current server time in milliseconds (used for every timestamp we store)."""
    return int(time.time() * 1000)


def make_engine(db_path: Path):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI may use the connection from different threads.
    return create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})


engine = make_engine(config.DB_PATH)


def create_tables(target_engine=None) -> None:
    """Create all tables that do not exist yet."""
    from backend import models  # noqa: F401  (importing the models registers the tables)

    SQLModel.metadata.create_all(target_engine or engine)


def get_session():
    """FastAPI dependency: one database session per request."""
    with Session(engine) as session:
        yield session
