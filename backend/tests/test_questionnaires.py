"""Answers to the non-problem screens (SPEC §9): checks in questionnaires.py and through the API."""

import pytest

from backend import config
from backend.models import Event, StepResponse
from backend.questionnaires import InvalidAnswers, check_answers
from backend.tests.api_helpers import VALID_ANSWERS, go_to_step, new_participant, query, state, submit


def with_changes(step_type, **changes):
    """A copy of the valid answers for `step_type`, with some fields changed (None = removed)."""
    data = dict(VALID_ANSWERS[step_type])
    for key, value in changes.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    return data


# --- valid answers ---------------------------------------------------------------------------------


@pytest.mark.parametrize("step_type", ["consent", "background", "prediction", "questionnaire", "debrief"])
def test_valid_answers_are_kept(step_type):
    assert check_answers(step_type, VALID_ANSWERS[step_type]) == VALID_ANSWERS[step_type]


def test_unknown_fields_are_dropped():
    data = with_changes("prediction", name="Alice")
    assert check_answers("prediction", data) == {"predicted": 1}


def test_screens_without_answers_store_nothing():
    assert check_answers("version_intro", {"anything": 1}) == {}
    assert check_answers("guide", {"anything": 1}) == {}
    assert check_answers("break", {}) == {}


def test_years_can_have_decimals_and_comment_is_optional():
    assert check_answers("background", with_changes("background", years_programming=1.5))["years_programming"] == 1.5
    assert check_answers("debrief", {}) == {"comment": ""}
    assert check_answers("debrief", {"comment": "  nice study \n"}) == {"comment": "nice study"}


@pytest.mark.parametrize("predicted", [0, 1, 2])
def test_prediction_is_a_number_of_post_test_problems(predicted):
    assert check_answers("prediction", {"predicted": predicted}) == {"predicted": predicted}


def test_questionnaire_items_come_from_texts_json():
    stored = check_answers("questionnaire", VALID_ANSWERS["questionnaire"])
    assert list(stored) == ["pc_1", "pc_2", "pc_3", "manip_check"]


def test_manipulation_check_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(config, "ASK_MANIP_CHECK", False)
    assert check_answers("questionnaire", {"pc_1": 1, "pc_2": 2, "pc_3": 3}) == {"pc_1": 1, "pc_2": 2, "pc_3": 3}
    with_manip = check_answers("questionnaire", VALID_ANSWERS["questionnaire"])  # a value sent anyway is dropped
    assert "manip_check" not in with_manip


# --- invalid answers -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "step_type, data",
    [
        ("consent", {}),
        ("consent", {"agreed": False}),
        ("consent", {"agreed": "yes"}),
        ("background", with_changes("background", years_programming=None)),
        ("background", with_changes("background", years_programming=-1)),
        ("background", with_changes("background", years_programming=61)),
        ("background", with_changes("background", years_programming="3")),
        ("background", with_changes("background", python_level=0)),
        ("background", with_changes("background", python_level=6)),
        ("background", with_changes("background", python_level=2.5)),
        ("background", with_changes("background", python_level=True)),
        ("background", with_changes("background", know_sliding_window=None)),
        ("background", with_changes("background", know_prefix_sums="expert")),
        ("background", with_changes("background", ai_use="hourly")),
        ("prediction", {}),
        ("prediction", {"predicted": 3}),
        ("prediction", {"predicted": -1}),
        ("prediction", {"predicted": 1.5}),
        ("prediction", {"predicted": "1"}),
        ("prediction", {"predicted": True}),
        ("questionnaire", with_changes("questionnaire", pc_3=None)),
        ("questionnaire", with_changes("questionnaire", pc_2=0)),
        ("questionnaire", with_changes("questionnaire", pc_2=8)),
        ("questionnaire", with_changes("questionnaire", manip_check=None)),
        ("debrief", {"comment": 42}),
        ("debrief", {"comment": "x" * 2001}),
    ],
)
def test_invalid_answers_are_rejected(step_type, data):
    with pytest.raises(InvalidAnswers):
        check_answers(step_type, data)


# --- through the API -------------------------------------------------------------------------------


def test_incomplete_answers_get_422_and_the_step_does_not_change(client, engine):
    token = new_participant(engine).token
    current = go_to_step(client, token, "background")
    response = submit(client, token, current["step"]["index"], data=with_changes("background", ai_use=None))
    assert response.status_code == 422
    assert "ai_use" in response.json()["detail"]
    assert state(client, token)["step"]["type"] == "background"
    assert query(engine, StepResponse, step_type="background") == []


def test_cleaned_answers_are_stored_and_logged(client, engine):
    token = new_participant(engine).token
    current = go_to_step(client, token, "prediction")
    response = submit(client, token, current["step"]["index"], data={"predicted": 2, "extra": "dropped"})
    assert response.status_code == 200

    stored = query(engine, StepResponse, step_type="prediction")[0]
    assert (stored.data, stored.block_index) == ({"predicted": 2}, 1)
    event = query(engine, Event, type="prediction_submitted")[0]
    assert (event.payload, event.block_index) == ({"predicted": 2}, 1)


def test_state_says_whether_to_ask_the_manipulation_check(client, engine, monkeypatch):
    token = new_participant(engine).token
    assert state(client, token)["ask_manip_check"] is True
    monkeypatch.setattr(config, "ASK_MANIP_CHECK", False)
    current = go_to_step(client, token, "questionnaire")
    assert current["ask_manip_check"] is False
    response = submit(client, token, current["step"]["index"], data={"pc_1": 5, "pc_2": 3, "pc_3": 6})
    assert response.status_code == 200
    assert query(engine, StepResponse, step_type="questionnaire")[0].data == {"pc_1": 5, "pc_2": 3, "pc_3": 6}


def test_one_questionnaire_and_one_prediction_per_block(client, engine):
    token = new_participant(engine).token
    go_to_step(client, token, "done")
    for step_type in ("prediction", "questionnaire"):
        blocks = [response.block_index for response in query(engine, StepResponse, step_type=step_type)]
        assert blocks == [1, 2, 3]
    assert len(query(engine, Event, type="questionnaire_submitted")) == 3
    assert query(engine, StepResponse, step_type="background")[0].data == VALID_ANSWERS["background"]
