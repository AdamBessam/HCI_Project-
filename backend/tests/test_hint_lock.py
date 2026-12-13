"""The system-controlled cooldown uses elapsed time; both progressive modes read the same stored hints."""

import pytest

from backend.counterbalance import ORDERS
from backend.models import Event
from backend.tests.api_helpers import go_to_step, new_participant, query, state, url


@pytest.mark.parametrize("time_scale", [0.1, 1.0, 2.0])
def test_system_reaches_level_four_with_only_the_scaled_interval(client, engine, clock, time_scale, monkeypatch):
    monkeypatch.setattr("backend.config.TIME_SCALE", time_scale)
    assert ORDERS["C"][0] == "system"
    client.post("/api/admin/login", json={"pin": "test-pin"})
    token = client.post("/api/admin/sessions", json={"order_letter": "C"}).json()["url"].split("/")[-1]
    step = go_to_step(client, token, "training")["step"]
    interval = round(30_000 * time_scale)
    for level in range(1, 5):
        body = {"step_index": step["index"], "level": level, "answers": ["raw", str(level), "", ""]}
        if level > 1:
            clock.now += interval - 1
            blocked = client.post(url(token, "help"), json=body)
            assert blocked.status_code == 429 and blocked.json()["cooldown"]["remaining_ms"] == 1
            clock.now += 1
        response = client.post(url(token, "help"), json=body)
        assert response.status_code == 200
        assert [hint["level"] for hint in response.json()["revealed"]] == list(range(1, level + 1))
        assert response.json() == state(client, token)["tutor"]
    helps = query(engine, Event, type="help_requested")
    assert [event.payload["answers"] for event in helps] == [["raw", str(i), "", ""] for i in range(1, 5)]
    assert [event.ts_server - helps[0].ts_server for event in helps] == [i * interval for i in range(4)]
    assert {event.type for event in query(engine, Event)}.isdisjoint(
        {"hint_locked", "hint_unlocked", "help_request_blocked", "code_run"}
    )


def test_progressive_modes_use_exactly_the_same_stored_hints(client, engine, clock):
    results = []
    for order, levels in [("C", [1, 2, 3, 4]), ("E", [4, 2, 1, 3])]:
        participant = new_participant(engine, order_letter=order, rotation=0)
        step = go_to_step(client, participant.token, "training")["step"]
        for level in levels:
            response = client.post(url(participant.token, "help"), json={"step_index": step["index"], "level": level})
            assert response.status_code == 200
            clock.advance(30)
        results.append(response.json()["revealed"])
    assert results[0] == results[1]
