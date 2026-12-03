import os
import tempfile

import pytest

# Use a throw-away database, real timers and a known PIN. This must run before backend.config is imported.
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="hci_test_"), "test.db")
os.environ["TIME_SCALE"] = "1.0"
os.environ["ADMIN_PIN"] = "test-pin"

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session  # noqa: E402

from backend import main, sessions  # noqa: E402
from backend.content import load_problems  # noqa: E402
from backend.db import create_tables, get_session, make_engine  # noqa: E402
from backend.tests.api_helpers import FakeClock  # noqa: E402


@pytest.fixture(scope="session")
def problems():
    return load_problems()


@pytest.fixture
def clock(monkeypatch):
    """Server time that only moves when a test calls clock.advance(seconds)."""
    fake = FakeClock()
    monkeypatch.setattr(sessions, "now_ms", fake)
    return fake


@pytest.fixture
def engine(tmp_path):
    """A fresh empty database for one test."""
    engine = make_engine(tmp_path / "api.db")
    create_tables(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine, clock):
    """HTTP client for the app, using the test database and the fake clock."""

    def test_session():
        with Session(engine) as db:
            yield db

    main.app.dependency_overrides[get_session] = test_session
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()
