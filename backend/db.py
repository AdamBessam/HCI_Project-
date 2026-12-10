"""Database connection (SQLite through SQLModel)."""

import time
from pathlib import Path

from sqlalchemy import inspect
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

    database = target_engine or engine
    schema = inspect(database)
    if schema.has_table("participant"):
        columns = {column["name"] for column in schema.get_columns("participant")}
        if not {"protocol_version", "is_pilot", "session_key", "provenance"} <= columns:
            raise RuntimeError("This database has the historical schema. Set DB_PATH to a new database for paper-aligned-v1.")
    SQLModel.metadata.create_all(database)


def get_session():
    """FastAPI dependency: one database session per request."""
    with Session(engine) as session:
        yield session


def begin_write(db: Session) -> None:
    """Reserve SQLite's writer before reading state used to decide a transition."""
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
