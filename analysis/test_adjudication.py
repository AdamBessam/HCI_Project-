import json

import pytest

from analysis import analyze, release, simulate
from analysis.adjudicate import (RATING_FIELDS, RESOLUTION_FIELDS, blind_blank, digest, read_json, resolve,
                                 write_json, write_table)


def generated_dump():
    dump = simulate.snapshot(*simulate.simulate(2))
    for attempt in dump["attempts"]:
        if attempt["role"] in ("pre", "post"):
            attempt["answers"][0] = "0 # SIMULATION-COMMENT"
    return dump


@pytest.fixture
def packet(tmp_path, prepare_historical):
    dump = tmp_path / "dump.json"
    write_json(dump, generated_dump())
    bundle = tmp_path / "bundle"
    key = prepare_historical(dump, bundle, "synthetic")
    paths = (bundle / "custody/key.json", bundle / "reviewers/packet.json", tmp_path / "a.csv", tmp_path / "b.csv")
    for reviewer, path in zip(("reader-a", "reader-b"), paths[2:]):
        write_table(path, RATING_FIELDS, [{"review_id": review_id, "reviewer": reviewer, "step_1": 1, "step_2": 0,
                                          "step_3": 0, "step_4": 0, "note": ""} for review_id in key["entries"]])
    return dump, paths, key


def test_packet_excludes_private_fields_and_keeps_originals(packet):
    dump, paths, key = packet
    records = read_json(paths[1])["records"]
    assert len(records) == 18
    assert set(records[0]) == {"review_id", "statement", "skeleton", "answers"}
    assert "SIMULATION-COMMENT" not in paths[1].read_text() and "SIM001" not in paths[1].read_text()
    assert all(row["answers"][0] == "0" for row in records)
    assert "SIMULATION-COMMENT" in dump.read_text() and key["source_sha256"] == digest(dump)
    assert set(key["entries"]) == {row["review_id"] for row in records}
    assert (paths[1].parent / "packet.md").is_file()
    assert blind_blank('"BLIND-1" # identifying comment', {"BLIND-1"}) == ('"[redacted]"', True)


def test_adjudication_records_disagreement_and_uses_same_paired_sample(tmp_path, packet, historical_rubric):
    _, paths, key = packet
    review_id = next(case for case, record in key["entries"].items() if record["automatic_score"] == 25)
    rows = [{"review_id": case, "reviewer": "reader-b", "step_1": 0 if case == review_id else 1,
             "step_2": 0, "step_3": 0, "step_4": 0, "note": ""} for case in key["entries"]]
    paths[3].unlink()
    write_table(paths[3], RATING_FIELDS, rows)
    pending = tmp_path / "pending"
    assert resolve(*paths, pending, rubric=historical_rubric)["unresolved_cases"] == 1
    pending_path = pending / "results_PRIVATE.json"
    automatic, auto_flow = analyze.load_data(tmp_path, "synthetic", judgments_file=pending_path)
    adjudicated, flow = analyze.load_data(tmp_path, "synthetic", score_mode="adjudicated", judgments_file=pending_path)
    assert len(automatic) == len(adjudicated) == 3
    assert auto_flow == flow
    assert {row["disposition"] for row in flow} == {"included", "unresolved_adjudication"}
    assert len(analyze.load_data(tmp_path, "synthetic")[0]) == 6
    final = tmp_path / "final"
    judgment = tmp_path / "resolution.csv"
    write_table(judgment, RESOLUTION_FIELDS, [{"review_id": review_id, "step": "step_1", "resolver": "reader-c",
                                            "decision": 0, "reason": "Fixture resolution"}])
    assert resolve(*paths, final, judgment, rubric=historical_rubric)["unresolved_cases"] == 0
    record = read_json(final / "results_PRIVATE.json")["results"][review_id]
    assert (record["automatic_score"], record["adjudicated_score"]) == (25, 0)
    assert record["resolutions"]["step_1"]["reason"] == "Fixture resolution"
    complete_path = final / "results_PRIVATE.json"
    complete, flow = analyze.load_data(tmp_path, "synthetic", score_mode="adjudicated", judgments_file=complete_path)
    assert len(complete) == 6 and all(row["disposition"] == "included" for row in flow)

    partial = read_json(complete_path)
    partial["results"].pop(review_id)
    partial_path = tmp_path / "missing.json"
    write_json(partial_path, partial)
    remaining, flow = analyze.load_data(tmp_path, "synthetic", score_mode="adjudicated", judgments_file=partial_path)
    assert len(remaining) == 3
    assert {row["disposition"] for row in flow} == {"included", "missing_adjudication"}

    partial["release_id"] = "0" * 64
    partial_path.write_text(json.dumps(partial))
    with pytest.raises(ValueError, match="differs from the selected source, cohort, release or rubric"):
        analyze.load_data(tmp_path, "synthetic", score_mode="adjudicated", judgments_file=partial_path)


def test_refuses_same_reviewer_or_tampered_packet(tmp_path, packet, historical_rubric):
    _, (key, packet_path, a, _), _ = packet
    with pytest.raises(ValueError, match="Two independent"):
        resolve(key, packet_path, a, a, tmp_path / "out", rubric=historical_rubric)
    packet_path.write_text(packet_path.read_text() + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="frozen bundle"):
        resolve(key, packet_path, a, a, tmp_path / "out", rubric=historical_rubric)


def test_rejects_legacy_source(tmp_path, prepare_historical):
    dump_path = tmp_path / "raw.json"
    dump = generated_dump()
    for participant in dump["participants"]:
        participant["protocol_version"] = "legacy-unversioned"
    write_json(dump_path, dump)
    with pytest.raises(ValueError, match="No unaided submission"):
        prepare_historical(dump_path, tmp_path / "out", "synthetic")


def test_review_roster_counts_enrolled_session_without_an_attempt(tmp_path, prepare_historical):
    dump = generated_dump()
    session = {**dump["participants"][0], "session_key": "SYNTHETIC-NO-ATTEMPT", "status": "created"}
    dump["participants"].append(session)
    source = tmp_path / "dump.json"
    write_json(source, dump)
    key = prepare_historical(source, tmp_path / "packet", "synthetic")
    assert session["session_key"] in key["roster"]
    assert session["session_key"] not in {row["session_key"] for row in key["entries"].values()}


@pytest.mark.parametrize("material", ["content", "rubric", "texts"])
def test_rejects_changed_adjudication_materials(tmp_path, material, historical_texts, historical_content,
                                                prepare_historical):
    source = tmp_path / "dump.json"
    write_json(source, generated_dump())
    path = tmp_path / material
    if material == "content":
        data = read_json(historical_content)
        data[0]["statement"] += " Changed."
        write_json(path, data)
    elif material == "texts":
        data = read_json(historical_texts)
        data["questionnaire"]["title"] = "Changed"
        write_json(path, data)
    else:
        path.write_text(release.RUBRIC.read_text() + "\nChanged.\n")
    with pytest.raises(ValueError, match="Frozen task|frozen release rubric"):
        prepare_historical(source, tmp_path / "packet", "synthetic", **{material: path})
