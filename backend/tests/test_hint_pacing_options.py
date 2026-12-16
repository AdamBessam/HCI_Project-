"""Decision R01: which progressive tutors wait 30 s between two hint reveals (HINT_COOLDOWN_CONDITIONS)."""

import pytest

from backend.models import Participant
from backend.tests.api_helpers import go_to_step, query, url

SYSTEM_FIRST, LEARNER_FIRST = "C", "E"  # counterbalance orders whose block 1 is system / learner


def reveal(client, token, step_index, level):
    return client.post(url(token, "help"), json={"step_index": step_index, "level": level})


def start_training(client, order):
    client.post("/api/admin/login", json={"pin": "test-pin"})
    token = client.post("/api/admin/sessions", json={"order_letter": order}).json()["url"].split("/")[-1]
    return token, go_to_step(client, token, "training")["step"]["index"]


@pytest.mark.parametrize("conditions, system_waits, learner_waits", [
    (("system",), True, False),            # current build (13 Dec amendment)
    (("system", "learner"), True, True),   # option (b): equal pacing
    ((), False, False),                    # option (a): no wait, as in the paper
])
def test_each_pacing_option(client, clock, monkeypatch, conditions, system_waits, learner_waits):
    monkeypatch.setattr("backend.provenance.HINT_COOLDOWN_CONDITIONS", conditions)
    for order, first, second, waits in [(SYSTEM_FIRST, 1, 2, system_waits), (LEARNER_FIRST, 3, 1, learner_waits)]:
        token, step = start_training(client, order)
        assert reveal(client, token, step, first).status_code == 200
        second_try = reveal(client, token, step, second)
        if waits:
            assert second_try.status_code == 429 and second_try.json()["code"] == "hint_cooldown"
            clock.now += 30_000
            assert reveal(client, token, step, second).status_code == 200
        else:
            assert second_try.status_code == 200


def test_policy_is_recorded_in_the_session_provenance(client, engine, monkeypatch):
    monkeypatch.setattr("backend.provenance.HINT_COOLDOWN_CONDITIONS", ())
    start_training(client, SYSTEM_FIRST)
    (participant,) = query(engine, Participant)
    assert participant.provenance["runtime"]["hint_cooldown"]["conditions"] == []


def test_a_shorter_interval_is_enforced(client, clock, monkeypatch):
    """HINT_COOLDOWN_SECONDS=20: the second reveal waits 20 s, not 30 s."""
    monkeypatch.setattr("backend.provenance.HINT_COOLDOWN_MS", 20_000)
    token, step = start_training(client, SYSTEM_FIRST)
    assert reveal(client, token, step, 1).status_code == 200
    clock.now += 19_999
    assert reveal(client, token, step, 2).status_code == 429
    clock.now += 1
    assert reveal(client, token, step, 2).status_code == 200


@pytest.mark.parametrize("value, ok", [("30", True), ("5", True), ("60", True), ("4", False), ("61", False),
                                       ("20.5", False), ("abc", False)])
def test_interval_setting_is_checked_at_start(value, ok):
    import subprocess
    import sys
    from pathlib import Path
    env = {**__import__("os").environ, "HINT_COOLDOWN_SECONDS": value}
    done = subprocess.run([sys.executable, "-c", "from backend import config; print(config.HINT_COOLDOWN_SECONDS)"],
                          cwd=Path(__file__).resolve().parents[2], env=env, capture_output=True, text=True)
    assert (done.returncode == 0) is ok
    if ok:
        assert done.stdout.strip() == value
