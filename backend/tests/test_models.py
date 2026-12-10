from sqlmodel import Session, select

from backend.counterbalance import assign
from backend.db import create_tables, make_engine, now_ms
from backend.models import Attempt, Event, Participant, StepResponse
from backend.plan import build_plan


def test_tables_store_and_load_json_columns(tmp_path):
    engine = make_engine(tmp_path / "study.db")
    create_tables(engine)
    order_letter, rotation, blocks = assign(1)

    with Session(engine) as db:
        participant = Participant(
            number=1,
            code="P01",
            token="secret-token",
            order_letter=order_letter,
            rotation=rotation,
            blocks=blocks,
            plan=build_plan(blocks),
            created_at_ms=now_ms(),
        )
        db.add(participant)
        db.commit()
        db.refresh(participant)

        db.add(
            Attempt(
                participant_id=participant.id,
                step_index=2,
                problem_id="tutorial",
                role="tutorial",
                answers=["values[0]", "", "x", "y"],
                step_results=[True, False, False, False],
                score=25,
                full_program_passed=False,
                needs_review=False,
                submit_reason="timeout",
                started_at_ms=1,
                submitted_at_ms=2,
            )
        )
        db.add(
            StepResponse(
                participant_id=participant.id,
                step_index=1,
                step_type="background",
                data={"years_programming": 3, "python_level": 2},
                started_at_ms=1,
                submitted_at_ms=2,
            )
        )
        db.add(Event(participant_id=participant.id, ts_server=now_ms(), type="session_created", payload={"order": "A"}))
        db.commit()

    with Session(engine) as db:
        participant = db.exec(select(Participant)).one()
        assert participant.status == "created"
        assert participant.current_step == 0
        assert len(participant.plan) == 30
        assert participant.plan[2]["problem_id"] == "tutorial"
        assert participant.blocks[0] == ["answer_first", "two_pointers"]  # JSON turns tuples into lists

        attempt = db.exec(select(Attempt)).one()
        assert attempt.step_results == [True, False, False, False]
        assert db.exec(select(StepResponse)).one().data["python_level"] == 2
        assert db.exec(select(Event)).one().payload == {"order": "A"}

    engine.dispose()


def test_historical_schema_is_rejected_without_writing(tmp_path):
    import sqlite3

    import pytest

    from backend.db import create_tables, make_engine

    path = tmp_path / "historical.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE participant (id INTEGER PRIMARY KEY, code TEXT)")
        db.execute("INSERT INTO participant VALUES (1, 'P01')")
    before = path.read_bytes()
    target = make_engine(path)
    try:
        with pytest.raises(RuntimeError, match="historical schema"):
            create_tables(target)
    finally:
        target.dispose()
    assert path.read_bytes() == before
