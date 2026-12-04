import os
import tempfile

import pytest

# Use a throw-away database, real timers, a known PIN and the fake LLM (never the network).
# This must run before backend.config is imported; it also overrides any value of a local .env file.
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="hci_test_"), "test.db")
os.environ["TIME_SCALE"] = "1.0"
os.environ["ADMIN_PIN"] = "test-pin"
os.environ["ASK_MANIP_CHECK"] = "true"
os.environ["ALLOW_REMOTE_ADMIN"] = "false"
os.environ["HINT_UNLOCK_SECONDS"] = "30"
os.environ["HINT_UNLOCK_REQUIRES_RUN"] = "true"
os.environ["LLM_PROVIDER"] = "fake"
os.environ["LLM_MAX_MESSAGES_PER_STUDENT"] = "10"
os.environ["LLM_PRICE_INPUT_PER_M"] = "0.15"
os.environ["LLM_PRICE_OUTPUT_PER_M"] = "0.60"
os.environ.pop("LLM_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session  # noqa: E402

from backend import chat, main, sessions  # noqa: E402

LOCAL_CLIENT = ("127.0.0.1", 50000)  # requests come from this laptop (the admin API refuses other computers)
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
    chat.wait_for_solution_checks()  # background contains_solution checks write to this database
    engine.dispose()


@pytest.fixture
def client(engine, clock):
    """HTTP client for the app, using the test database and the fake clock."""

    def test_session():
        with Session(engine) as db:
            yield db

    main.app.dependency_overrides[get_session] = test_session
    with TestClient(main.app, client=LOCAL_CLIENT) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()
