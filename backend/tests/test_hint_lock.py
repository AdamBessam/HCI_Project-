"""System-controlled tutor: try each hint before the next one (SPEC §6.1.1), through the API.

Order C starts with a system block, order E with a learner block. The `clock` fixture is the server clock
(it only moves with clock.advance); HINT_UNLOCK_SECONDS is 30 and HINT_UNLOCK_REQUIRES_RUN is true (conftest).
"""

import pytest
from sqlmodel import Session

from backend import config, sessions
from backend.content import get_problems
from backend.metrics import all_block_rows
from backend.models import Event
from backend.plan import TIME_LIMITS
from backend.tests.api_helpers import go_to_step, query, state, submit, url

EMPTY = ["", "", "", ""]
TRIED = ["x", "", "", ""]  # one blank changed (enough when no Run is needed)


def training_problem(client, engine, order_letter="C", time_scale=1.0):
    """The first training problem of a new participant: (token, step index, problem)."""
    with Session(engine) as db:
        participant = sessions.create_participant(db, order_letter=order_letter, time_scale=time_scale)
        db.commit()
        token = participant.token
    current = go_to_step(client, token, "training")
    return token, current["step"]["index"], get_problems()[current["problem"]["id"]]


def ask(client, token, step_index, level, answers=EMPTY):
    return client.post(url(token, "help"), json={"step_index": step_index, "level": level, "answers": answers})


def run(client, token, step_index, answers):
    response = client.post(url(token, "run"), json={"step_index": step_index, "answers": answers})
    assert response.status_code == 200, response.text
    return response.json()


def payloads(engine, event_type):
    return [event.payload for event in query(engine, Event, type=event_type)]


# --- the lock -------------------------------------------------------------------------------------------


def test_first_hint_at_once_then_the_button_is_locked(client, engine):
    token, i, _ = training_problem(client, engine)
    assert state(client, token)["tutor"]["lock"] is None  # nothing shown yet: the first hint is available

    response = ask(client, token, i, 1)
    assert response.status_code == 200
    assert response.json()["lock"] == {
        "level": 1, "remaining_ms": 30_000, "total_ms": 30_000, "requires_run": True, "answers": EMPTY,
    }
    assert payloads(engine, "hint_locked") == [{"level": 1, "unlock_after_s": 30.0}]


def test_a_request_before_the_unlock_is_refused_and_logged(client, engine, clock):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    clock.advance(10)

    response = ask(client, token, i, 2)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "HINT_LOCKED"
    assert (detail["lock"]["level"], detail["lock"]["remaining_ms"]) == (1, 20_000)  # the browser shows this countdown
    assert payloads(engine, "help_request_blocked") == [{"level": 2, "locked_level": 1, "seconds_since_shown": 10.0}]
    assert [p["level_shown"] for p in payloads(engine, "help_requested")] == [1]  # level 2 was not shown


def test_asking_again_for_the_shown_level_is_not_a_blocked_request(client, engine):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    assert ask(client, token, i, 1).status_code == 200  # a retry or double click: nothing changes
    assert payloads(engine, "help_request_blocked") == []


def test_unlock_by_attempt_changed_blanks_and_run(client, engine, clock):
    token, i, problem = training_problem(client, engine)
    ask(client, token, i, 1)
    clock.advance(12)

    assert run(client, token, i, problem.reference_blanks)["hint_lock"] is None  # the Run says: unlocked
    assert payloads(engine, "hint_unlocked") == [{"level": 1, "reason": "attempt", "seconds_since_shown": 12.0}]
    assert state(client, token)["tutor"]["lock"] is None
    assert ask(client, token, i, 2, problem.reference_blanks).status_code == 200


def test_a_run_without_any_change_does_not_unlock(client, engine):
    token, i, _ = training_problem(client, engine)
    answers = ["a", "b", "c", "d"]
    ask(client, token, i, 1, answers)
    assert run(client, token, i, answers)["hint_lock"]["level"] == 1  # same blanks as when the hint was shown
    assert ask(client, token, i, 2, answers).status_code == 409


def test_a_run_with_an_empty_blank_is_not_an_attempt(client, engine):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    assert run(client, token, i, TRIED)["hint_lock"]["level"] == 1  # "Fill in all 4 blanks": nothing ran
    assert payloads(engine, "hint_unlocked") == []


def test_changing_a_blank_without_run_is_not_enough_by_default(client, engine):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    assert ask(client, token, i, 2, TRIED).status_code == 409


def test_without_requires_run_changing_a_blank_is_enough(client, engine, clock, monkeypatch):
    monkeypatch.setattr(config, "HINT_UNLOCK_REQUIRES_RUN", False)
    token, i, _ = training_problem(client, engine)
    assert ask(client, token, i, 1).json()["lock"]["requires_run"] is False  # the browser uses the other helper text
    clock.advance(5)
    assert ask(client, token, i, 2, EMPTY).status_code == 409  # nothing changed yet
    assert ask(client, token, i, 2, TRIED).status_code == 200
    assert payloads(engine, "hint_unlocked") == [{"level": 1, "reason": "attempt", "seconds_since_shown": 5.0}]


def test_unlock_by_timer(client, engine, clock):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    clock.advance(29.9)
    assert ask(client, token, i, 2).status_code == 409
    clock.advance(0.1)
    assert state(client, token)["tutor"]["lock"] is None  # the countdown is over
    assert ask(client, token, i, 2).status_code == 200
    unlocked = payloads(engine, "hint_unlocked")
    assert unlocked == [{"level": 1, "reason": "timer", "seconds_since_shown": 30.0}]


def test_the_timer_wins_when_it_ran_out_before_the_attempt(client, engine, clock):
    token, i, problem = training_problem(client, engine)
    ask(client, token, i, 1)
    clock.advance(45)
    run(client, token, i, problem.reference_blanks)
    assert payloads(engine, "hint_unlocked") == [{"level": 1, "reason": "timer", "seconds_since_shown": 30.0}]


def test_a_timer_unlock_is_logged_when_the_problem_ends(client, engine, clock):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    clock.advance(40)
    submit(client, token, i, answers=EMPTY)  # no request after the countdown: logged at the submission
    assert payloads(engine, "hint_unlocked") == [{"level": 1, "reason": "timer", "seconds_since_shown": 30.0}]


def test_a_lock_still_closed_when_the_problem_ends_is_not_logged(client, engine, clock):
    token, i, _ = training_problem(client, engine)
    clock.advance(165)
    ask(client, token, i, 1)  # 15 s before the end: the countdown would end after the deadline
    clock.advance(20)
    submit(client, token, i, answers=EMPTY, reason="timeout")  # 5 s late, within the grace period
    assert payloads(engine, "hint_unlocked") == []


def test_the_lock_is_restored_after_a_refresh(client, engine, clock):
    token, i, problem = training_problem(client, engine)
    ask(client, token, i, 1)
    clock.advance(12)
    assert state(client, token)["tutor"]["lock"] == {
        "level": 1, "remaining_ms": 18_000, "total_ms": 30_000, "requires_run": True, "answers": EMPTY,
    }
    run(client, token, i, problem.reference_blanks)
    assert state(client, token)["tutor"]["lock"] is None


def test_no_lock_after_the_full_solution(client, engine, clock):
    token, i, _ = training_problem(client, engine)
    for level in (1, 2, 3, 4):
        assert ask(client, token, i, level).status_code == 200
        clock.advance(30)
    assert state(client, token)["tutor"]["lock"] is None
    assert [p["level"] for p in payloads(engine, "hint_locked")] == [1, 2, 3]


@pytest.mark.parametrize("time_scale", [1.0, 0.1])
def test_level_4_is_always_reachable_within_the_time_limit(client, engine, clock, time_scale):
    assert 3 * config.HINT_UNLOCK_SECONDS < TIME_LIMITS["training"]  # worst case: 3 x 30 s = 90 s < 180 s
    token, i, _ = training_problem(client, engine, time_scale=time_scale)
    delay = config.HINT_UNLOCK_SECONDS * time_scale  # the delay follows TIME_SCALE, like the problem's timer
    for level in (1, 2, 3, 4):  # never tries anything: only the timer opens the locks
        assert ask(client, token, i, level).status_code == 200
        if level < 4:
            clock.advance(delay)
    remaining_ms = state(client, token)["remaining_ms"]
    assert remaining_ms == round((TIME_LIMITS["training"] - 3 * config.HINT_UNLOCK_SECONDS) * time_scale * 1000)
    assert remaining_ms > 0  # the full solution came with time left on the problem


def test_the_lock_resets_for_the_next_problem(client, engine):
    token, i, _ = training_problem(client, engine)
    ask(client, token, i, 1)
    second = submit(client, token, i, answers=EMPTY).json()
    j = second["step"]["index"]
    assert second["tutor"]["lock"] is None
    assert ask(client, token, j, 1).status_code == 200  # the first hint of a new problem is available at once


def test_learner_and_answer_first_never_lock(client, engine):
    token, i, _ = training_problem(client, engine, order_letter="E")  # learner
    for level in (4, 1, 3, 2):  # any order, no waiting
        response = ask(client, token, i, level)
        assert response.status_code == 200 and response.json()["lock"] is None
    assert payloads(engine, "hint_locked") == [] and payloads(engine, "help_request_blocked") == []

    token, i, _ = training_problem(client, engine, order_letter="A")  # answer_first: the chat, no hints at all
    assert state(client, token)["tutor"] is None
    assert run(client, token, i, ["a", "b", "c", "d"])["hint_lock"] is None


def test_help_requested_stores_the_blanks(client, engine):
    token, i, _ = training_problem(client, engine, order_letter="E")
    ask(client, token, i, 1, TRIED)
    client.post(url(token, "events"), json={"events": [
        {"type": "blank_changed", "step_index": i, "payload": {"index": 1, "value": "y"}},
    ]})
    client.post(url(token, "help"), json={"step_index": i, "level": 2})  # no blanks sent: the last saved draft
    assert [p["answers"] for p in payloads(engine, "help_requested")] == [TRIED, ["", "y", "", ""]]


# --- metrics ---------------------------------------------------------------------------------------------


def test_unlocks_and_time_between_hints_in_blocks_csv(client, engine, clock):
    token, i, problem = training_problem(client, engine)  # order C: block 1 is system
    ask(client, token, i, 1)
    clock.advance(10)
    run(client, token, i, problem.reference_blanks)  # attempt
    ask(client, token, i, 2, problem.reference_blanks)  # 10 s after level 1
    clock.advance(30)
    ask(client, token, i, 3, problem.reference_blanks)  # timer, 30 s after level 2
    clock.advance(30)
    submit(client, token, i, answers=problem.reference_blanks)  # level 3's lock opened by the timer too

    with Session(engine) as db:
        system_block = all_block_rows(db)[0]
    assert system_block["version"] == "system"
    assert (system_block["unlock_by_attempt_count"], system_block["unlock_by_timer_count"]) == (1, 2)
    assert system_block["mean_time_between_hints_s"] == 20.0  # (10 + 30) / 2, server clock (no browser time sent)
