import pytest

from analysis.adjudicate import (CONTENT, RATING_FIELDS, RESOLUTION_FIELDS, blind_blank, digest, prepare, read_json,
                                 resolve, sensitivity, write_json, write_table)


def generated_dump(version="paper-aligned-v1"):
    sessions, attempts, blocks = [], [], []
    for number in range(1, 3):
        key = {"session_key": f"SYNTHETIC-{number}", "protocol_version": version, "data_origin": "synthetic", "is_pilot": False}
        plan = []
        for i, (prefix, arm) in enumerate((("tp", "answer_first"), ("sw", "system"), ("ps", "learner")), 1):
            blocks.append({**key, "block_index": i, "session_complete": True})
            for suffix in ("pre", "post1", "post2"):
                role = "pre" if suffix == "pre" else "post"
                problem_id = f"{prefix}_{suffix}"
                plan.append({"index": len(plan), "type": f"{role}_test", "version": arm, "block_index": i, "problem_id": problem_id})
                attempts.append({**key, "id": len(attempts), "block_index": i, "step_index": plan[-1]["index"], "role": role,
                                 "problem_id": problem_id, "answers": ["0 # SIMULATION-COMMENT", "", "", ""],
                                 "step_results": [True, False, False, False], "score": 25,
                                 "full_program_passed": False, "needs_review": False})
        sessions.append({**key, "participant_code": f"BLIND-{number}", "status": "completed", "plan": plan})
    return {"sha256": {"content/problems.json": digest(CONTENT)}, "participants": sessions, "attempts": attempts, "blocks": blocks}


@pytest.fixture
def packet(tmp_path):
    dump = tmp_path / "invented.json"
    write_json(dump, generated_dump())
    bundle = tmp_path / "bundle"
    key = prepare(dump, bundle, "synthetic")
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
    assert "SIMULATION-COMMENT" not in paths[1].read_text() and "BLIND-" not in paths[1].read_text()
    assert all(row["answers"][0] == "0" for row in records)
    assert "SIMULATION-COMMENT" in dump.read_text() and key["source_sha256"] == digest(dump)
    assert set(key["entries"]) == {row["review_id"] for row in records}
    assert (paths[1].parent / "packet.md").is_file()
    assert blind_blank('"BLIND-1" # identifying comment', {"BLIND-1"}) == ('"[redacted]"', True)


def test_adjudication_records_disagreement_and_uses_same_paired_sample(tmp_path, packet):
    _, paths, key = packet
    review_id = next(iter(key["entries"]))
    rows = [{"review_id": case, "reviewer": "reader-b", "step_1": 0 if case == review_id else 1,
             "step_2": 0, "step_3": 0, "step_4": 0, "note": ""} for case in key["entries"]]
    paths[3].unlink()
    write_table(paths[3], RATING_FIELDS, rows)
    pending = tmp_path / "pending"
    assert resolve(*paths, pending)["unresolved_cases"] == 1
    assert sensitivity(pending / "results_PRIVATE.json", tmp_path / "partial")["paired sessions"] == 1
    final = tmp_path / "final"
    judgment = tmp_path / "resolution.csv"
    write_table(judgment, RESOLUTION_FIELDS, [{"review_id": review_id, "step": "step_1", "resolver": "reader-c",
                                            "decision": 0, "reason": "Fixture resolution"}])
    assert resolve(*paths, final, judgment)["unresolved_cases"] == 0
    record = read_json(final / "results_PRIVATE.json")["results"][review_id]
    assert (record["automatic_score"], record["adjudicated_score"]) == (25, 0)
    assert record["resolutions"]["step_1"]["reason"] == "Fixture resolution"
    assert sensitivity(final / "results_PRIVATE.json", tmp_path / "paired")["paired sessions"] == 2


def test_refuses_same_reviewer_or_tampered_packet(tmp_path, packet):
    _, (key, packet_path, a, _), _ = packet
    with pytest.raises(ValueError, match="Two independent"):
        resolve(key, packet_path, a, a, tmp_path / "out")
    packet_path.write_text(packet_path.read_text() + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="frozen bundle"):
        resolve(key, packet_path, a, a, tmp_path / "out")


def test_rejects_bad_content_fingerprint_or_legacy_source(tmp_path):
    dump_path = tmp_path / "raw.json"
    dump = generated_dump("legacy-unversioned")
    write_json(dump_path, dump)
    with pytest.raises(ValueError, match="No unaided submission"):
        prepare(dump_path, tmp_path / "out", "synthetic")
    dump_path.unlink()
    dump["sha256"]["content/problems.json"] = "different"
    write_json(dump_path, dump)
    with pytest.raises(ValueError, match="content fingerprint"):
        prepare(dump_path, tmp_path / "out", "synthetic")


def test_sensitivity_counts_enrolled_session_without_an_attempt(tmp_path):
    dump = generated_dump()
    session = {**dump["participants"][0], "session_key": "SYNTHETIC-NO-ATTEMPT", "status": "created"}
    dump["participants"].append(session)
    source = tmp_path / "dump.json"
    write_json(source, dump)
    key = prepare(source, tmp_path / "packet", "synthetic")
    assert session["session_key"] in key["roster"]
    assert session["session_key"] not in {row["session_key"] for row in key["entries"].values()}
