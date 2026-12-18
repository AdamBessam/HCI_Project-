"""visual-mcq-v3: schemaVersion 3 image and terrain banks, asset serving, provenance digests, and rules-only reference."""

import base64
import csv
import io
import json
import os
import re
import subprocess
import sys

import pytest
from pydantic import ValidationError

from backend import config, provenance
from backend.dual_domain import study_banks, study_copy, study_problems
from backend.scenes import Domain3, LessonStep3, check_bank_assets
from backend.tests.api_helpers import state, submit, url

# Valid 1x1 grey PNG for self-contained asset tests
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)

HINT_TEXT = "Visual hint level {level} for {domain} exercise {exercise}."


def sample_terrain(view="map", **extra):
    return {
        "kind": "terrain",
        "size": [3000, 2000],
        "interval": 50,
        "features": [
            {"type": "plane", "z": 180, "gx": 0.02, "gy": 0.0},
            {"type": "hill", "at": [1500, 1000], "h": 340, "r": [600, 420, 500, 500]},
            {"type": "basin", "at": [2500, 1600], "h": 70, "r": 240},
        ],
        "lakes": [{"id": "A", "name": "Lake A", "depth": 25, "at": [2500, 1600]}],
        "view": view,
        **extra,
    }


def make_image_bank():
    patch = {"kind": "image", "values": [40, 45, 50, 45, 240, 45, 50, 45, 40]}
    items_x = [
        {"id": f"ix{i}", "prompt": f"Image X question {i}.", "options": ["Opt A", "Opt B", "Opt C", "Opt D"], "answer": "B",
         "visual": {"kind": "image", "asset": "sample.png"} if i == 1 else patch}
        for i in range(1, 9)
    ]
    items_y = [
        {"id": f"iy{i}", "prompt": f"Image Y question {i}.", "options": ["Opt A", "Opt B", "Opt C", "Opt D"], "answer": "C",
         "visual": patch}
        for i in range(1, 9)
    ]
    return {
        "schemaVersion": 3,
        "id": "image-processing",
        "title": "Restoring a photograph",
        "accent": "teal",
        "reference": {"title": "Quick reference", "sections": [{"title": "Median", "body": "Take the 5th sorted value."}]},
        "lesson": [
            {"id": "photo", "title": "Look closer", "text": "Inspect the photo.", "visual": {"kind": "image", "asset": "sample.png", "dust": {"seed": 341, "rate": 0.06}}, "play": "wipe"},
            {"id": "mean", "title": "Mean", "text": "Average around [[p:2,2|the centre]] and [[r:1|row one]].", "visual": patch, "play": "pool"},
            {"id": "strip", "title": "Test print", "text": "Step through frames.", "visual": {"kind": "image", "asset": "sample.png", "frames": ["sample.png", "step2.png"]}, "play": "sequence"},
        ],
        "forms": {"X": items_x, "Y": items_y},
        "training": [
            {
                "id": f"it{n}",
                "title": f"Image exercise {n}",
                "statement": "Identify the filter.",
                "visual": {"kind": "image", "asset": "sample.png"},
                "questions": [
                    {"id": f"it{n}a", "prompt": "Part a?", "options": ["A1", "B1", "C1", "D1"], "answer": "A"},
                    {"id": f"it{n}b", "prompt": "Part b?", "options": ["A2", "B2", "C2", "D2"], "answer": "D"},
                ],
                "hints": {
                    "1": {"text": HINT_TEXT.format(level=1, domain="image-processing", exercise=n), "focus": ["patch:A"], "play": "spot"},
                    "2": {"text": HINT_TEXT.format(level=2, domain="image-processing", exercise=n), "visual": {"kind": "image", "alt": "Method"}, "play": "strategy"},
                    "3": {"text": HINT_TEXT.format(level=3, domain="image-processing", exercise=n), "visual": {"kind": "image", "values": [10, 20, 30, 20, 200, 20, 30, 20, 10]}, "play": "rank"},
                    "4": {"text": HINT_TEXT.format(level=4, domain="image-processing", exercise=n), "visual": {"kind": "image", "asset": "sol1.png", "frames": ["sol1.png", "sol2.png"]}, "play": "sequence"},
                },
            }
            for n in (1, 2)
        ],
    }


def make_topo_bank():
    route_via = [[300, 1600], [1500, 1000], [2600, 400]]
    profile_item = {
        "id": "tx1",
        "prompt": "Match the profile.",
        "visual": sample_terrain("map", marks={"routes": [{"id": "S-F", "via": route_via}], "points": [{"id": "S", "kind": "start", "x": 300, "y": 1600}, {"id": "F", "x": 2600, "y": 400}]}),
        "options": [
            {"id": "A", "text": "", "visual": sample_terrain("profile", profile={"via": route_via, "mode": "reverse", "xNorm": True})},
            {"id": "B", "text": "", "visual": sample_terrain("profile", profile={"via": route_via, "mode": "true", "xNorm": True})},
            {"id": "C", "text": "", "visual": sample_terrain("profile", profile={"via": route_via, "mode": "raise", "bump": {"at": 0.4, "dz": 120, "w": 0.12}, "xNorm": True})},
            {"id": "D", "text": "", "visual": sample_terrain("profile", profile={"via": [[300, 1600], [1500, 1500], [2600, 400]], "mode": "path", "xNorm": True})},
        ],
        "answer": "B",
    }
    rest_x = [
        {"id": f"tx{i}", "prompt": f"Topo X question {i}.", "options": ["Opt A", "Opt B", "Opt C", "Opt D"], "answer": "A", "visual": sample_terrain("map")}
        for i in range(2, 9)
    ]
    items_y = [
        {"id": f"ty{i}", "prompt": f"Topo Y question {i}.", "options": ["Opt A", "Opt B", "Opt C", "Opt D"], "answer": "D", "visual": sample_terrain("map")}
        for i in range(1, 9)
    ]
    return {
        "schemaVersion": 3,
        "id": "topography",
        "title": "Reading a topographic map",
        "accent": "amber",
        "reference": {"title": "Quick reference", "sections": [{"title": "Contours", "body": "Lines are 50 m apart."}]},
        "lesson": [
            {
                "id": "land",
                "title": "A landscape",
                "text": "See [[pt:summit|the summit]] and [[line:300|the 300 m line]].",
                "visual": sample_terrain("relief", lessonMarks={"east": [2100, 1000], "westLabel": [800, 1000]}),
                "play": "turn",
            },
            {
                "id": "flat",
                "title": "From side to map",
                "text": "Look straight down at [[lake:A|the lake]].",
                "visual": sample_terrain("map"),
                "play": "flatten",
            },
        ],
        "forms": {"X": [profile_item, *rest_x], "Y": items_y},
        "training": [
            {
                "id": f"tp{n}",
                "title": f"Topo exercise {n}",
                "statement": "Compare the routes.",
                "visual": sample_terrain("map", limit=400, marks={
                    "points": [{"id": "S", "kind": "start", "x": 300, "y": 1600}, {"id": "H", "x": 2600, "y": 400}],
                    "routes": [
                        {"id": "A", "style": 1, "via": [[300, 1600], [1500, 1000], [2600, 400]]},
                        {"id": "B", "style": 2, "via": [[300, 1600], [1500, 1500], [2600, 400]]},
                    ],
                }),
                "questions": [
                    {"id": f"tp{n}a", "prompt": "Rule 1?", "options": ["A only", "B only", "Both", "Neither"], "answer": "B"},
                    {"id": f"tp{n}b", "prompt": "Best route?", "options": ["A", "B", "Tie", "None"], "answer": "B"},
                ],
                "hints": {
                    "1": {"text": HINT_TEXT.format(level=1, domain="topography", exercise=n), "focus": ["area:above:400"]},
                    "2": {"text": HINT_TEXT.format(level=2, domain="topography", exercise=n), "visual": {"kind": "terrain", "size": [320, 132], "view": "method-climb"}, "play": "method-climb"},
                    "3": {"text": HINT_TEXT.format(level=3, domain="topography", exercise=n), "visual": sample_terrain("map", limit=350, marks={"routes": [{"id": "P", "style": 1, "via": [[300, 1600], [2600, 400]]}]}), "play": "routes"},
                    "4": {"text": HINT_TEXT.format(level=4, domain="topography", exercise=n), "play": "routes"},
                },
            }
            for n in (1, 2)
        ],
    }


@pytest.fixture
def visual_v3(tmp_path, monkeypatch):
    banks = tmp_path / "banks"
    assets = banks / "assets" / "image-processing"
    assets.mkdir(parents=True)
    for name in ("sample.png", "step2.png", "sol1.png", "sol2.png"):
        (assets / name).write_bytes(TINY_PNG)
    (banks / "image-processing.json").write_text(json.dumps(make_image_bank()), encoding="utf-8")
    (banks / "topography.json").write_text(json.dumps(make_topo_bank()), encoding="utf-8")

    monkeypatch.setattr(config, "PROTOCOL_VERSION", config.VISUAL_PROTOCOL)
    monkeypatch.setattr(config, "INTERACTIVE", True)
    monkeypatch.setattr(config, "VISUAL", True)
    monkeypatch.setattr(config, "STUDY_CONTENT_DIR", banks)
    monkeypatch.setattr(config, "STUDY_TEXTS_PATH", config.CONTENT_DIR / "visual-texts.json")
    monkeypatch.setattr(config, "SYNTHETIC_CONTENT", True)
    commit = "1" * 40
    monkeypatch.setattr(provenance, "build_snapshot", lambda: {
        "commit": commit, "checkout_dirty": False, "scoring_sha256": "2" * 64,
        "frontend": {"commit": commit, "checkout_dirty": False, "artifact_sha256": "3" * 64},
    })
    caches = (study_banks, study_problems, study_copy, provenance.mcq_snapshot)
    for func in caches:
        func.cache_clear()
    yield banks
    for func in caches:
        func.cache_clear()


def new_session(client, **body):
    client.post("/api/admin/login", json={"pin": config.ADMIN_PIN}).raise_for_status()
    created = client.post("/api/admin/sessions", json=body).raise_for_status().json()
    return created["url"].split("/")[-1]


ANSWERS = {
    "consent": {"agreed": True},
    "background": {"prior_exposure": "no", "know_image-processing": "never_heard", "know_topography": "heard"},
    "reference_intro": {"ready": True, "lesson_motion": {}},
    "prediction": {"predicted_correct": 6},
    "questionnaire": {**{f"imi_pc_{i}": 4 for i in range(1, 8)}, "manip_check": 5},
}


def advance_to(client, token, step_type, part=None):
    current = state(client, token)
    while current["step"]["type"] != step_type or (part and current["step"]["block_index"] != part):
        assert current["step"]["type"] != "done", f"never reached {step_type}"
        if current["problem"]:
            body = {"answers": ["B"] * len(current["problem"]["questions"])}
        else:
            body = {"data": ANSWERS.get(current["step"]["type"], {})}
        response = submit(client, token, current["step"]["index"], **body)
        assert response.status_code == 200, response.text
        current = response.json()
    return current


def test_default_protocol_remains_dual_domain_mcq_v1():
    # conftest.py overrides STUDY_PROTOCOL in-process; check the real default in a clean environment.
    env = {k: v for k, v in os.environ.items() if k != "STUDY_PROTOCOL"}
    out = subprocess.check_output(
        [sys.executable, "-c", "from backend import config; print(config.PROTOCOL_VERSION)"],
        env=env, cwd=config.ROOT, text=True,
    ).strip()
    assert out == "dual-domain-mcq-v1"


def test_schema3_rejects_situation_leaks_and_bad_links():
    # Solution frames on a situation check item must fail validation
    bad_img = make_image_bank()
    bad_img["forms"]["X"][0]["visual"] = {"kind": "image", "asset": "sample.png", "frames": ["sample.png", "sol1.png"]}
    with pytest.raises(ValidationError, match="frames"):
        Domain3.model_validate(bad_img)

    # Relief tint or hillshade on a situation terrain check map must fail validation
    bad_topo = make_topo_bank()
    bad_topo["forms"]["Y"][0]["visual"]["tint"] = True
    with pytest.raises(ValidationError, match="tint"):
        Domain3.model_validate(bad_topo)

    # Unknown linked highlight target fails validation
    with pytest.raises(ValidationError, match="does not have"):
        LessonStep3.model_validate({
            "id": "bad",
            "title": "Bad link",
            "text": "See [[p:9,9|missing pixel]].",
            "visual": {"kind": "image", "values": [0] * 9},
        })


def test_asset_validation_and_serving_guards(client, visual_v3):
    bank = Domain3.model_validate(make_image_bank())
    assert check_bank_assets(bank, visual_v3) == []

    # Valid asset served read-only
    ok = client.get("/api/assets/image-processing/sample.png")
    assert ok.status_code == 200
    assert ok.content == TINY_PNG

    # Path traversal, unknown domain, bad extension, missing file rejected
    for bad in (
        "/api/assets/image-processing/../image-processing.json",
        "/api/assets/image-processing/missing.png",
        "/api/assets/image-processing/script.js",
        "/api/assets/unknown-domain/sample.png",
        "/api/assets/topography/sample.png",
    ):
        assert client.get(bad).status_code == 404, bad


def test_asset_only_edit_breaks_provenance_equality(client, visual_v3):
    token = new_session(client)
    assert state(client, token)["protocol_version"] == "visual-mcq-v3"

    # Modify an asset byte without touching bank JSON, then clear snapshot cache
    asset_path = visual_v3 / "assets" / "image-processing" / "sample.png"
    asset_path.write_bytes(TINY_PNG + b"\x00")
    provenance.mcq_snapshot.cache_clear()

    conflict = client.get(url(token, "state"))
    assert conflict.status_code == 409


def test_v3_rules_only_reference_and_rejects_reference_replay(client, visual_v3):
    token = new_session(client, order_letter="A", rotation=0)
    lesson_state = advance_to(client, token, "reference_intro")
    assert len(lesson_state["lesson"]) == 3
    lesson_idx = lesson_state["step"]["index"]

    # Replay with context="lesson" accepted; context="reference" rejected in visual-mcq-v3
    stored = client.post(url(token, "events"), json={"events": [
        {"type": "lesson_replay", "step_index": lesson_idx, "payload": {"step": "photo", "context": "lesson"}},
        {"type": "lesson_replay", "step_index": lesson_idx, "payload": {"step": "photo", "context": "reference"}},
    ]}).raise_for_status().json()["stored"]
    assert stored == 1

    # On pre_test and training, lesson is NOT sent (rules-only reference drawer)
    pre_state = advance_to(client, token, "pre_test")
    assert "lesson" not in pre_state
    assert pre_state["reference"]["sections"]
    assert "sol1.png" not in json.dumps(pre_state)
    assert not re.search(r'"(answer|correctOptionId)"\s*:', json.dumps(pre_state))

    # question_viewed diagnostic events: valid navigation stored, mismatched question_id/trigger rejected
    pre_idx = pre_state["step"]["index"]
    q0_id = pre_state["problem"]["questions"][0]["id"]
    q2_id = pre_state["problem"]["questions"][2]["id"]
    q_stored = client.post(url(token, "events"), json={"events": [
        {"type": "question_viewed", "step_index": pre_idx, "payload": {
            "index": 0, "question_id": q0_id, "from_index": None, "trigger": "initial", "visit": 1, "answered": False,
        }},
        {"type": "question_viewed", "step_index": pre_idx, "payload": {
            "index": 2, "question_id": q2_id, "from_index": 0, "trigger": "jump", "visit": 1, "answered": False,
        }},
        {"type": "question_viewed", "step_index": pre_idx, "payload": {
            "index": 0, "question_id": "wrong-id", "from_index": 2, "trigger": "prev", "visit": 2, "answered": True,
        }},
        {"type": "question_viewed", "step_index": pre_idx, "payload": {
            "index": 0, "question_id": q0_id, "from_index": 2, "trigger": "bogus", "visit": 2, "answered": True,
        }},
        {"type": "magnifier_used", "step_index": pre_idx, "payload": {
            "trigger": "pin", "question_index": 0,
        }},
        {"type": "magnifier_used", "step_index": pre_idx, "payload": {
            "trigger": "bogus", "question_index": 0,
        }},
        {"type": "magnifier_used", "step_index": pre_idx, "payload": {
            "trigger": "hover", "question_index": 99,
        }},
    ]}).raise_for_status().json()["stored"]
    assert q_stored == 3

    # Halfway break step sits cleanly between Block 1 questionnaire and Block 2 lesson with authoritative 120 s limit
    brk = advance_to(client, token, "break")
    assert brk["step"]["block_index"] is None
    assert brk["step"]["time_limit_s"] == pytest.approx(120 * config.TIME_SCALE)
    assert brk["remaining_ms"] is not None and brk["remaining_ms"] > 0
    # Refreshing state on break preserves the step and does not auto-advance
    assert state(client, token)["step"]["type"] == "break"
    # Submitting break moves directly to Part 2's untimed lesson (never a timed check)
    after_brk = submit(client, token, brk["step"]["index"], data={}).raise_for_status().json()
    assert after_brk["step"]["type"] == "reference_intro"
    assert after_brk["step"]["block_index"] == 2
    assert after_brk["remaining_ms"] is None
    dump = client.get("/api/admin/export/dump.json").raise_for_status().json()
    brk_events = [e for e in dump["events"] if e["type"] in ("break_started", "break_ended")]
    assert [e["type"] for e in brk_events] == ["break_started", "break_ended"]
    assert brk_events[1]["payload"]["duration_s"] >= 0
    assert brk_events[1]["payload"]["suggested_s"] == pytest.approx(120 * config.TIME_SCALE)

    train_state = advance_to(client, token, "training")
    assert "lesson" not in train_state
    # L4 solution frames are NOT present before level 4 is revealed
    assert "sol1.png" not in json.dumps(train_state)


def test_v3_full_session_picture_options_hints_and_export(client, visual_v3):
    token = new_session(client, order_letter="A", rotation=0)

    # Check Part 1 (image-processing, system tutor)
    train1 = advance_to(client, token, "training", part=1)
    idx = train1["step"]["index"]
    assert client.post(url(token, "help"), json={"step_index": idx, "level": 4}).status_code == 409
    for lvl in (1, 2, 3, 4):
        res = client.post(url(token, "help"), json={"step_index": idx, "level": lvl})
        assert res.status_code == 200, res.text
    revealed = {h["level"]: h for h in res.json()["revealed"]}
    assert revealed[1]["focus"] == ["patch:A"]
    assert revealed[1]["play"] == "spot"
    assert revealed[4]["visual"]["frames"] == ["sol1.png", "sol2.png"]

    # Check Part 2 (topography, learner tutor) includes picture options on form X
    pre2 = advance_to(client, token, "pre_test", part=2)
    q0 = pre2["problem"]["questions"][0]
    assert len(q0["option_visuals"]) == 4
    assert all(v["kind"] == "terrain" and v["view"] == "profile" for v in q0["option_visuals"])

    # Finish session and inspect blocks.csv + provenance
    done = advance_to(client, token, "done")
    assert done["step"]["type"] == "done"

    blocks = list(csv.DictReader(io.StringIO(client.get("/api/admin/export/blocks.csv").raise_for_status().text)))
    mine = [row for row in blocks if row["protocol_version"] == "visual-mcq-v3"]
    assert len(mine) == 2
    assert {row["subtopic"] for row in mine} == {"image-processing", "topography"}
    assert {row["measurement_version"] for row in mine} == {"visual-block-metrics-v3"}
    assert {row["predicted_correct"] for row in mine} == {"6"}
    assert all(row["session_complete"] == "True" for row in mine)

    participants = list(csv.DictReader(io.StringIO(client.get("/api/admin/export/participants.csv").raise_for_status().text)))
    assert len(participants) == 1
    assert participants[0]["know_image-processing"] == "never_heard"
    assert participants[0]["know_topography"] == "heard"

    dump = client.get("/api/admin/export/dump.json").raise_for_status().json()
    assert dump["export_schema_version"] == "research-export-v2"
    assert dump["measurement_versions"]["visual-mcq-v3"] == "visual-block-metrics-v3"
    assert dump["measurement_version"] == "visual-block-metrics-v3"
    assert "content/visual-texts.json" in dump["sha256"]
    prov = dump["participants"][0]["provenance"]
    assert prov["schema_version"] == "session-provenance-mcq-v3"
    assert prov["measurement_version"] == "visual-block-metrics-v3"
    assert "assets_sha256" in prov["content"]


def test_real_stage2_visual_banks_all_allocations_and_form_directions(client, monkeypatch):
    """Real integrated Stage 2 banks in content/visual/ cover all 16 order x rotation cells cleanly."""
    from backend import dual_domain

    real_dir = config.CONTENT_DIR / "visual"
    assert (real_dir / "image-processing.json").exists()
    assert (real_dir / "topography.json").exists()
    monkeypatch.setattr(config, "PROTOCOL_VERSION", config.VISUAL_PROTOCOL)
    monkeypatch.setattr(config, "INTERACTIVE", True)
    monkeypatch.setattr(config, "VISUAL", True)
    monkeypatch.setattr(config, "STUDY_CONTENT_DIR", real_dir)
    monkeypatch.setattr(config, "STUDY_TEXTS_PATH", config.CONTENT_DIR / "visual-texts.json")
    dual_domain.study_banks.cache_clear()
    dual_domain.study_problems.cache_clear()
    dual_domain.study_copy.cache_clear()
    provenance.mcq_snapshot.cache_clear()
    try:
        seen_cells = set()
        for _ in range(16):
            token = new_session(client)
            st = client.get(url(token, "state")).raise_for_status().json()
            assert st["protocol_version"] == "visual-mcq-v3"
            pre1 = advance_to(client, token, "pre_test", part=1)
            assert len(pre1["problem"]["questions"]) == 4
            seen_cells.add((pre1["domain"], token))
        participants = list(csv.DictReader(io.StringIO(client.get("/api/admin/export/participants.csv").raise_for_status().text)))
        assert len(participants) == 16
        assert {(p["order_letter"], int(p["rotation"])) for p in participants} == {
            (order, rot) for order in ("A", "B", "C", "D") for rot in (0, 1, 2, 3)
        }
        assert {p["block1_subtopic"] for p in participants} == {"image-processing", "topography"}
        assert {p["block2_subtopic"] for p in participants} == {"image-processing", "topography"}
        assert {p["block1_version"] for p in participants} == {"system", "learner"}
        assert {p["block1_pre_form"] for p in participants} == {"X", "Y"}
        assert {p["block2_pre_form"] for p in participants} == {"X", "Y"}
        assert all(p["block1_pre_form"] != p["block1_post_form"] for p in participants)
        assert all(p["block2_pre_form"] != p["block2_post_form"] for p in participants)
    finally:
        dual_domain.study_banks.cache_clear()
        dual_domain.study_problems.cache_clear()
        dual_domain.study_copy.cache_clear()
        provenance.mcq_snapshot.cache_clear()


def test_v3_magnify_regions_and_sequence_options_validation():
    # Valid magnify regions, per-frame captions, per-frame magnify, and frameRegions on lessons and hints
    bank = make_image_bank()
    bank["lesson"][2]["visual"]["regions"] = [{"id": "photo", "label": "Photo", "x": 0.0, "y": 0.0, "w": 0.6, "h": 0.7}]
    bank["lesson"][2]["visual"]["magnify"] = [{"x": 0.0, "y": 0.0, "w": 0.6, "h": 0.7, "label": "Photo"}]
    bank["lesson"][2]["options"] = {
        "captions": ["Look at [[region:photo|the photo]].", "Compare after filtering."],
        "magnify": [[{"x": 0.0, "y": 0.0, "w": 0.6, "h": 0.7}], False],
        "frameRegions": [["photo"], []],
    }
    bank["forms"]["X"][0]["visual"]["magnify"] = [{"x": 0.0, "y": 0.0, "w": 0.45, "h": 1.0}]
    bank["training"][0]["hints"]["2"]["visual"] = {
        "kind": "image", "asset": "sample.png", "frames": ["sample.png", "step2.png"], "magnify": False,
    }
    bank["training"][0]["hints"]["2"]["play"] = "sequence"
    bank["training"][0]["hints"]["2"]["options"] = {"captions": ["First method step.", "Second method step."]}
    parsed = Domain3.model_validate(bank)
    assert parsed.lesson[2].options["captions"][0].startswith("Look at")
    assert parsed.training[0].normalized_hints()[1].options["captions"] == ["First method step.", "Second method step."]

    # Reject magnify rect extending outside [0, 1]
    bad_rect = make_image_bank()
    bad_rect["forms"]["X"][0]["visual"]["magnify"] = [{"x": 0.7, "y": 0.0, "w": 0.4, "h": 0.5}]
    with pytest.raises(ValueError, match="outside \\[0, 1\\]"):
        Domain3.model_validate(bad_rect)

    # Reject mismatched options.captions length on sequence lesson
    bad_caps = make_image_bank()
    bad_caps["lesson"][2]["options"] = {"captions": ["Only one caption for two frames."]}
    with pytest.raises(ValueError, match="options.captions length"):
        Domain3.model_validate(bad_caps)

    # Reject mismatched options.captions length on sequence hint
    bad_hint_caps = make_image_bank()
    bad_hint_caps["training"][0]["hints"]["4"]["options"] = {"captions": ["Too few."]}
    with pytest.raises(ValueError, match="options.captions length"):
        Domain3.model_validate(bad_hint_caps)

    # Reject unknown link target inside options.captions
    bad_link = make_image_bank()
    bad_link["lesson"][2]["options"] = {"captions": ["Check [[region:missing|missing]].", "Done."]}
    with pytest.raises(ValueError, match="options.captions links"):
        Domain3.model_validate(bad_link)

    # Reject unknown region ID in options.frameRegions
    bad_fr = make_image_bank()
    bad_fr["lesson"][2]["options"] = {"frameRegions": [["missing"], []]}
    with pytest.raises(ValueError, match="unknown regions"):
        Domain3.model_validate(bad_fr)

    # Reject invalid per-frame options.magnify rect
    bad_fm = make_image_bank()
    bad_fm["lesson"][2]["options"] = {"magnify": [[{"x": 0.8, "y": 0.2, "w": 0.5, "h": 0.5}], True]}
    with pytest.raises(ValueError, match="outside \\[0, 1\\]"):
        Domain3.model_validate(bad_fm)
