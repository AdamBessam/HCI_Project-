"""Research export checks using a disposable in-memory database."""

import json

from sqlmodel import Session, SQLModel, create_engine

from backend.export import attempt_rows, full_dump, participant_rows, response_rows
from backend.models import Attempt, Event, Participant, StepResponse
from backend.plan import build_plan
from backend.provenance import session_provenance


def test_export_join_keys_raw_records_and_token_redaction():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        blocks = [("answer_first", "two_pointers"), ("system", "sliding_window"), ("learner", "prefix_sums")]
        token = "fixture-private-bearer-76"
        participant = Participant(code="T01", token=token, number=1, order_letter="A", rotation=0,
                                  blocks=blocks, plan=build_plan(blocks), created_at_ms=0, status="in_progress",
                                  session_key="73e093cf-882e-455e-96a5-685933710a38", protocol_version="paper-aligned-v1",
                                  is_pilot=True, provenance=session_provenance(build_plan(blocks), 1.0, True))
        db.add(participant)
        db.flush()
        step = next(s for s in participant.plan if s["type"] == "questionnaire")
        db.add(StepResponse(participant_id=participant.id, step_index=step["index"], step_type="questionnaire",
                            block_index=1, data={"imi_pc_2": 1, "manip_check": 6}, started_at_ms=1, submitted_at_ms=3))
        db.add(Attempt(participant_id=participant.id, step_index=2, problem_id="tutorial", role="tutorial",
                       answers=["0", "", "", ""], step_results=[True, False, False, False], score=25,
                       full_program_passed=False, needs_review=False, submit_reason="timeout",
                       started_at_ms=1, submitted_at_ms=4001))
        db.add(Event(participant_id=participant.id, type="session_started", ts_server=1))
        db.commit()
        dumped = full_dump(db)
        data = json.loads(dumped)
        session_key = participant_rows(db)[0]["session_key"]
        assert token not in dumped and "token" not in data["participants"][0]
        assert all(data[group][0]["session_key"] == session_key for group in
                   ("participants", "attempts", "step_responses", "events", "blocks"))
        assert json.loads(response_rows(db)[0]["data"]) == {"imi_pc_2": 1, "manip_check": 6}
        assert attempt_rows(db)[0]["duration_s"] == 4 and attempt_rows(db)[0]["score"] == 25
        assert data["participants"][0]["plan"] == participant.plan
        assert "content/problems.json" in data["sha256"] and data["export_schema_version"] == "research-export-v1"
        participant.token = "another-generated-bearer"
        db.commit()
        assert participant_rows(db)[0]["session_key"] == session_key
        assert data["participants"][0]["provenance"] == participant.provenance
        assert json.loads(participant_rows(db)[0]["session_provenance"]) == participant.provenance


def test_unknown_historical_provenance_is_explicit():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        participant = Participant(
            code="P01", token="legacy-token", number=1, order_letter="A", rotation=0, blocks=[],
            plan=[], created_at_ms=42,
        )
        db.add(participant)
        db.commit()
        [row] = participant_rows(db)
        assert row["protocol_version"] == row["provenance_status"] == "legacy-unversioned"
        assert row["session_provenance"] is None and row["is_pilot"] is None
        archived = json.loads(full_dump(db))["participants"][0]
        assert archived["provenance"] is None and archived["session_key"] == row["session_key"]
