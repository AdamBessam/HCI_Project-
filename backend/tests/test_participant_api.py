"""Participant flow through the HTTP API, with a fake clock so timers can be tested instantly."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Barrier, Event as ThreadEvent

import pytest

from backend import content, main, runner, sessions
from backend.counterbalance import assign
from backend.models import Attempt, Event, Participant, StepResponse
from backend.tests.api_helpers import START_MS, go_to_step, new_participant, query, state, submit, url


@pytest.fixture
def token(engine, clock):
    return new_participant(engine).token


# --- creating sessions -------------------------------------------------------------------------


def test_participants_get_the_next_number_and_default_assignment(engine, clock):
    first = new_participant(engine)
    second = new_participant(engine)
    assert (first.number, first.code) == (1, "P01")
    assert (second.number, second.code) == (2, "P02")
    assert (second.order_letter, second.rotation) == assign(2)[:2]
    assert second.blocks == [list(block) for block in assign(2)[2]]
    assert first.token != second.token
    assert len(query(engine, Event, type="session_created")) == 2


def test_assignment_can_be_overridden(engine, clock):
    participant = new_participant(engine, order_letter="F", rotation=2)
    assert participant.blocks == [["learner", "prefix_sums"], ["system", "two_pointers"], ["answer_first", "sliding_window"]]
    assert [step["problem_id"] for step in participant.plan[3:6]] == ["ps_pre", None, "ps_train1"]


# --- state -----------------------------------------------------------------------------------


def test_unknown_token_is_404(client):
    assert client.get(url("nope", "state")).status_code == 404
    assert submit(client, "nope", 0).status_code == 404


def test_first_visit_starts_the_session(client, engine, token):
    current = state(client, token)
    assert current["status"] == "in_progress"
    assert current["step"] == {"index": 0, "type": "consent", "block_index": None, "version": None, "time_limit_s": None}
    assert current["total_steps"] == 27
    assert current["remaining_ms"] is None
    assert current["problem"] is None
    participant = query(engine, Participant)[0]
    assert participant.started_at_ms == START_MS
    assert [event.type for event in query(engine, Event)] == ["session_created", "step_started"]


def test_problem_state_never_contains_the_solution(client, token):
    current = go_to_step(client, token, "tutorial")
    assert current["problem"] == {
        "id": "tutorial",
        "kind": "code",
        "title": "Largest value",
        "statement": current["problem"]["statement"],
        "skeleton": current["problem"]["skeleton"],
        "example_call": "largest([7, 3, 9, 2])",
        "example_result": "9",
        "example_note": current["problem"]["example_note"],
    }
    assert "{{0}}" in current["problem"]["skeleton"]
    assert current["draft_answers"] == ["", "", "", ""]
    for secret in ["reference_blanks", "values[i] > best", "tests", "hints"]:
        assert secret not in str(current)


def test_version_is_given_for_block_steps(client, token):
    current = go_to_step(client, token, "version_intro")
    assert current["step"]["version"] == "answer_first"  # P01: order A
    assert current["step"]["block_index"] == 1


# --- submitting ------------------------------------------------------------------------------


def test_submitting_moves_forward_and_stores_the_response(client, engine, token):
    state(client, token)
    response = submit(client, token, 0, data={"agreed": True})
    assert response.status_code == 200
    assert response.json()["step"]["type"] == "background"

    stored = query(engine, StepResponse)[0]
    assert (stored.step_type, stored.data) == ("consent", {"agreed": True})
    assert query(engine, Event, type="consent_given")[0].payload == {"agreed": True}


def test_old_or_repeated_step_is_a_conflict(client, token):
    state(client, token)
    assert submit(client, token, 0, data={"agreed": True}).status_code == 200
    assert submit(client, token, 0, data={"agreed": True}).status_code == 409  # double click
    assert submit(client, token, 5).status_code == 409  # cannot skip ahead


def test_problem_submission_is_scored_and_stored(client, engine, token, clock):
    current = go_to_step(client, token, "tutorial")
    clock.advance(40)
    answers = ["values[0]", "range(1, len(values))", "values[i] > best", "values[i]"]
    response = submit(client, token, current["step"]["index"], answers=answers)
    assert response.json()["step"]["type"] == "pre_test"

    attempt = query(engine, Attempt)[0]
    assert (attempt.problem_id, attempt.role, attempt.block_index) == ("tutorial", "tutorial", None)
    assert attempt.answers == answers
    assert (attempt.score, attempt.step_results) == (100, [True, True, True, True])
    assert attempt.submit_reason == "submit"
    assert attempt.submitted_at_ms - attempt.started_at_ms == 40_000
    assert query(engine, Event, type="problem_submitted")[0].payload == {"answers": answers, "reason": "submit"}


def test_problem_step_needs_four_answers(client, token):
    current = go_to_step(client, token, "tutorial")
    assert submit(client, token, current["step"]["index"]).status_code == 422
    assert submit(client, token, current["step"]["index"], answers=["a", "b"]).status_code == 422


def test_full_session_can_be_completed(client, engine, token):
    current = go_to_step(client, token, "done")
    assert current["status"] == "completed"
    assert current["step"]["index"] == 26
    assert submit(client, token, 26).status_code == 409

    assert len(query(engine, Attempt)) == 13  # tutorial + 3 x (1 pre + 2 train + 1 post)
    assert len(query(engine, StepResponse)) == 13  # consent, background, 3 x 3 block screens, break, debrief
    event_types = [event.type for event in query(engine, Event)]
    for expected in ["break_started", "break_ended", "debrief_submitted", "session_completed"]:
        assert event_types.count(expected) == 1
    assert event_types.count("step_started") == 27
    assert query(engine, Participant)[0].completed_at_ms is not None


# --- timers ----------------------------------------------------------------------------------


def test_timer_resumes_after_a_refresh(client, token, clock):
    current = go_to_step(client, token, "tutorial")
    assert current["remaining_ms"] == 180_000
    clock.advance(30)
    assert state(client, token)["remaining_ms"] == 150_000  # refresh: same step, timer kept running
    clock.advance(200)
    assert state(client, token)["step"]["type"] != "tutorial"  # long gone: forced timeout


def test_training_has_240_seconds(client, token):
    assert go_to_step(client, token, "training")["remaining_ms"] == 240_000


def test_pre_test_submission_and_refresh(client, engine, token, clock, problems):
    current = go_to_step(client, token, "pre_test")
    assert current["problem"]["id"] == "tp_pre"
    assert current["remaining_ms"] == 180_000
    assert current["tutor"] is None
    clock.advance(179.999)
    assert state(client, token)["remaining_ms"] == 1
    answers = problems["tp_pre"].reference_blanks
    response = submit(client, token, current["step"]["index"], answers=answers)
    assert response.json()["step"]["type"] == "version_intro"
    [attempt] = query(engine, Attempt, role="pre")
    assert (attempt.answers, attempt.step_results, attempt.score) == (answers, [True] * 4, 100)
    assert attempt.full_program_passed is True
    assert attempt.needs_review is False
    assert attempt.submit_reason == "submit"


def test_late_submission_scores_only_the_pre_deadline_draft(client, engine, token, clock, problems):
    i = go_to_step(client, token, "pre_test")["step"]["index"]
    answers = problems["tp_pre"].reference_blanks
    clock.advance(179.999)
    events = [{"type": "blank_changed", "step_index": i, "payload": {"index": 0, "value": answers[0]}}]
    assert client.post(url(token, "events"), json={"events": events}).json()["stored"] == 1
    clock.advance(0.001)
    late_event = {"type": "blank_changed", "step_index": i, "ts_client": START_MS, "payload": {"index": 1, "value": answers[1]}}
    assert client.post(url(token, "events"), json={"events": [late_event]}).json()["stored"] == 0
    run = client.post(url(token, "run"), json={"step_index": i, "answers": answers})
    assert run.status_code == 409
    clock.advance(300)
    response = submit(client, token, i, answers=answers)
    assert response.status_code == 200 and response.json()["submit_reason"] == "timeout"
    [attempt] = query(engine, Attempt, role="pre")
    assert attempt.answers == [answers[0], "", "", ""]
    assert attempt.score == 25
    assert attempt.submitted_at_ms - attempt.started_at_ms == 180_000
    retry = submit(client, token, i, answers=answers)
    assert retry.status_code == 200 and retry.json()["submit_reason"] == "timeout"
    assert len(query(engine, Attempt, role="pre")) == 1


def test_server_forces_timeout_at_deadline_when_browser_never_submits(client, engine, token, clock):
    i = go_to_step(client, token, "tutorial")["step"]["index"]
    events = [
        {"type": "blank_changed", "step_index": i, "payload": {"index": 0, "value": "values"}},
        {"type": "blank_changed", "step_index": i, "payload": {"index": 0, "value": "values[0]"}},
        {"type": "blank_changed", "step_index": i, "payload": {"index": 2, "value": "values[i] > best"}},
    ]
    assert client.post(url(token, "events"), json={"events": events}).json()["stored"] == 3
    assert submit(client, token, i, reason="timeout").status_code == 409
    clock.advance(180)
    after = state(client, token)
    assert after["step"]["type"] == "pre_test"
    assert after["remaining_ms"] == 180_000
    [attempt] = query(engine, Attempt)
    assert attempt.answers == ["values[0]", "", "values[i] > best", ""]
    assert attempt.submit_reason == "timeout"
    assert attempt.step_results == [True, False, True, False]
    [accepted] = query(engine, Event, type="problem_submission_pending")
    assert accepted.payload == {"answers": attempt.answers, "reason": "timeout",
                                "submitted_at_ms": START_MS + 180_000}
    assert accepted.ts_server == START_MS + 180_000


def test_break_and_untimed_steps_are_never_forced(client, token, clock):
    go_to_step(client, token, "break")
    clock.advance(10_000)
    assert state(client, token)["step"]["type"] == "break"


# --- events and drafts -----------------------------------------------------------------------


def test_typed_answers_survive_a_refresh(client, token):
    current = go_to_step(client, token, "tutorial")
    step_index = current["step"]["index"]
    events = [{"type": "blank_changed", "step_index": step_index, "ts_client": 123, "payload": {"index": 1, "value": "range(1, len(values))"}}]
    assert client.post(url(token, "events"), json={"events": events}).json() == {"stored": 1}
    assert state(client, token)["draft_answers"] == ["", "range(1, len(values))", "", ""]


def test_events_get_block_and_problem_from_their_step(client, engine, token):
    current = go_to_step(client, token, "training")
    step_index = current["step"]["index"]
    client.post(url(token, "events"), json={"events": [{"type": "problem_shown", "step_index": step_index, "ts_client": 5}]})
    event = query(engine, Event, type="problem_shown")[0]
    assert (event.step_index, event.block_index, event.problem_id, event.ts_client) == (step_index, 1, "tp_train1", 5)


def test_clients_cannot_log_server_events(client, engine, token):
    state(client, token)
    events = [{"type": "problem_submitted", "payload": {}}, {"type": "focus_lost", "step_index": 999, "payload": {"reason": "blur"}}]
    assert client.post(url(token, "events"), json={"events": events}).json() == {"stored": 1}
    assert query(engine, Event, type="problem_submitted") == []
    assert query(engine, Event, type="focus_lost")[0].step_index is None  # invalid index dropped


# --- Run button ------------------------------------------------------------------------------


def test_run_returns_the_output_and_is_logged(client, engine, token):
    current = go_to_step(client, token, "tutorial")
    answers = ["values[0]", "range(1, len(values))", "values[i] > best", "values[i]"]
    response = client.post(url(token, "run"), json={"step_index": current["step"]["index"], "answers": answers})
    assert response.json() == {"output": "Returned: 9", "error": None}
    assert query(engine, Event, type="code_run")[0].payload["output"] == "Returned: 9"


def test_run_only_works_on_the_current_problem(client, token):
    state(client, token)
    response = client.post(url(token, "run"), json={"step_index": 0, "answers": ["a", "b", "c", "d"]})
    assert response.status_code == 409


# --- texts and frontend files ----------------------------------------------------------------


def test_texts_endpoint(client):
    texts = client.get("/api/texts").json()
    assert texts["ui"]["submit_button"]
    assert set(texts["version_intro"]) == {"answer_first", "system", "learner"}


def test_example_display_shows_tuples(client, token):
    training = go_to_step(client, token, "training")["problem"]  # P01, block 1 = two pointers
    assert (training["example_call"], training["example_result"]) == ("pair_with_sum([1, 3, 4, 6, 9], 13)", "(4, 9)")


def test_app_refuses_to_run_with_missing_problems(monkeypatch, problems):
    incomplete = {problem_id: p for problem_id, p in problems.items() if problem_id != "ps_post1"}
    monkeypatch.setattr(content, "load_problems", lambda: incomplete)
    content.get_problems.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="missing ps_post1"):
            content.get_problems()
    finally:
        content.get_problems.cache_clear()


def test_built_frontend_is_served(client, tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path)

    assert client.get("/s/some-token").text == "<html>app</html>"
    assert client.get("/admin").text == "<html>app</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/unknown").status_code == 404


def test_missing_frontend_build_is_explained(client, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "missing")
    response = client.get("/s/some-token")
    assert response.status_code == 404
    assert "make build" in response.text


@pytest.mark.parametrize("failed_batch", [1, 2], ids=["whole_program", "semantic_trace"])
@pytest.mark.parametrize("failure", ["spawn", "partial_result", "invalid_result"])
def test_runner_failure_preserves_the_on_time_submission(client, engine, token, clock, monkeypatch, problems,
                                                        failed_batch, failure):
    i = go_to_step(client, token, "pre_test")["step"]["index"]
    answers = problems["tp_pre"].reference_blanks
    clock.advance(100)

    run_local = runner.run_local
    batches = 0

    def interrupted(request):
        nonlocal batches
        batches += 1
        if batches != failed_batch:
            return run_local(request)
        if failure == "spawn":
            raise OSError("Synthetic launch failure")
        if failure == "partial_result":
            return subprocess.CompletedProcess([], 0, '@@RESULT@@{"calls": [', "")
        calls = [{"ok": False}] * len(json.loads(request)["args_list"])
        return subprocess.CompletedProcess([], 0, "@@RESULT@@" + json.dumps({"error": "", "calls": calls}), "")

    with monkeypatch.context() as outage:
        outage.setattr(runner, "run_local", interrupted)
        response = submit(client, token, i, answers=answers)
        assert response.status_code == 503
        assert query(engine, Attempt, role="pre") == []
        assert query(engine, Event, type="attempt_graded", problem_id="tp_pre") == []
        assert_accepted(engine, i, answers, START_MS + 100_000)
        assert client.post(url(token, "run"), json={"step_index": i, "answers": answers}).status_code == 409
        clock.advance(40)

    assert state(client, token)["step"]["type"] == "version_intro"
    [attempt] = query(engine, Attempt, role="pre")
    assert attempt.answers == answers and attempt.score == 100
    assert attempt.submit_reason == "submit"
    assert attempt.submitted_at_ms - attempt.started_at_ms == 100_000


def assert_accepted(engine, index, answers, received_at):
    [accepted] = query(engine, Event, type="problem_submission_pending", step_index=index)
    assert accepted.payload == {"answers": answers, "reason": "submit", "submitted_at_ms": received_at}
    assert accepted.ts_server == received_at


@pytest.mark.parametrize("fault", ["empty_trace", "missing_site", "wrong_observation_type",
                                  "missing_reference_observation", "unexpected_exception"])
def test_corrupt_grading_preserves_accepted_submission(client, engine, token, clock, monkeypatch, problems, fault):
    # The tutorial keeps a semantic profile (traced grading); the study problems use reference substitution since
    # the pilot amendment of 16 Dec 2026.
    i = go_to_step(client, token, "tutorial")["step"]["index"]
    answers = [f" {answer} " for answer in problems["tutorial"].reference_blanks]
    clock.advance(100)
    received_at = clock.now
    run_local = runner.run_local
    latest = {"type": "blank_changed", "step_index": i, "payload": {"index": 0, "value": "older draft"}}
    assert client.post(url(token, "events"), json={"events": [latest]}).json() == {"stored": 1}

    def corrupt_trace(request):
        process = run_local(request)
        if json.loads(request)["function_name"] != "_trace":
            return process
        lines = process.stdout.splitlines()
        data = json.loads(lines[-1].removeprefix(runner.RESULT_MARKER))
        value = data["calls"][0]["value"]
        if fault == "empty_trace":
            data["calls"][0]["value"] = []
        elif fault == "missing_site":
            value[0][1].pop()
        elif fault == "wrong_observation_type":
            value[0][1][0][0] = ["left", 0]
        else:
            value[0][1][0].clear()
        return subprocess.CompletedProcess(process.args, 0, runner.RESULT_MARKER + json.dumps(data), "")

    def unexpected_failure(problem, submitted):
        assert_accepted(engine, i, answers, received_at)
        submitted[0] = "changed in grader"
        raise IndexError("Synthetic grading bug")

    with monkeypatch.context() as outage:
        if fault == "unexpected_exception":
            outage.setattr(sessions, "score_answers", unexpected_failure)
        else:
            outage.setattr(runner, "run_local", corrupt_trace)
        assert submit(client, token, i, answers=answers).status_code == 503
        assert_accepted(engine, i, answers, received_at)
        assert client.get(url(token, "state")).status_code == 503  # Refresh before the deadline.
        latest["payload"]["value"] = "replacement"
        assert client.post(url(token, "events"), json={"events": [latest]}).json() == {"stored": 0}
        assert submit(client, token, i, answers=[""] * 4).status_code == 503
        clock.advance(21)
        assert client.get(url(token, "state")).status_code == 503  # Refresh after the deadline.
        assert query(engine, Participant)[0].current_step == i
        assert query(engine, Attempt, step_index=i) == []
        assert query(engine, Event, type="attempt_graded", step_index=i) == []
        assert_accepted(engine, i, answers, received_at)

    retry = submit(client, token, i, reason="timeout")
    assert retry.json()["step"]["index"] == i + 1 and retry.json()["submit_reason"] == "submit"
    [attempt] = query(engine, Attempt, step_index=i)
    assert (attempt.answers, attempt.submitted_at_ms, attempt.submit_reason, attempt.score) == (
        answers, received_at, "submit", 100,
    )
    assert len(query(engine, Event, type="attempt_graded", step_index=i)) == 1
    assert_accepted(engine, i, answers, received_at)


def test_pending_submission_survives_restart(client, engine, token, clock, monkeypatch, problems):
    i = go_to_step(client, token, "pre_test")["step"]["index"]
    answers = problems["tp_pre"].reference_blanks
    clock.advance(100)
    received_at = clock.now
    with monkeypatch.context() as outage:
        def unavailable(*args):
            raise runner.RunnerUnavailable("Synthetic startup failure")

        outage.setattr(sessions, "score_answers", unavailable)
        assert submit(client, token, i, answers=answers).status_code == 503
    assert_accepted(engine, i, answers, received_at)
    clock.advance(21)

    # Start a separate server process with the same disposable database and no grading fault.
    code = """
import sys
from fastapi.testclient import TestClient
from backend import main, sessions
token, now = sys.argv[1:]
sessions.now_ms = lambda: int(now)
with TestClient(main.app) as client:
    response = client.get(f"/api/session/{token}/state")
    assert response.status_code == 200, response.text
    print(response.json()["step"]["index"])
"""
    restarted = subprocess.run(
        [sys.executable, "-c", code, token, str(clock.now)],
        env={**os.environ, "DB_PATH": engine.url.database},
        capture_output=True, text=True, timeout=20,
    )
    assert restarted.returncode == 0, restarted.stderr
    assert restarted.stdout.strip() == str(i + 1)
    [attempt] = query(engine, Attempt, step_index=i)
    assert (attempt.answers, attempt.submitted_at_ms, attempt.submit_reason, attempt.score) == (
        answers, received_at, "submit", 100,
    )
    assert_accepted(engine, i, answers, received_at)


def test_receipt_precedes_waiting_for_the_session_lock(client, engine, token, clock, monkeypatch, problems):
    i = go_to_step(client, token, "pre_test")["step"]["index"]
    answers = problems["tp_pre"].reference_blanks
    lock = sessions.session_lock(token)
    waiting = ThreadEvent()
    clock.advance(119)
    received_at = clock.now

    def about_to_wait(_token):
        waiting.set()
        return lock

    monkeypatch.setattr(sessions, "session_lock", about_to_wait)
    with ThreadPoolExecutor(1) as pool:
        with lock:
            request = pool.submit(submit, client, token, i, answers=answers)
            assert waiting.wait(5)
            clock.advance(2)
        assert request.result(timeout=10).json()["submit_reason"] == "submit"
    assert_accepted(engine, i, answers, received_at)
    [attempt] = query(engine, Attempt, step_index=i)
    assert attempt.submitted_at_ms == received_at


def test_concurrent_retries_finalize_once(client, engine, token, clock, monkeypatch, problems):
    i = go_to_step(client, token, "pre_test")["step"]["index"]
    answers = problems["tp_pre"].reference_blanks
    clock.advance(100)
    received_at = clock.now
    score = sessions.score_answers
    first_accepted = ThreadEvent()
    both_grading = Barrier(2)

    def grade(problem, submitted):
        assert_accepted(engine, i, answers, received_at)
        assert submitted == answers
        first_accepted.set()
        both_grading.wait(timeout=10)
        return score(problem, submitted)

    # Two independent worker processes would not share the in-process session lock.
    monkeypatch.setattr(sessions, "session_lock", lambda _token: nullcontext())
    monkeypatch.setattr(sessions, "score_answers", grade)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(submit, client, token, i, answers=answers)
        assert first_accepted.wait(10)
        clock.advance(25)
        second = pool.submit(submit, client, token, i, answers=[""] * 4)
        for request in (first, second):
            response = request.result(timeout=15)
            assert response.status_code == 200
            assert response.json()["step"]["index"] == i + 1 and response.json()["submit_reason"] == "submit"

    duplicate = submit(client, token, i)
    assert duplicate.status_code == 200 and duplicate.json()["submit_reason"] == "submit"
    [attempt] = query(engine, Attempt, step_index=i)
    assert (attempt.answers, attempt.submitted_at_ms, attempt.score) == (answers, received_at, 100)
    assert_accepted(engine, i, answers, received_at)
    [graded] = query(engine, Event, type="attempt_graded", step_index=i)
    assert graded.payload["attempt_id"] == attempt.id
    assert len(query(engine, Event, type="problem_submitted", step_index=i)) == 1
    assert len(query(engine, Event, type="step_started", step_index=i + 1)) == 1
    assert query(engine, Participant)[0].current_step == i + 1


def test_finalization_rolls_back_as_one_transition(client, engine, token, clock, monkeypatch, problems):
    i = go_to_step(client, token, "pre_test")["step"]["index"]
    answers = problems["tp_pre"].reference_blanks
    received_at = clock.now
    advance = sessions.advance

    def abort_after_advance(db, participant):
        advance(db, participant)
        db.flush()
        raise RuntimeError("Synthetic finalization failure")

    with monkeypatch.context() as outage:
        outage.setattr(sessions, "advance", abort_after_advance)
        with pytest.raises(RuntimeError, match="Synthetic finalization failure"):
            submit(client, token, i, answers=answers)
    assert_accepted(engine, i, answers, received_at)
    assert query(engine, Attempt, step_index=i) == []
    assert query(engine, Event, type="attempt_graded", step_index=i) == []
    assert query(engine, Event, type="problem_submitted", step_index=i) == []
    assert query(engine, Event, type="step_started", step_index=i + 1) == []
    assert query(engine, Participant)[0].current_step == i
    assert state(client, token)["step"]["index"] == i + 1
    [attempt] = query(engine, Attempt, step_index=i)
    assert (attempt.answers, attempt.submitted_at_ms, attempt.score) == (answers, received_at, 100)


def test_unversioned_record_keeps_its_instrument_and_cannot_resume(client, engine):
    from sqlmodel import Session

    with Session(engine) as db:
        participant = Participant(
            number=17, code="P17", token="legacy", order_letter="A", rotation=0, blocks=[],
            plan=[{"type": "questionnaire"}], created_at_ms=START_MS,
        )
        db.add(participant)
        db.flush()
        db.add(StepResponse(
            participant_id=participant.id, step_index=0, step_type="questionnaire", block_index=1,
            data={"pc_1": 2, "pc_2": 1, "pc_3": 3},
            started_at_ms=START_MS, submitted_at_ms=START_MS,
        ))
        db.commit()

    assert client.get(url("legacy", "state")).status_code == 409
    [stored] = query(engine, Participant)
    assert stored.protocol_version is None and stored.is_pilot is None
    assert query(engine, StepResponse)[0].data == {"pc_1": 2, "pc_2": 1, "pc_3": 3}
