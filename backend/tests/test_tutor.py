"""Tutor panel rules (SPEC §6), through the API.

Block 1's mode is the first version of the order: A -> answer_first, C -> system, E -> learner.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Barrier

import pytest

from backend import sessions
from backend.content import get_problems
from backend.models import Event
from backend.tests.api_helpers import go_to_step, new_participant, query, state, submit, url

EMPTY = ["", "", "", ""]


def first_training_problem(client, engine, order_letter):
    token = new_participant(engine, order_letter=order_letter).token
    current = go_to_step(client, token, "training")
    return token, current, current["step"]["index"]


def ask(client, token, step_index, level):
    return client.post(url(token, "help"), json={"step_index": step_index, "level": level, "ts_client": 42})


def shown_levels(response):
    assert response.status_code == 200, response.text
    return [hint["level"] for hint in response.json()["revealed"]]


# --- the rules ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mode, already_shown, level, allowed",
    [
        ("answer_first", [], 4, True),
        ("answer_first", [], 1, False),
        ("system", [], 1, True),
        ("system", [], 2, False),
        ("system", [1, 2], 3, True),
        ("system", [1, 2], 4, False),
        ("learner", [], 3, True),
        ("learner", [3], 1, True),
        ("learner", [], 4, True),
        ("learner", [], 5, False),
    ],
)
def test_level_allowed(mode, already_shown, level, allowed):
    assert sessions.level_allowed(mode, level, already_shown) is allowed


def test_answer_first_reveals_only_level_four_and_can_be_skipped(client, engine):
    token, current, i = first_training_problem(client, engine, "A")
    assert current["tutor"] == {"mode": "answer_first", "revealed": [],
                                "cooldown": {"available_at_ms": None, "remaining_ms": 0}}
    assert client.post(url(token, "chat"), json={"step_index": i, "message": "Hello"}).status_code == 405
    for level in (1, 2, 3):
        assert ask(client, token, i, level).status_code == 409
    assert query(engine, Event, type="help_requested") == []
    reply = ask(client, token, i, 4)
    assert shown_levels(reply) == [4]
    assert reply.json()["cooldown"] == current["tutor"]["cooldown"]
    assert reply.json()["revealed"][0]["text"] == get_problems()[current["problem"]["id"]].hints["4"]
    assert reply.json()["revealed"] == state(client, token)["tutor"]["revealed"]
    assert shown_levels(ask(client, token, i, 4)) == [4]
    next_problem = submit(client, token, i, answers=EMPTY).json()
    assert next_problem["tutor"]["revealed"] == []
    assert submit(client, token, i + 1, answers=EMPTY).status_code == 200
    assert [event.payload for event in query(engine, Event, type="help_requested")] == [
        {"mode": "answer_first", "level_shown": 4, "answers": EMPTY},
    ]


def test_system_reveals_the_levels_in_order(client, engine, clock):
    token, current, i = first_training_problem(client, engine, "C")
    assert current["tutor"]["mode"] == "system"

    assert ask(client, token, i, 2).status_code == 409  # no skipping
    assert shown_levels(ask(client, token, i, 1)) == [1]
    clock.advance(30)
    assert shown_levels(ask(client, token, i, 2)) == [1, 2]
    assert ask(client, token, i, 4).status_code == 409
    clock.advance(30)
    assert shown_levels(ask(client, token, i, 3)) == [1, 2, 3]
    clock.advance(30)
    assert shown_levels(ask(client, token, i, 4)) == [1, 2, 3, 4]
    assert state(client, token)["tutor"]["cooldown"] == {"available_at_ms": None, "remaining_ms": 0}

    payloads = [event.payload for event in query(engine, Event, type="help_requested")]
    assert payloads == [{"mode": "system", "level_shown": level, "answers": EMPTY} for level in (1, 2, 3, 4)]


def test_learner_opens_any_level_in_any_order(client, engine, clock):
    token, current, i = first_training_problem(client, engine, "E")
    assert current["tutor"]["mode"] == "learner"
    assert shown_levels(ask(client, token, i, 3)) == [3]
    clock.advance(30)
    assert shown_levels(ask(client, token, i, 1)) == [1, 3]  # always listed in level order
    clock.advance(30)
    assert shown_levels(ask(client, token, i, 4)) == [1, 3, 4]


def test_asking_again_for_an_open_level_is_logged_once(client, engine):
    token, _, i = first_training_problem(client, engine, "E")
    assert shown_levels(ask(client, token, i, 2)) == [2]
    assert shown_levels(ask(client, token, i, 2)) == [2]  # retry or double click
    assert len(query(engine, Event, type="help_requested")) == 1


def test_help_event_has_block_problem_and_client_time(client, engine):
    token, current, i = first_training_problem(client, engine, "E")
    ask(client, token, i, 4)
    event = query(engine, Event, type="help_requested")[0]
    assert (event.step_index, event.block_index, event.problem_id, event.ts_client) == (i, 1, current["problem"]["id"], 42)


@pytest.mark.parametrize("level", [0, 5])
def test_invalid_level_is_rejected(client, engine, level):
    token, _, i = first_training_problem(client, engine, "E")
    assert ask(client, token, i, level).status_code == 422


# --- state, refresh, reset -----------------------------------------------------------------------


def test_open_hints_survive_a_refresh(client, engine, clock):
    token, current, i = first_training_problem(client, engine, "C")
    assert shown_levels(ask(client, token, i, 1)) == [1]
    clock.advance(30)
    assert shown_levels(ask(client, token, i, 2)) == [1, 2]
    problem = get_problems()[current["problem"]["id"]]
    assert state(client, token)["tutor"]["revealed"] == [
        {"level": 1, "text": problem.hints["1"]},
        {"level": 2, "text": problem.hints["2"]},
    ]


def test_hints_are_never_sent_before_they_are_asked_for(client, engine):
    token, current, i = first_training_problem(client, engine, "E")
    problem = get_problems()[current["problem"]["id"]]
    ask(client, token, i, 2)
    everything_sent = str(state(client, token))
    assert problem.hints["2"] in everything_sent
    for level in ("1", "3", "4"):
        assert problem.hints[level] not in everything_sent


def test_hints_reset_for_the_next_problem(client, engine):
    token, _, i = first_training_problem(client, engine, "C")
    ask(client, token, i, 1)
    second = submit(client, token, i, answers=EMPTY).json()
    j = second["step"]["index"]
    assert second["step"]["type"] == "training"
    assert second["tutor"] == {"mode": "system", "revealed": [],
                               "cooldown": {"available_at_ms": None, "remaining_ms": 0}}
    assert ask(client, token, j, 2).status_code == 409  # starts again at level 1
    assert shown_levels(ask(client, token, j, 1)) == [1]


def test_each_block_uses_its_own_mode(client, engine):
    token = new_participant(engine, order_letter="B").token  # answer_first, learner, system
    panels = []
    for block in (1, 2, 3):
        current = go_to_step(client, token, "training", block)
        panels.append(current["tutor"]["mode"])
    assert panels == ["answer_first", "learner", "system"]


def test_no_tutor_outside_training(client, engine):
    token = new_participant(engine).token
    for step_type in ("tutorial", "pre_test", "post_test"):
        current = go_to_step(client, token, step_type)
        assert current["tutor"] is None
        assert ask(client, token, current["step"]["index"], 4).status_code == 409


def test_help_for_a_finished_problem_is_refused(client, engine):
    token, _, i = first_training_problem(client, engine, "E")
    submit(client, token, i, answers=EMPTY)
    assert ask(client, token, i, 1).status_code == 409


def test_training_deadline_closes_help_without_waiting_for_a_refresh(client, engine, clock):
    token, current, i = first_training_problem(client, engine, "C")
    assert current["remaining_ms"] == 240_000
    clock.advance(240)
    assert ask(client, token, i, 1).status_code == 409
    assert query(engine, Event, type="help_requested") == []
    assert state(client, token)["step"]["index"] == i + 1


def test_cooldown_uses_persisted_server_time(client, engine, clock):
    first, next_level = 1, 2
    token, _, i = first_training_problem(client, engine, "C")
    started = clock.now
    assert shown_levels(ask(client, token, i, first)) == [first]
    clock.advance(29)
    assert shown_levels(ask(client, token, i, first)) == [first]
    clock.now += 999
    expected = {"available_at_ms": started + 30_000, "remaining_ms": 1}
    assert state(client, token)["tutor"]["cooldown"] == expected

    forged_time = {"step_index": i, "level": next_level, "ts_client": clock.now + 600_000}
    blocked = client.post(url(token, "help"), json=forged_time)
    assert blocked.status_code == 429
    assert blocked.json() == {"code": "hint_cooldown", **state(client, token)["tutor"]}
    assert len(query(engine, Event, type="help_requested")) == 1
    clock.now += 1
    assert shown_levels(client.post(url(token, "help"), json=forged_time)) == sorted([first, next_level])
    assert [event.ts_server for event in query(engine, Event, type="help_requested")] == [started, started + 30_000]


def test_competing_revelations_share_the_database_lock(client, engine, clock, monkeypatch):
    token, _, i = first_training_problem(client, engine, "C")
    assert shown_levels(ask(client, token, i, 1)) == [1]
    clock.advance(30)
    # Simulate separate workers that share SQLite but have no shared Python lock.
    monkeypatch.setattr(sessions, "session_lock", lambda _token: nullcontext())
    gate = Barrier(2)

    def request(level):
        gate.wait(timeout=5)
        return ask(client, token, i, level)

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(request, [2, 2]))
    assert all(shown_levels(response) == [1, 2] for response in responses)
    reveals = query(engine, Event, type="help_requested")
    assert len(reveals) == 2 and reveals[1].ts_server == reveals[0].ts_server + 30_000
    clock.advance(1)
    with ThreadPoolExecutor(2) as pool:
        retries = list(pool.map(request, [3, 3]))
    assert sorted(response.status_code for response in retries) == [429, 429]
    assert len(query(engine, Event, type="help_requested")) == 2


def test_learner_can_request_any_level_at_any_time(client, engine, clock):
    token, _, i = first_training_problem(client, engine, "E")
    for level, shown in [(3, [3]), (1, [1, 3]), (4, [1, 3, 4]), (2, [1, 2, 3, 4])]:
        response = ask(client, token, i, level)
        assert response.status_code == 200
        assert shown_levels(response) == shown
        assert response.json()["cooldown"] == {"available_at_ms": None, "remaining_ms": 0}
    assert len({event.ts_server for event in query(engine, Event, type="help_requested")}) == 1


def test_exercise_expires_during_a_hint_cooldown(client, engine, clock):
    token, _, i = first_training_problem(client, engine, "C")
    clock.advance(230)
    assert shown_levels(ask(client, token, i, 1)) == [1]
    clock.advance(9)
    assert ask(client, token, i, 2).status_code == 429
    assert state(client, token)["remaining_ms"] == 1_000
    clock.advance(1)
    assert ask(client, token, i, 2).status_code == 409
    assert len(query(engine, Event, type="help_requested")) == 1
    next_step = state(client, token)
    assert next_step["step"]["index"] == i + 1
    assert shown_levels(ask(client, token, i + 1, 1)) == [1]
