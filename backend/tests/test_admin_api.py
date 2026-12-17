"""Experimenter API (SPEC §12) and exports (SPEC §11)."""

import csv
import io
import json

import pytest

from backend import sessions
from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS
from backend.models import Attempt, Event, Participant, StepResponse
from backend.runner import RunnerUnavailable
from backend.scoring import SCORER_VERSION
from backend.tests.api_helpers import go_to_step, query, state, submit

PIN = "test-pin"  # set in conftest.py
# Reverse traversal works as a full program, while the supported contexts scan forward.
DIFFERENT_APPROACH = ["values[0]", "range(len(values)-1, -1, -1)", "values[i] > best", "values[i]"]


@pytest.fixture
def admin(client):
    assert client.post("/api/admin/login", json={"pin": PIN}).status_code == 200
    return client


def create(admin, **body):
    response = admin.post("/api/admin/sessions", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def token_of(session):
    return session["url"].removeprefix("/s/")


def read_csv(admin, name):
    response = admin.get(f"/api/admin/export/{name}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    return response.text, list(csv.DictReader(io.StringIO(response.text)))


# --- login ---------------------------------------------------------------------------------------------


def test_admin_pages_need_the_pin(client):
    assert client.get("/api/admin/sessions").status_code == 401
    assert client.get("/api/admin/export/blocks.csv").status_code == 401
    assert client.post("/api/admin/login", json={"pin": "0000"}).status_code == 401
    assert client.get("/api/admin/me").status_code == 401

    assert client.post("/api/admin/login", json={"pin": PIN}).status_code == 200
    assert client.get("/api/admin/me").json() == {"time_scale": 1.0}

    client.post("/api/admin/logout")
    assert client.get("/api/admin/me").status_code == 401


# --- creating sessions -----------------------------------------------------------------------------


def test_next_session_preview(admin):
    preview = admin.get("/api/admin/next-session").json()
    assert (preview["number"], preview["code"]) == (1, "P01")
    assert (preview["order_letter"], preview["rotation"]) == ("A", 0)
    assert preview["blocks"] == [list(block) for block in blocks_for("A", 0)]

    changed = admin.get("/api/admin/next-session", params={"order_letter": "C", "rotation": 2}).json()
    assert (changed["default_order_letter"], changed["order_letter"], changed["rotation"]) == ("A", "C", 2)
    assert changed["blocks"] == [list(block) for block in blocks_for("C", 2)]


def test_sessions_get_the_next_number_and_default_assignment(admin, engine):
    first, second = create(admin), create(admin)
    assert (first["code"], first["order_letter"], first["rotation"]) == ("P01", "A", 0)
    assert (second["code"], second["order_letter"], second["rotation"]) == ("P02", "B", 0)
    assert first["url"].startswith("/s/") and first["status"] == "created"
    assert query(engine, Event, type="admin_override") == []


def test_assignment_override_is_logged(admin, engine):
    session = create(admin, order_letter="D", rotation=1)
    assert (session["code"], session["order_letter"], session["rotation"]) == ("P01", "D", 1)
    assert session["blocks"] == [list(block) for block in blocks_for("D", 1)]
    payload = query(engine, Event, type="admin_override")[0].payload
    assert payload == {
        "action": "set_assignment", "default_order_letter": "A", "default_rotation": 0, "order_letter": "D", "rotation": 1,
    }


@pytest.mark.parametrize("body", [{"order_letter": "G"}, {"rotation": 3}])
def test_invalid_override_is_rejected(admin, body):
    assert admin.post("/api/admin/sessions", json=body).status_code == 422


def test_pilots_can_be_deleted_at_any_status_without_reusing_codes(admin, engine):
    create(admin, is_pilot=True)
    assert admin.delete("/api/admin/sessions/P01").status_code == 200
    assert admin.get("/api/admin/sessions").json() == []
    assert admin.get("/api/admin/next-session").json()["number"] == 2

    active = create(admin, is_pilot=True)
    completed = create(admin, is_pilot=True)
    assert (active["code"], completed["code"]) == ("P02", "P03")
    go_to_step(admin, token_of(active), "version_intro")
    go_to_step(admin, token_of(completed), "done")

    assert admin.delete("/api/admin/sessions/P02").json() == {"deleted": "P02"}
    [remaining] = query(engine, Participant)
    assert remaining.code == "P03"
    for table in (Attempt, StepResponse, Event):
        rows = query(engine, table)
        assert rows and all(row.participant_id == remaining.id for row in rows)
    assert admin.delete("/api/admin/sessions/P03").json() == {"deleted": "P03"}
    assert create(admin, is_pilot=True)["code"] == "P04"
    assert admin.delete("/api/admin/sessions/P99").status_code == 404


def test_study_data_requires_confirmed_individual_withdrawal(admin, engine):
    first = create(admin)
    pilot = create(admin, is_pilot=True)
    go_to_step(admin, token_of(first), "version_intro")
    assert admin.delete("/api/admin/sessions").status_code == 405
    assert admin.delete("/api/admin/sessions/P01").status_code == 403
    assert admin.post("/api/admin/sessions/P01/skip", json={"step_index": 4}).status_code == 403
    endpoint = "/api/admin/sessions/P01/withdraw"
    assert admin.post(endpoint, json={"pin": PIN, "session_key": pilot["session_key"]}).status_code == 409
    assert admin.post(endpoint, json={"pin": "wrong", "session_key": first["session_key"]}).status_code == 403
    assert len(query(engine, Participant)) == 2
    assert admin.post(endpoint, json={"pin": PIN, "session_key": first["session_key"]}).json() == {"deleted": "P01"}
    assert admin.get(f"/api/session/{token_of(first)}/state").status_code == 404
    [remaining] = query(engine, Participant)
    assert remaining.code == "P02"
    assert query(engine, Attempt) == []
    assert query(engine, StepResponse) == []
    assert all(event.participant_id == remaining.id for event in query(engine, Event))
    assert create(admin)["code"] == "P03"


# --- following a session -----------------------------------------------------------------------------


def test_sessions_list_shows_progress(admin):
    token = token_of(create(admin))
    state(admin, token)
    submit(admin, token, 0, data={"agreed": True})
    [row] = admin.get("/api/admin/sessions").json()
    assert (row["status"], row["current_step"], row["step_type"], row["total_steps"]) == ("in_progress", 1, "background", 27)


def test_needs_review_is_flagged_and_override_endpoint_is_removed(admin):
    token = token_of(create(admin))
    current = go_to_step(admin, token, "tutorial")
    submit(admin, token, current["step"]["index"], answers=DIFFERENT_APPROACH)

    [attempt] = admin.get("/api/admin/sessions/P01").json()["attempts"]
    assert (attempt["score"], attempt["full_program_passed"], attempt["needs_review"]) == (75, True, True)
    assert attempt["score_provisional"] and attempt["scorer_version"] == SCORER_VERSION
    assert attempt["grading_context"] == "scan including the first index"
    assert "unmodelled solution context" in attempt["review_reasons"]
    _, exported = read_csv(admin, "attempts.csv")
    assert exported[0]["score_provisional"] == "True"
    assert json.loads(exported[0]["review_reasons"]) == attempt["review_reasons"]
    assert "override_score" not in attempt and "final_score" not in attempt
    assert admin.get("/api/admin/sessions").json()[0]["needs_review_count"] == 1
    assert admin.put(f"/api/admin/attempts/{attempt['id']}/override", json={"override_score": 100}).status_code == 405


def test_value_based_tutorial_is_exported_without_contributing_to_block_scores(admin):
    token = token_of(create(admin, is_pilot=True))
    current = go_to_step(admin, token, "tutorial")
    response = submit(admin, token, current["step"]["index"], answers=["values[0]", "values", "i > best", "i"])
    assert response.status_code == 200

    _, [attempt] = read_csv(admin, "attempts.csv")
    assert attempt["role"] == "tutorial"
    assert [attempt[f"step_{index}_correct"] for index in range(1, 5)] == ["True"] * 4
    assert attempt["score"] == "100" and attempt["full_program_passed"] == "True"
    assert attempt["score_provisional"] == "False" and json.loads(attempt["review_reasons"]) == []
    assert attempt["scorer_version"] == SCORER_VERSION
    assert attempt["grading_context"] == "scan including the first value"

    _, blocks = read_csv(admin, "blocks.csv")
    assert len(blocks) == 3
    for block in blocks:
        for role in ("pre", "train", "post"):
            assert block[f"{role}_submitted"] == "0" and block[f"{role}_score"] == ""
        assert block["learning_gain"] == ""


def test_session_detail(admin):
    token = token_of(create(admin))
    go_to_step(admin, token, "version_intro")
    detail = admin.get("/api/admin/sessions/P01").json()
    assert detail["step_type"] == "version_intro"
    assert [r["step_type"] for r in detail["responses"]] == ["consent", "background"]
    assert [a["role"] for a in detail["attempts"]] == ["tutorial", "pre"]
    assert [row["block_index"] for row in detail["block_metrics"]] == [1, 2, 3]
    assert admin.get("/api/admin/sessions/P99").status_code == 404


def test_skip_current_step(admin, engine):
    token = token_of(create(admin, is_pilot=True))
    state(admin, token)
    response = admin.post("/api/admin/sessions/P01/skip", json={"step_index": 0})
    assert response.json()["step_type"] == "background"
    assert state(admin, token)["step"]["type"] == "background"
    assert query(engine, StepResponse) == []  # nothing stored for the skipped step
    assert query(engine, Event, type="admin_override")[0].payload == {"action": "skip_step", "step_type": "consent"}

    assert admin.post("/api/admin/sessions/P01/skip", json={"step_index": 0}).status_code == 409  # already skipped
    go_to_step(admin, token, "done")
    assert admin.post("/api/admin/sessions/P01/skip", json={"step_index": 29}).status_code == 409


def test_pilot_cannot_skip_an_accepted_submission(admin, engine, problems, monkeypatch):
    token = token_of(create(admin, is_pilot=True))
    index = go_to_step(admin, token, "tutorial")["step"]["index"]
    answers = problems["tutorial"].reference_blanks

    def unavailable(*args):
        raise RunnerUnavailable("Synthetic runner outage")

    with monkeypatch.context() as outage:
        outage.setattr(sessions, "score_answers", unavailable)
        assert submit(admin, token, index, answers=answers).status_code == 503
        response = admin.post("/api/admin/sessions/P01/skip", json={"step_index": index})
        assert response.status_code == 409
        assert query(engine, Event, type="admin_override", step_index=index) == []
        assert query(engine, Participant)[0].current_step == index

    assert state(admin, token)["step"]["index"] == index + 1
    [attempt] = query(engine, Attempt, step_index=index)
    assert attempt.answers == answers and attempt.score == 100


# --- exports -------------------------------------------------------------------------------------------


def test_exports_after_a_full_session(admin):
    token = token_of(create(admin))
    create(admin)  # P02 never starts: no rows in blocks.csv
    go_to_step(admin, token, "done")

    text, blocks = read_csv(admin, "blocks.csv")
    assert text.splitlines()[0] == ",".join(BLOCK_COLUMNS)
    assert [(row["participant_code"], row["block_index"], row["version"]) for row in blocks] == [
        ("P01", "1", "answer_first"), ("P01", "2", "system"), ("P01", "3", "learner"),
    ]
    assert (blocks[0]["predicted"], blocks[0]["post_score"], blocks[0]["manip_check"]) == ("1", "0.0", "5")

    _, participants = read_csv(admin, "participants.csv")
    assert [p["participant_code"] for p in participants] == ["P01", "P02"]
    assert (participants[0]["years_programming"], participants[0]["ai_use"], participants[0]["status"]) == ("3", "weekly", "completed")
    assert participants[0]["block1_version"] == "answer_first"
    assert participants[1]["years_programming"] == ""  # P02 has no answers yet

    _, attempts = read_csv(admin, "attempts.csv")
    assert len(attempts) == 13  # tutorial + 3 x (1 pre + 2 train + 1 post)
    assert attempts[0]["problem_id"] == "tutorial" and attempts[0]["answer_1"] == ""

    _, events = read_csv(admin, "events.csv")
    assert {"session_created", "step_started", "problem_submitted", "session_completed"} <= {e["type"] for e in events}

    _, answers = read_csv(admin, "answers.csv")
    assert "data" not in answers[0] and all(row["question"] for row in answers)
    part1 = {row["question"]: row["answer"] for row in answers if row["step_type"] == "questionnaire" and row["block_index"] == "1"}
    assert part1["manip_check"] == "5" and len(part1) == 8  # 7 control items + manipulation check
    background = {row["question"]: row["answer"] for row in answers if row["step_type"] == "background"}
    assert (background["years_programming"], background["ai_use"]) == ("3", "weekly")

    dump = admin.get("/api/admin/export/dump.json").json()
    assert (len(dump["participants"]), len(dump["attempts"]), len(dump["blocks"])) == (2, 13, 3)
    assert json.loads(events[0]["payload"])["order_letter"] == "A"

    assert admin.get("/api/admin/export/secrets.txt").status_code == 404


def test_answers_are_flattened_to_one_row_per_question():
    from backend.export import flatten_answers

    assert flatten_answers({"a": 1, "b": {"c": [2, 3]}, "d": {}}) == [("a", 1), ("b.c.1", 2), ("b.c.2", 3)]


def test_full_duration_pilot_has_explicit_metadata(admin, engine):
    result = create(admin, is_pilot=True)
    assert (result["protocol_version"], result["is_pilot"], result["time_scale"]) == ("paper-aligned-v1", True, 1)
    assert admin.get("/api/admin/sessions").json()[0]["is_pilot"] is True
    assert state(admin, token_of(result))["is_pilot"] is True
    [event] = query(engine, Event, type="session_created")
    assert (event.payload["protocol_version"], event.payload["is_pilot"]) == ("paper-aligned-v1", True)


def test_scaled_session_is_always_a_pilot(admin, monkeypatch):
    monkeypatch.setattr("backend.config.TIME_SCALE", 0.1)
    result = create(admin, is_pilot=False)
    assert (result["is_pilot"], result["time_scale"]) == (True, 0.1)


def test_corrected_block_metrics_use_percentage_gain_and_seven_items(admin, problems):
    from backend.tests.api_helpers import VALID_ANSWERS

    token = token_of(create(admin))
    current = state(admin, token)
    while current["step"]["type"] != "done":
        step = current["step"]
        if current["problem"]:
            problem = problems[current["problem"]["id"]]
            blanks = {"pre": 1, "post": 4}.get(problem.role, 0)
            body = {"answers": problem.reference_blanks[:blanks] + [""] * (4 - blanks)}
        elif step["type"] == "prediction":
            body = {"data": {"predicted": 60}}
        elif step["type"] == "questionnaire":
            values = [6, 7, 5, 4, 3, 7, 2]
            body = {"data": {**{f"imi_pc_{i}": value for i, value in enumerate(values, 1)}, "manip_check": 2}}
        else:
            body = {"data": VALID_ANSWERS.get(step["type"], {})}
        response = submit(admin, token, step["index"], **body)
        assert response.status_code == 200, response.text
        current = response.json()

    _, blocks = read_csv(admin, "blocks.csv")
    assert len(blocks) == 3
    for row in blocks:
        assert float(row["pre_score"]) == 25
        assert float(row["post_score"]) == 100  # one post-test per block since 16 Dec 2026
        assert float(row["learning_gain"]) == 75
        assert float(row["gap"]) == -40
        assert float(row["perceived_control"]) == pytest.approx(32 / 7, abs=0.001)
        assert int(row["manip_check"]) == 2
