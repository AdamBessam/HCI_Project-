import copy
import csv
import io
import json
from collections import Counter

import pytest

from analysis import analyze, mcq_release, release
from backend import config, provenance, sessions
from backend.counterbalance import assign_mcq
from backend.dual_domain import study_banks, study_problems
from backend.runner import RunnerUnavailable
from backend.tests.api_helpers import VALID_ANSWERS, state, submit, url
from backend.tests.mcq_fixtures import write_banks


@pytest.fixture
def mcq(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROTOCOL_VERSION", config.MCQ_PROTOCOL)
    monkeypatch.setattr(config, "STUDY_CONTENT_DIR", write_banks(tmp_path / "banks"))
    monkeypatch.setattr(config, "SYNTHETIC_CONTENT", True)
    commit = "1" * 40
    monkeypatch.setattr(provenance, "build_snapshot", lambda: {
        "commit": commit, "checkout_dirty": False, "scoring_sha256": "2" * 64,
        "frontend": {"commit": commit, "checkout_dirty": False, "artifact_sha256": "3" * 64},
    })
    for func in (study_banks, study_problems, provenance.mcq_snapshot):
        func.cache_clear()
    yield
    for func in (study_banks, study_problems, provenance.mcq_snapshot):
        func.cache_clear()


def login(client):
    client.post("/api/admin/login", json={"pin": config.ADMIN_PIN}).raise_for_status()


def test_mcq_allocation_preview_and_session_plan(client, mcq):
    login(client)
    cells = []
    margins = Counter()
    for number in range(1, 17):
        preview = client.get("/api/admin/next-session").raise_for_status().json()
        result = client.post("/api/admin/sessions", json={}).raise_for_status().json()
        order, rotation, assignment = assign_mcq(number)
        assert (result["order_letter"], result["rotation"], result["total_steps"]) == (order, rotation, 25)
        assert result["forms"] == preview["forms"] == [{"pre": pre, "post": post} for _, _, pre, post in assignment]
        assert result["blocks"] == preview["blocks"] == [[tutor, domain] for tutor, domain, _, _ in assignment]
        assert len({tutor for tutor, *_ in assignment}) == len({row[1] for row in assignment}) == 2
        cells.append((order, rotation))
        for period, (tutor, domain, pre, post) in enumerate(assignment, start=1):
            margins[period, tutor, domain, pre, post] += 1
    assert len(set(cells)) == 16
    assert set(margins.values()) == {2}
    assert assign_mcq(17) == assign_mcq(1)
    assert client.post("/api/admin/sessions", json={"order_letter": "F"}).status_code == 422


def test_mcq_backup_recovery_timing_grading_and_exports(client, clock, mcq, monkeypatch, tmp_path):
    login(client)
    result = client.post("/api/admin/sessions", json={}).raise_for_status().json()
    token = result["url"].split("/")[-1]
    current = state(client, token)
    grade = sessions.score_answers
    outages = []

    def interrupted(problem, answers):
        if not outages:
            outages.append(problem.id)
            raise RunnerUnavailable("Synthetic interruption after acceptance.")
        return grade(problem, answers)

    monkeypatch.setattr(sessions, "score_answers", interrupted)
    while current["step"]["type"] != "done":
        step = current["step"]
        index, kind = step["index"], step["type"]
        problem = current["problem"]
        if problem:
            assert current["reference"]
            assert current["extension"] is None
            assert "reference_blanks" not in problem
            count = len(problem["questions"])
            answers = ["A"] * count
            if kind == "training":
                assert current["remaining_ms"] == 180_000
                assert client.post(url(token, "extend"), json={"step_index": index}).status_code == 409
                if step["version"] == "system":
                    assert client.post(url(token, "help"), json={"step_index": index, "level": 4}).status_code == 409
                    levels = [1, 2, 3, 4]
                else:
                    levels = [4, 1, 3, 2]
                for level in levels:
                    response = client.post(url(token, "help"), json={"step_index": index, "level": level, "answers": answers})
                    assert response.raise_for_status().json()["cooldown"]["remaining_ms"] == 0
                assert len(state(client, token)["tutor"]["revealed"]) == 4
                assert client.post(url(token, "help"), json={"step_index": index, "level": 4, "answers": answers}).is_success
                assert count in (2, 5)
                answers[-1] = "B"
                clock.advance(10)
            else:
                assert current["remaining_ms"] == 120_000
                assert current["tutor"] is None and count == 4
                assert client.post(url(token, "help"), json={"step_index": index, "level": 1}).status_code == 409
                assert client.post(url(token, "run"), json={"step_index": index, "answers": answers}).status_code == 409
                clock.advance(15 if kind == "pre_test" else 10)
            if index == 3:
                response = submit(client, token, index, answers=["A", "A", "D", "B"])
                assert response.status_code == 503
                # A refresh recovers the first accepted payload and the retry returns the saved reason.
                current = state(client, token)
                assert current["step"]["index"] == 4
                assert submit(client, token, index, answers=answers).json()["submit_reason"] == "submit"
                continue
            if index == 4:
                assert submit(client, token, index, answers=["D"]).status_code == 422
                assert submit(client, token, index, answers=["oops"] * 4).status_code == 422
                client.post(url(token, "events"), json={"events": [
                    {"type": "blank_changed", "step_index": index, "payload": {"index": 2, "value": "A"}},
                ]}).raise_for_status()
                assert state(client, token)["remaining_ms"] == 105_000
                assert state(client, token)["draft_answers"] == ["", "", "A", ""]
                clock.advance(106)
                current = state(client, token)
                continue
            response = submit(client, token, index, answers=answers)
        else:
            data = dict(VALID_ANSWERS.get(kind, {}))
            if kind == "background":
                data = {"know_genetics": "heard", "know_transmissions": "used", "prior_exposure": "no"}
            if kind == "reference_intro":
                assert current["remaining_ms"] is None
                assert submit(client, token, index, data={}).status_code == 422
                data = {"ready": True}
            if kind == "prediction":
                data = {"predicted": 75}
            if kind == "explanations":
                data["part1_help_seeking"] = "At the start."
                data["interface_preference"] = "Choose a level."
            response = submit(client, token, index, data=data)
        current = response.raise_for_status().json()

    dump = client.get("/api/admin/export/dump.json").raise_for_status().json()
    participant, = dump["participants"]
    assert participant["data_origin"] == "synthetic"
    assert len(dump["attempts"]) == 12
    assert len(dump["quiz_items"]) == 46
    assert len([e for e in dump["events"] if e["type"] == "help_requested"]) == 16
    first, second = dump["blocks"]
    assert first["pre_score"] == 37.5 and first["post_score"] == 100
    assert first["pre_timeout_count"] == 1 and first["time_gain_s"] == 115
    assert second["time_gain_s"] == 10 and second["learning_gain"] == 0
    assert first["train_score"] == pytest.approx(100 * 5 / 7)
    assert (first["learning_gain"], first["gap"], first["absolute_gap"], first["perceived_control"]) == (62.5, -25, 25, 4)
    assert all(row["session_complete"] and row["full_solution_share"] == 1 for row in dump["blocks"])

    for filename, records in {
        "participants": dump["participants"], "blocks": dump["blocks"], "attempts": dump["attempts"],
        "events": dump["events"], "responses": dump["step_responses"], "quiz_items": dump["quiz_items"],
    }.items():
        rows = list(csv.DictReader(io.StringIO(client.get(f"/api/admin/export/{filename}.csv").raise_for_status().text)))
        assert len(rows) == len(records)
        ids = {"attempts": "attempt_id", "events": "event_id", "responses": "response_id"}
        id_column = ids.get(filename)
        if id_column:
            by_id = {int(row[id_column]): row for row in rows}
            rows = [by_id[raw["id"]] for raw in records]
        for csv_row, raw in zip(rows, records):
            for field in set(csv_row) & set(raw):
                value = raw[field]
                if isinstance(value, (dict, list)):
                    assert json.loads(csv_row[field]) == value
                elif value is None:
                    assert csv_row[field] == ""
                else:
                    assert csv_row[field] == str(value)
    answer_csv = client.get("/api/admin/export/answers.csv").raise_for_status().text
    answer_rows = list(csv.DictReader(io.StringIO(answer_csv)))
    assert {(int(row["response_id"]), row["question"], row["answer"]) for row in answer_rows} == {
        (response["id"], key, str(value))
        for response in dump["step_responses"] for key, value in response["data"].items()
    }

    manifest = {"manifest_version": release.MANIFEST_VERSION,
                "experiment": release.session_invariants(participant, mcq_release.MEASUREMENT),
                "rubric": {"version": mcq_release.SCORER}}
    selected, _ = release.validate_cohort(dump, manifest, "synthetic")
    assert selected == {participant["session_key"]}
    with pytest.raises(ValueError, match="recorded pilot"):
        release.freeze(dump, participant["session_key"])
    for section, key, value in (("quiz_items", "option_id", "C"), ("blocks", "time_gain_s", 42),
                                ("attempts", "score", 10)):
        modified = copy.deepcopy(dump)
        modified[section][0][key] = value
        with pytest.raises(release.ReleaseError):
            release.validate_cohort(modified, manifest, "synthetic")
    # Exercise freeze with a full-duration recorded-pilot witness in this isolated test only.
    recorded = copy.deepcopy(dump)
    for section in ("participants", "attempts", "blocks", "events", "step_responses", "quiz_items"):
        for record in recorded[section]:
            record["data_origin"] = "recorded"
    recorded["participants"][0]["provenance"]["data_origin"] = "recorded"
    assert release.freeze(recorded, participant["session_key"], content=config.STUDY_CONTENT_DIR) == manifest

    mixed = copy.deepcopy(dump)
    mixed["participants"].append({**participant, "session_key": "historical", "protocol_version": release.PAPER_PROTOCOL})
    with pytest.raises(release.ReleaseError, match="Incompatible study protocol"):
        release.validate_cohort(mixed, manifest, "synthetic")
    assert release.validate_cohort(mixed, manifest, "synthetic", exclude_other_releases=True)[0] == selected

    manifest_path = tmp_path / "synthetic-release.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "dump.json").write_text(json.dumps(dump), encoding="utf-8")
    assert analyze.main(["--data", str(tmp_path), "--out", str(tmp_path / "analysis"), "--cohort", "synthetic",
                         "--release", str(manifest_path)]) == 0
    assert "time_gain_s" in (tmp_path / "analysis" / "participant_pairs.csv").read_text()


def test_shuffled_study_excludes_pilots_and_retired_slots(client, mcq, monkeypatch):
    from analysis.allocation import mcq_schedule

    login(client)
    monkeypatch.setattr(config, "SYNTHETIC_CONTENT", False)
    monkeypatch.setattr(config, "ALLOCATION_SEED", 7351)
    assert client.post("/api/admin/sessions", json={"order_letter": "A"}).status_code == 422
    for row in mcq_schedule(7351):
        if row["slot"] == 3:
            client.post("/api/admin/sessions", json={"is_pilot": True}).raise_for_status()
        result = client.post("/api/admin/sessions", json={}).raise_for_status().json()
        assert (result["order_letter"], result["rotation"]) == (row["order_letter"], row["rotation"])
        if row["slot"] == 2:
            client.post(f"/api/admin/sessions/{result['code']}/withdraw",
                        json={"session_key": result["session_key"], "pin": config.ADMIN_PIN}).raise_for_status()
    monkeypatch.setattr(config, "ALLOCATION_SEED", 123)
    assert client.post("/api/admin/sessions", json={}).status_code == 422
