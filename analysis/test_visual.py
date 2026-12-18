"""Contract checks using the v3 server with disposable SQLite storage."""

import json
import math
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from analysis import analyze, mcq_diagnostics, mcq_release, release
from backend import config, main, sessions
from backend.counterbalance import shuffled_cells
from backend.db import create_tables, get_session, make_engine
from backend.tests.api_helpers import FakeClock, state, submit, url
from backend.tests.test_visual_protocol import ANSWERS, new_session, visual_v3  # noqa: F401


@pytest.fixture
def rehearsal(tmp_path, monkeypatch, visual_v3):  # noqa: F811
    engine = make_engine(tmp_path / "rehearsal.db")
    create_tables(engine)
    clock = FakeClock()
    monkeypatch.setattr(sessions, "now_ms", clock)
    monkeypatch.setattr(config, "ADMIN_PIN", "test-pin")

    def temporary():
        with Session(engine) as db:
            yield db

    monkeypatch.setitem(main.app.dependency_overrides, get_session, temporary)
    # No lifespan hook. Only the disposable engine above may receive writes.
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    from backend.runner import RunnerUnavailable

    grade = sessions.score_answers
    outages = []

    def interrupt_once(problem, answers):
        if not outages:
            outages.append(problem.id)
            raise RunnerUnavailable("Synthetic interruption after acceptance.")
        return grade(problem, answers)

    monkeypatch.setattr(sessions, "score_answers", interrupt_once)
    cells = [("A", 0)] + [c for c in shuffled_cells(504, 1) if c != ("A", 0)]
    for j, (order, rotation) in enumerate(cells):
        play(
            client, clock, new_session(client, order_letter=order, rotation=rotation), j
        )
    state(client, new_session(client, order_letter="A", rotation=0))
    dump = client.get("/api/admin/export/dump.json").raise_for_status().json()
    client.close()
    engine.dispose()
    return dump, visual_v3


def timeout_events(index, questions):
    def show(i, previous=None):
        return {
            "type": "question_viewed",
            "step_index": index,
            "payload": {
                "index": i,
                "question_id": questions[i]["id"],
                "from_index": previous,
                "visit": 2 if previous == 2 else 1,
                "trigger": "initial" if previous is None else "jump",
                "answered": previous == 2,
            },
        }

    def choose(value):
        return {
            "type": "blank_changed",
            "step_index": index,
            "payload": {"index": 0, "value": value},
        }

    trace = [choose("B")]
    if "question_viewed" in sessions.CLIENT_EVENT_TYPES:
        trace = [show(0), choose("C"), show(2, 0), show(0, 2), choose("B")]
    return trace


def play(client, clock, token, j):
    s = state(client, token)
    while s["step"]["type"] != "done":
        step = s["step"]
        index, kind = step["index"], step["type"]
        if (
            j == 1
            and kind == "pre_test"
            and step["block_index"] == 1
            and step["page"] == 1
        ):
            trace = timeout_events(index, s["problem"]["questions"])
            client.post(url(token, "events"), json={"events": trace}).raise_for_status()
            clock.advance(121)
            s = state(client, token)
            continue
        if kind == "training" and j == 0:
            for level in [1, 2, 3, 4] if step["block_index"] == 1 else [4]:
                clock.advance(1)
                client.post(
                    url(token, "help"), json={"step_index": index, "level": level}
                ).raise_for_status()
            for typ in ("hint_revisited", "reference_opened"):
                payload = {"level": 4} if typ == "hint_revisited" else {}
                client.post(
                    url(token, "events"),
                    json={
                        "events": [
                            {"type": typ, "step_index": index, "payload": payload}
                        ]
                    },
                ).raise_for_status()
        if kind == "break":
            clock.advance((0, 120, 196)[j % 3])
            assert state(client, token)["step"]["index"] == index
        else:
            clock.advance(5 if kind == "pre_test" else 3)
        if s["problem"]:
            body = {
                "answers": ["B" if j % 3 != 2 else "C"] * len(s["problem"]["questions"])
            }
        else:
            body = {"data": ANSWERS.get(kind, {})}
        if kind == "questionnaire":
            body["data"] = {
                **body["data"],
                **{f"imi_pc_{i}": v for i, v in enumerate([6, 2, 2, 3, 1, 5, 2], 1)},
            }
        if kind == "explanations" and j == 0:
            body["data"] = {
                "part1_hint_reason": "stuck",
                "part2_hint_reason": "check",
                "comment": "test only",
            }
        response = submit(client, token, index, **body)
        if j == 0 and index == 3:
            assert response.status_code == 503
            s = state(client, token)
            assert s["step"]["index"] == 4
            assert (
                submit(client, token, index, answers=["D"] * 4).json()["submit_reason"]
                == "submit"
            )
        else:
            s = response.raise_for_status().json()


def test_replay(rehearsal, tmp_path):
    dump, banks = rehearsal
    manifest = make_manifest(dump)
    release.validate_materials(
        manifest, banks, config.CONTENT_DIR / "visual-texts.json"
    )
    release.validate_cohort(dump, manifest, "synthetic")
    (tmp_path / "dump.json").write_text(json.dumps(dump))
    (tmp_path / "sample.json").write_text(json.dumps(manifest))
    exercises = []
    rows, flow = analyze.load_data(
        tmp_path, "synthetic", manifest=manifest, exercises=exercises
    )
    assert len(rows) == 32 and len(flow) == 17
    if "break" in manifest["experiment"]["runtime"]["effective_time_limits_s"]:
        assert {r["break_s"] for r in flow if r["paired_gains"]} == {0, 120, 196}
        assert sum(r["break_status"] == "unobserved" for r in flow) == 1
    else:
        assert all(r["break_status"] == "embedded" and r["break_s"] is None for r in flow)
    assert len({(b["order_letter"], b["rotation"]) for b in rows}) == 16
    for row in rows:
        first = row["block_index"] == 1
        letter = row["order_letter"]
        image = (letter in "AB") == first
        sequential = (letter in "AC") == first
        assert row["subtopic"] == ("image-processing" if image else "topography")
        assert row["version"] == ("system" if sequential else "learner")
        y_first = row["rotation"] in ((1, 3) if image else (2, 3))
        assert (row["pre_form"], row["post_form"]) == (("Y", "X") if y_first else ("X", "Y"))
    assert sum(b["help_requests"] == 0 for b in rows) == 30
    assert analyze.answered_timing(rows)["n"] == 15
    assert mcq_diagnostics.allocation_check(rows)["n"] == 16
    assert (
        analyze.main(
            [
                "--data",
                str(tmp_path),
                "--release",
                str(tmp_path / "sample.json"),
                "--out",
                str(tmp_path / "output"),
                "--cohort",
                "synthetic",
            ]
        )
        == 0
    )
    import csv

    with (tmp_path / "output/assessment_positions.csv").open() as source:
        positions = list(csv.DictReader(source))
    assert len(positions) == 16 * 32
    if "question_viewed" in sessions.CLIENT_EVENT_TYPES:
        expired = [r for r in positions if r["submit_reason"] == "timeout"]
        assert [r["display_evidence"] for r in expired] == [
            "recorded",
            "no_record",
            "recorded",
            "no_record",
        ]
        assert expired[0]["recorded_returns"] == expired[0]["recorded_revisions"] == "1"
    else:
        assert {r["display_evidence"] for r in positions} == {"unknown"}
    assert (
        sum(
            r["omitted"] == "True" and r["submit_reason"] == "timeout"
            for r in positions
        )
        == 3
    )
    assert "test only" not in (tmp_path / "output/participant_blocks.csv").read_text()
    # Independent arithmetic. Fixture image X is all B, Y all C. Response is B throughout.
    a, b, c = rows[:3]
    assert (a["pre_score"], a["post_score"], a["learning_gain"]) == (100, 0, -100)
    assert (a["time_pre_s"], a["time_post_s"], a["time_gain_s"]) == (10, 6, 4)
    assert (a["predicted_correct"], a["predicted"], a["gap"], a["absolute_gap"]) == (
        6,
        75,
        75,
        75,
    )
    assert a["perceived_control"] == 41 / 7 and a["manip_check"] == 5
    assert (a["help_requests"], b["help_requests"], a["train_reference_visible_s"]) == (
        8,
        2,
        6,
    )
    assert (a["hint_reason_code"], b["hint_reason_code"]) == ("stuck", "check")
    assert (c["pre_timeout_count"], c["pre_omissions"], c["time_pre_s"]) == (1, 3, 125)
    assert exercises[0]["levels"] == "1|2|3|4" and exercises[2]["direct_solution"]
    assert all(
        x["revisits"] == 1 and x["first_s"] == 1 and x["solution_to_end_s"] == 3
        for x in exercises[:4]
    )
    assert exercises[4]["first_s"] is None
    check_negatives(dump, manifest)
    check_allocation(dump, manifest)
    check_missing(dump, manifest, tmp_path)
    (banks / "assets/image-processing/sample.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="assets_sha256"):
        release.validate_materials(
            manifest, banks, config.CONTENT_DIR / "visual-texts.json"
        )


def check_negatives(dump, manifest):
    for change in (
        lambda d: d.update(measurement_version="block-metrics-v1"),
        lambda d: d["measurement_versions"].pop("visual-mcq-v3"),
        lambda d: d["participants"][1].update(protocol_version="interactive-mcq-v2"),
        lambda d: d["participants"][1].update(protocol_version="dual-domain-mcq-v1"),
        lambda d: d["participants"][0].pop("provenance"),
        lambda d: d["participants"][0]["provenance"]["content"].update(
            domain_banks_sha256="0" * 64
        ),
        lambda d: d["participants"][0]["provenance"]["build"].update(
            scoring_implementation="old"
        ),
        lambda d: d["participants"][0]["provenance"]["build"].update(
            scoring_sha256="a" * 64
        ),
        lambda d: d["participants"][0].update(rotation=1),
        lambda d: d["attempts"][0].update(role="post"),
        lambda d: d["attempts"][0].update(score=0),
        lambda d: d["attempts"].pop(),
        lambda d: d["quiz_items"].pop(),
        lambda d: d["blocks"][0].update(predicted=60),
        lambda d: next(
            r for r in d["step_responses"] if r["step_type"] == "prediction"
        )["data"].update(denominator=10),
        lambda d: next(r for r in d["events"] if r["type"] == "hint_revisited")[
            "payload"
        ].update(level=8),
    ):
        altered = deepcopy(dump)
        change(altered)
        with pytest.raises(ValueError):
            release.validate_cohort(altered, manifest, "synthetic")
    with pytest.raises(ValueError):
        release.validate_cohort(
            dump, manifest, "synthetic", exclude_other_releases=True
        )


def check_allocation(dump, manifest):
    # Simulate the non-pilot allocation metadata in memory, retaining synthetic origin.
    d = deepcopy(dump)
    for name in (
        "participants",
        "step_responses",
        "events",
        "attempts",
        "quiz_items",
        "blocks",
    ):
        for row in d[name]:
            row["is_pilot"] = False
    for p in d["participants"]:
        p["provenance"]["is_pilot"] = False
    slots = list(shuffled_cells(504, 2))
    created = [e["payload"] for e in d["events"] if e["type"] == "session_created"]
    for i, c in enumerate(created):
        cell = c["order_letter"], c["rotation"]
        c.update(
            is_pilot=False,
            seed=504,
            slot=1 + slots.index(cell, 16 if i == 16 else 0),
            planned_order=cell[0],
            planned_rotation=cell[1],
        )
    release.validate_cohort(d, manifest, "synthetic")
    created[0]["planned_order"] = "D"
    with pytest.raises(ValueError):
        release.validate_cohort(d, manifest, "synthetic")
    created[0]["slot"] = created[1]["slot"]
    with pytest.raises(ValueError, match="allocation"):
        release.validate_cohort(d, manifest, "synthetic")


def check_missing(dump, manifest, tmp_path):
    d = deepcopy(dump)
    response = next(r for r in d["step_responses"] if r["step_type"] == "questionnaire")
    d["step_responses"].remove(response)
    with pytest.raises(ValueError):
        release.validate_cohort(d, manifest, "synthetic")
    d["events"].remove(
        next(e for e in d["events"] if e["type"] == "questionnaire_submitted")
    )
    for b in d["blocks"][:2]:
        b["session_complete"] = False
    d["blocks"][0].update(
        block_complete=False,
        perceived_control=None,
        manip_check=None,
        **{f"imi_pc_{i}": None for i in range(1, 8)},
    )
    (tmp_path / "dump.json").write_text(json.dumps(d))
    rows, _ = analyze.load_data(tmp_path, "synthetic", manifest=manifest)
    assert [r["n"] for r in analyze.mcq_tests(rows)[:4]] == [16, 16, 16, 15]


def test_statistics():
    rows = [
        {
            "session_key": str(i),
            "version": v,
            "learning_gain": x,
            "time_gain_s": 0,
            "gap": 2 * x,
            "perceived_control": 4,
        }
        for i, d in enumerate((0, 12.5, 25))
        for v, x in [("system", d), ("learner", 0)]
    ]
    gain, time, gap, imi, sign = analyze.mcq_tests(rows)
    assert gain["mean_difference"] == gain["paired_sd"] == 12.5
    assert gain["ci_high"] == pytest.approx(12.5 + 4.30265273 * 12.5 / math.sqrt(3))
    assert gap["p_holm"] == pytest.approx(3 * gap["p"])
    assert math.isnan(time["p"]) and math.isnan(imi["ci_low"])
    assert (sign["ties"], sign["p"]) == (1, 0.5)
    assert math.isnan(analyze.mcq_tests(rows[:2])[0]["p"])


def make_manifest(dump):
    """Model the intended exporter header on disposable synthetic rows only.

    At 41ebfbf the server omits v3 from the map and returns the legacy default.
    Both errors are independent negative cases above.
    """
    assert all(p["data_origin"] == "synthetic" for p in dump["participants"])
    from analysis.interactive import V3, V3_MEASUREMENT

    if "question_viewed" in sessions.CLIENT_EVENT_TYPES:
        assert (
            dump["measurement_version"]
            == dump["measurement_versions"][V3]
            == V3_MEASUREMENT
        )
    elif V3 not in dump["measurement_versions"]:
        dump["measurement_version"] = dump["measurement_versions"][V3] = V3_MEASUREMENT
    return {
        "experiment": release.session_invariants(
            dump["participants"][0], V3_MEASUREMENT
        ),
        "rubric": {"version": mcq_release.SCORER},
        "manifest_version": release.MANIFEST_VERSION,
    }


def test_visibility():
    from analysis.visual import visibility

    stage = {"started_at_ms": 1000, "submitted_at_ms": 9000}
    events = [
        {"id": i, "ts_server": t, "type": "reference_" + action}
        for i, (t, action) in enumerate(
            [
                (900, "opened"),
                (1000, "closed"),
                (2000, "opened"),
                (3000, "opened"),
                (5000, "closed"),
                (7000, "opened"),
                (12000, "closed"),
            ]
        )
    ]
    assert visibility(stage, events) == (2, 5)


def test_break_plan_versions(rehearsal):
    dump, _ = rehearsal
    metric = make_manifest(dump)["experiment"]["measurement_version"]
    session = deepcopy(dump["participants"][0])
    plan = session["plan"]
    provenance = session["provenance"]
    limits = provenance["runtime"]["effective_time_limits_s"]
    plan[:] = [s for s in plan if s["type"] != "break"]
    limits.pop("break", None)
    base = provenance["runtime"]["base_time_limits_s"]
    base.pop("break", None)

    def verify():
        for i, step in enumerate(plan):
            step["index"] = i
        provenance["plan_sha256"] = release.canonical_hash(plan)
        return release.session_invariants(session, metric)

    old = verify()
    assert len(plan) == 25
    limits["break"] = 120 * session["time_scale"]
    plan.insert(12, dict(plan[0], type="break", time_limit_s=limits["break"]))
    assert verify()["runtime"]["effective_time_limits_s"]["break"] == limits["break"]
    assert len(plan) == 26 and old["protocol_version"] == session["protocol_version"]
    base["break"] = 120
    with pytest.raises(ValueError, match="timers"):
        verify()
    base.pop("break")
    plan[12], plan[13] = plan[13], plan[12]
    with pytest.raises(ValueError, match="allocation"):
        verify()
    plan[12], plan[13] = plan[13], plan[12]
    plan[12]["time_limit_s"] = limits["break"] = 121 * session["time_scale"]
    with pytest.raises(ValueError):
        verify()
