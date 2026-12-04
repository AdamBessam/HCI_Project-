"""Screenshot and copy protection (SPEC §4.1): the browser's events, the blocks.csv columns and the counters on the
experimenter page. The blocking itself (copy, paste, overlay, PrintScreen, full screen) happens in the browser: see
the end-to-end test. The column definitions are tested on a hand-made session in test_metrics.py."""

import pytest

from backend.models import Event
from backend.tests.api_helpers import go_to_step, query, state, url

PIN = "test-pin"  # set in conftest.py
PROTECTION_EVENTS = ["copy_attempt", "paste_blocked", "focus_lost", "focus_back", "screenshot_key", "fullscreen_exit"]


@pytest.fixture
def admin(client):
    assert client.post("/api/admin/login", json={"pin": PIN}).status_code == 200
    return client


def start_session(admin) -> str:
    response = admin.post("/api/admin/sessions", json={})
    assert response.status_code == 200, response.text
    assert response.json()["integrity"] is None  # not computed for a session that has just been created
    return response.json()["url"].removeprefix("/s/")


def send(client, token, step_index, *events):
    """Events as the browser sends them: (type, payload) pairs, all on `step_index`."""
    body = {"events": [{"type": kind, "step_index": step_index, "ts_client": 1, "payload": payload} for kind, payload in events]}
    response = client.post(url(token, "events"), json=body)
    assert response.status_code == 200, response.text
    return response.json()["stored"]


def test_the_browser_can_log_the_protection_events(admin, engine):
    token = start_session(admin)
    current = go_to_step(admin, token, "training", block_index=1)
    step = current["step"]["index"]
    assert send(admin, token, step, *[(kind, {"n": 1}) for kind in PROTECTION_EVENTS]) == 6
    stored = [e for e in query(engine, Event) if e.type in PROTECTION_EVENTS]
    assert [e.type for e in stored] == PROTECTION_EVENTS
    assert all((e.step_index, e.block_index, e.payload) == (step, 1, {"n": 1}) for e in stored)


def test_visibility_changed_is_replaced_by_focus_lost_and_focus_back(admin, engine):
    token = start_session(admin)
    state(admin, token)
    assert send(admin, token, 0, ("visibility_changed", {"hidden": True})) == 0
    assert query(engine, Event, type="visibility_changed") == []


def test_the_state_has_the_participant_code_for_the_watermark(admin):
    token = start_session(admin)
    assert state(admin, token)["participant_code"] == "P01"


def test_the_experimenter_page_counts_and_flags(admin):
    token = start_session(admin)
    training = go_to_step(admin, token, "training", block_index=1)["step"]["index"]
    send(
        admin, token, training,
        ("focus_lost", {"reason": "blur"}), ("focus_back", {"away_ms": 3000}),
        ("paste_blocked", {"index": 0, "action": "paste"}), ("copy_attempt", {"action": "copy", "area": "problem"}),
    )
    [row] = admin.get("/api/admin/sessions").json()
    assert row["integrity"] == {
        "focus_lost_count": 1, "time_away_s": 3.0, "screenshot_key_count": 0, "paste_blocked_count": 1,
        "fullscreen_exit_count": 0, "longest_post_away_s": 0.0, "away_limit_s": 20.0, "away_warning": False,
    }

    # 21 s away during a post-test problem: above INTEGRITY_AWAY_LIMIT_S (20 s x TIME_SCALE 1.0)
    post = go_to_step(admin, token, "post_test", block_index=1)["step"]["index"]
    send(admin, token, post, ("focus_lost", {"reason": "hidden"}), ("focus_back", {"away_ms": 21_000}),
         ("screenshot_key", {}), ("fullscreen_exit", {}))
    detail = admin.get("/api/admin/sessions/P01").json()
    assert detail["integrity"] == {
        "focus_lost_count": 2, "time_away_s": 24.0, "screenshot_key_count": 1, "paste_blocked_count": 1,
        "fullscreen_exit_count": 1, "longest_post_away_s": 21.0, "away_limit_s": 20.0, "away_warning": True,
    }
    assert admin.get("/api/admin/sessions").json()[0]["integrity"]["away_warning"] is True
    block_1 = detail["block_metrics"][0]
    assert (block_1["focus_lost_count_train"], block_1["time_away_s_train"]) == (1, 3.0)
    assert (block_1["focus_lost_count_post"], block_1["time_away_s_post"]) == (1, 21.0)
    assert (block_1["screenshot_key_count"], block_1["paste_blocked_count"], block_1["fullscreen_exit_count"]) == (1, 1, 1)


def test_the_new_columns_are_in_blocks_csv(admin):
    token = start_session(admin)
    post = go_to_step(admin, token, "post_test", block_index=2)["step"]["index"]
    send(admin, token, post, ("focus_lost", {"reason": "blur"}), ("focus_back", {"away_ms": 1250}))
    lines = admin.get("/api/admin/export/blocks.csv").text.splitlines()
    header = lines[0].split(",")
    block_2 = dict(zip(header, lines[2].split(",")))
    assert (block_2["focus_lost_count_post"], block_2["time_away_s_post"], block_2["focus_lost_count_train"]) == ("1", "1.25", "0")
