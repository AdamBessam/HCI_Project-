"""interactive-mcq-v2: lessons, unaided checks, the two tutor conditions, prediction, structured choices and exports.

The banks here are synthetic. The protocol's real banks are not in the repository yet (its topics are being
replaced), so these tests pin the protocol's behaviour, not its content.
"""

import csv
import io
import json

import pytest
from pydantic import ValidationError

from backend import config, provenance
from backend.dual_domain import LessonStep, study_banks, study_copy, study_problems
from backend.tests.api_helpers import state, submit, url

HINT_SECRET = "Fixture hint {level} for {exercise}."


def item(key, visual=None):
    return {"id": key, "prompt": f"Fixture question {key}. Select Alpha.",
            "options": [{"id": letter, "text": label} for letter, label in zip("BACD", ("Beta", "Alpha", "Gamma", "Delta"))],
            "correctOptionId": "A", **({"visual": visual} if visual else {})}


PIXELS = {"kind": "pixels", "rows": ["110010"]}
GEARS = {"kind": "gears", "teeth": [12, 24], "links": ["touch"], "direction": "clockwise", "turns": 2}
SCENES = {"compression": (PIXELS, "encode", "c"), "transmissions": (GEARS, "turn", "w")}


def bank(domain):
    visual, play, target = SCENES[domain]
    return {
        "schemaVersion": 2, "id": domain, "title": f"Fixture {domain}",
        "reference": {"title": "Quick reference", "sections": [{"title": "Rule", "body": "Fixture reference."}]},
        "lesson": [
            {"id": "first", "title": "Look", "text": f"See [[{target}:1|the first part]].", "visual": visual, "play": play},
            {"id": "second", "title": "Still", "text": "A still picture.", "visual": visual},
        ],
        "forms": {form: [item(f"{form}{i}", visual if i == 1 else None) for i in range(1, 9)] for form in ("X", "Y")},
        "training": [
            {"id": f"train{n}", "title": f"Practice {n}", "prompt": "Synthetic exercise.", "visual": visual,
             "questions": [item(f"T{n}Q1"), item(f"T{n}Q2")],
             "hints": [{"level": 1, "title": "Look", "text": HINT_SECRET.format(level=1, exercise=n), "focus": [1]},
                       {"level": 2, "title": "Steps", "text": HINT_SECRET.format(level=2, exercise=n)},
                       {"level": 3, "title": "Example", "text": HINT_SECRET.format(level=3, exercise=n), "visual": visual},
                       {"level": 4, "title": "Solution", "text": HINT_SECRET.format(level=4, exercise=n)}]}
            for n in (1, 2)
        ],
    }


@pytest.fixture
def interactive(tmp_path, monkeypatch):
    banks = tmp_path / "banks"
    banks.mkdir()
    for domain in SCENES:
        (banks / f"{domain}.json").write_text(json.dumps(bank(domain)), encoding="utf-8")
    monkeypatch.setattr(config, "PROTOCOL_VERSION", config.INTERACTIVE_PROTOCOL)
    monkeypatch.setattr(config, "INTERACTIVE", True)
    monkeypatch.setattr(config, "STUDY_CONTENT_DIR", banks)
    monkeypatch.setattr(config, "STUDY_TEXTS_PATH", config.CONTENT_DIR / "interactive-texts.json")
    monkeypatch.setattr(config, "SYNTHETIC_CONTENT", True)
    commit = "1" * 40
    monkeypatch.setattr(provenance, "build_snapshot", lambda: {
        "commit": commit, "checkout_dirty": False, "scoring_sha256": "2" * 64,
        "frontend": {"commit": commit, "checkout_dirty": False, "artifact_sha256": "3" * 64},
    })
    caches = (study_banks, study_problems, study_copy, provenance.mcq_snapshot)
    for func in caches:
        func.cache_clear()
    yield
    for func in caches:
        func.cache_clear()


def new_session(client, **body):
    client.post("/api/admin/login", json={"pin": config.ADMIN_PIN}).raise_for_status()
    created = client.post("/api/admin/sessions", json=body).raise_for_status().json()
    return created["url"].split("/")[-1]


ANSWERS = {
    "consent": {"agreed": True},
    "background": {"prior_exposure": "no", "know_compression": "never_heard", "know_transmissions": "never_heard"},
    "reference_intro": {"ready": True, "lesson_motion": {}},
    "prediction": {"predicted_correct": 5},
    "questionnaire": {**{f"imi_pc_{i}": 4 for i in range(1, 8)}, "manip_check": 4},
}


def advance_to(client, token, step_type, part=None):
    current = state(client, token)
    while current["step"]["type"] != step_type or (part and current["step"]["block_index"] != part):
        assert current["step"]["type"] != "done", f"never reached {step_type}"
        if current["problem"]:
            body = {"answers": [""] * len(current["problem"]["questions"])}
        else:
            body = {"data": ANSWERS.get(current["step"]["type"], {})}
        response = submit(client, token, current["step"]["index"], **body)
        assert response.status_code == 200, response.text
        current = response.json()
    return current


def events(client, token, *batch):
    return client.post(url(token, "events"), json={"events": list(batch)}).raise_for_status().json()["stored"]


def help_request(client, token, step_index, level):
    return client.post(url(token, "help"), json={"step_index": step_index, "level": level})


def test_lesson_links_must_name_a_part_of_the_picture():
    LessonStep.model_validate({"id": "a", "title": "t", "text": "[[w:2|this]] and [[w:1]]", "visual": GEARS})
    LessonStep.model_validate({"id": "a", "title": "t", "text": "[[c:6]], [[r:1]] and [[col:3]]", "visual": PIXELS})
    for text, visual in (("[[w:3|no third wheel]]", GEARS), ("[[c:7]]", PIXELS), ("[[r:2]]", PIXELS),
                         ("[[w:1]] with no picture", None), ("[[p:1,1]]", PIXELS)):
        with pytest.raises(ValidationError, match="does not have"):
            LessonStep.model_validate({"id": "a", "title": "t", "text": text, "visual": visual})


def test_lesson_state_and_motion_record(client, interactive):
    token = new_session(client)
    current = advance_to(client, token, "reference_intro")
    assert [step["id"] for step in current["lesson"]] == ["first", "second"]
    assert all("action" not in step for step in current["lesson"])
    index = current["step"]["index"]
    # Only animated steps can have a motion record, and only with the three known values.
    for motion in ({"second": "played"}, {"first": "watched"}, {"nope": "played"}, ["first"]):
        assert submit(client, token, index, data={"ready": True, "lesson_motion": motion}).status_code == 422
    assert submit(client, token, index, data={"ready": False, "lesson_motion": {}}).status_code == 422
    stored = events(client, token,
                    {"type": "lesson_replay", "step_index": index, "payload": {"step": "first", "context": "lesson"}},
                    {"type": "lesson_replay", "step_index": index, "payload": {"step": "second", "context": "lesson"}},
                    {"type": "lesson_replay", "step_index": index, "payload": {"step": "first", "context": "elsewhere"}},
                    {"type": "lesson_replay", "step_index": index + 5, "payload": {"step": "first", "context": "lesson"}})
    assert stored == 1  # a still step, an unknown context and a future step are dropped
    response = submit(client, token, index, data={"ready": True, "lesson_motion": {"first": "skipped"}})
    assert response.status_code == 200, response.text


def test_checks_never_send_keys_hints_or_a_tutor(client, interactive):
    token = new_session(client)
    current = advance_to(client, token, "pre_test")
    text = json.dumps(current)
    assert current["problem"]["questions"][0]["visual"]["kind"] in {"pixels", "gears"}  # a situation picture
    assert "correctOptionId" not in text and "Fixture hint" not in text
    assert not current.get("tutor")
    assert help_request(client, token, current["step"]["index"], 1).status_code == 409


@pytest.mark.parametrize("order_letter", ["A", "B"])
def test_both_conditions_show_the_same_hints_without_a_cooldown(client, interactive, order_letter):
    token = new_session(client, order_letter=order_letter, rotation=1)
    current = advance_to(client, token, "training")
    index, mode = current["step"]["index"], current["tutor"]["mode"]
    assert current["tutor"]["revealed"] == [] and "Fixture hint" not in json.dumps(current)
    if mode == "system":
        assert help_request(client, token, index, 3).status_code == 409  # in order: level 1 first
        levels = (1, 2, 3, 4)
    else:
        levels = (4, 2)
    for level in levels:  # straight after each other: no cooldown in either condition
        response = help_request(client, token, index, level)
        assert response.status_code == 200, response.text
    revealed = response.json()["revealed"]
    assert sorted(hint["level"] for hint in revealed) == sorted(levels)
    assert {hint["text"] for hint in revealed} == {HINT_SECRET.format(level=level, exercise=1) for level in levels}
    by_level = {hint["level"]: hint for hint in revealed}
    if 3 in by_level:
        assert by_level[3]["visual"] == current["problem"]["visual"]  # the synthetic example reuses the scene
    assert events(client, token, {"type": "hint_revisited", "step_index": index, "payload": {"level": levels[0]}},
                  {"type": "hint_revisited", "step_index": index, "payload": {"level": 1 if mode == "learner" else 9}}) == 1


def test_prediction_is_a_count_out_of_the_final_check(client, interactive):
    token = new_session(client)
    current = advance_to(client, token, "prediction")
    assert current["post_items"] == 8
    index = current["step"]["index"]
    for value in (9, -1, "5", 5.0, True, None):
        assert submit(client, token, index, data={"predicted_correct": value}).status_code == 422
    assert submit(client, token, index, data={"predicted_correct": 0}).status_code == 200


def test_choices_follow_each_part_and_stay_optional(client, interactive):
    token = new_session(client, order_letter="A", rotation=1)
    current = advance_to(client, token, "training", part=1)
    assert help_request(client, token, current["step"]["index"], 1).status_code == 200
    current = advance_to(client, token, "explanations")
    branches = {part["part"]: part["opened"] for part in current["hint_use"]}
    assert branches == {1: True, 2: False}
    index = current["step"]["index"]
    wrong = ({"part1_no_hint_reason": "enough"}, {"part2_hint_reason": "stuck"}, {"part1_hint_reason": "bored"},
             {"interface_preference": "both"}, {"comment": "x" * 501})
    for data in wrong:
        assert submit(client, token, index, data=data).status_code == 422, data
    response = submit(client, token, index, data={"part1_hint_reason": "stuck", "comment": "  fine  "})
    assert response.status_code == 200, response.text


def test_full_session_exports_the_prediction_per_part(client, interactive):
    token = new_session(client)
    current = advance_to(client, token, "done")
    assert current["step"]["type"] == "done"
    blocks = list(csv.DictReader(io.StringIO(client.get("/api/admin/export/blocks.csv").raise_for_status().text)))
    mine = [row for row in blocks if row["protocol_version"] == config.INTERACTIVE_PROTOCOL]
    assert len(mine) == 2
    assert {(row["predicted_correct"], float(row["predicted"])) for row in mine} == {("5", 62.5)}
    assert {row["subtopic"] for row in mine} == set(SCENES)
    assert {row["measurement_version"] for row in mine} == {"interactive-block-metrics-v2"}
