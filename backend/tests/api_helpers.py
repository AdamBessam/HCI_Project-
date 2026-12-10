"""Small helpers shared by the API tests (fixtures are in conftest.py)."""

from sqlmodel import Session, select

from backend import sessions
from backend.models import Participant

START_MS = 1_700_000_000_000

# A valid answer for every non-problem screen (see backend/questionnaires.py).
VALID_ANSWERS = {
    "consent": {"agreed": True},
    "background": {
        "years_programming": 3,
        "python_level": 3,
        "know_two_pointers": "heard",
        "know_sliding_window": "never_heard",
        "know_prefix_sums": "used",
        "ai_use": "weekly",
    },
    "prediction": {"predicted": 1},
    "questionnaire": {**{f"imi_pc_{i}": 4 for i in range(1, 8)}, "manip_check": 5},  # the items of content/texts.json
    "debrief": {"comment": ""},
}


class FakeClock:
    def __init__(self):
        self.now = START_MS

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += int(seconds * 1000)


def new_participant(engine, **kwargs) -> Participant:
    """Create a participant (real timers) and return it detached from the database session."""
    with Session(engine) as db:
        participant = sessions.create_participant(db, time_scale=1.0, **kwargs)
        db.commit()
        db.refresh(participant)
        db.expunge(participant)
    return participant


def url(token, action):
    return f"/api/session/{token}/{action}"


def state(client, token):
    response = client.get(url(token, "state"))
    assert response.status_code == 200, response.text
    return response.json()


def submit(client, token, step_index, **body):
    return client.post(url(token, "submit"), json={"step_index": step_index, **body})


def go_to_step(client, token, step_type, block_index=None):
    """Submit steps until the current step has type `step_type` (in block `block_index`).

    Problems are submitted with empty blanks, other screens with VALID_ANSWERS.
    """
    current = state(client, token)
    while current["step"]["type"] != step_type or (block_index and current["step"]["block_index"] != block_index):
        if current["problem"]:
            body = {"answers": ["", "", "", ""]}
        else:
            body = {"data": VALID_ANSWERS.get(current["step"]["type"], {})}
        response = submit(client, token, current["step"]["index"], **body)
        assert response.status_code == 200, response.text
        current = response.json()
    return current


def query(engine, model, **filters):
    with Session(engine) as db:
        statement = select(model)
        for name, value in filters.items():
            statement = statement.where(getattr(model, name) == value)
        return db.exec(statement.order_by(model.id)).all()
