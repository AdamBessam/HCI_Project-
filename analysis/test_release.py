"""Release isolation and adjudicated outcome checks on invented records."""

import math
import copy

import pytest

from analysis import analyze, release, simulate
from analysis.adjudicate import RATING_FIELDS, resolve, write_json, write_table


@pytest.fixture(autouse=True)
def historical_topics(monkeypatch):
    """These checks use the frozen historical release, whose content has the earlier topics."""
    original = simulate.simulate
    monkeypatch.setattr(simulate, "simulate",
                        lambda n, seed=1, topics=simulate.LEGACY_SUBTOPICS: original(n, seed, topics))


@pytest.fixture
def study(tmp_path):
    manifest = release.load_manifest()
    dump = simulate.snapshot(*simulate.simulate(6, seed=3), manifest)
    return tmp_path / "dump.json", dump, manifest


@pytest.mark.parametrize(("field", "message"), [
    ("scorer_release", "build.scoring_implementation"),
    ("scoring_sha256", "build.scoring_sha256"),
    ("problems_sha256", "content.problems_sha256"),
    ("hidden_tests_sha256", "content.hidden_tests_sha256"),
    ("hints_sha256", "content.hints_sha256"),
    ("questionnaire_sha256", "content.questionnaire_sha256"),
    ("participant_texts_sha256", "content.participant_texts_sha256"),
    ("timing", "runtime.base_time_limits_s.post_test"),
])
def test_both_tools_reject_mixed_releases_unless_explicitly_selected(study, field, message, prepare_historical):
    source, dump, manifest = study
    participant = dump["participants"][1]
    provenance = participant["provenance"]
    key = participant["session_key"]
    if field == "scorer_release":
        provenance["build"]["scoring_implementation"] = "blank-substitution-v1"
        for attempt in dump["attempts"]:
            if attempt["session_key"] == key:
                attempt["scorer_version"] = "blank-substitution-v1"
    elif field == "timing":
        runtime = provenance["runtime"]
        runtime["base_time_limits_s"]["post_test"] = runtime["effective_time_limits_s"]["post_test"] = 121
        for step in participant["plan"]:
            if step["type"] == "post_test":
                step["time_limit_s"] = 121
        provenance["plan_sha256"] = release.canonical_hash(participant["plan"])
    else:
        section = "build" if field == "scoring_sha256" else "content"
        provenance[section][field] = "0" * 64
    write_json(source, dump)

    with pytest.raises(release.ReleaseError) as rejected_analysis:
        analyze.load_data(source.parent, "synthetic", manifest=manifest)
    with pytest.raises(release.ReleaseError) as rejected_review:
        prepare_historical(source, source.parent / "review", "synthetic", manifest=manifest)
    assert rejected_review.value.flow == rejected_analysis.value.flow
    rejected = [row for row in rejected_analysis.value.flow if row["release_status"] == "rejected"]
    assert [row["session_key"] for row in rejected] == [key] and message in rejected[0]["release_detail"]

    blocks, flow = analyze.load_data(source.parent, "synthetic", manifest=manifest, exclude_other_releases=True)
    bundle = prepare_historical(source, source.parent / "review", "synthetic", manifest=manifest, exclude_other_releases=True)
    assert len(blocks) == 15 and len(bundle["entries"]) == 30
    assert flow[1]["disposition"] == bundle["release_flow"][1]["release_status"] == "other_release"
    assert message in flow[1]["release_detail"]


@pytest.mark.parametrize(("field", "message"), [
    ("missing_provenance", "Missing session-time provenance"),
    ("malformed_provenance", "Invalid hints_sha256 fingerprint"),
    ("unlabelled_pilot", "pilot status"),
    ("attempt_scorer", "scorer version disagrees"),
    ("attempt_steps", "malformed raw grading evidence"),
    ("missing_protocol", "Missing explicit protocol version"),
    ("plan_digest", "Participant plan fingerprint disagrees"),
    ("measurement", "Block measurement version disagrees"),
])
def test_inconsistent_source_cannot_be_opted_out(study, field, message, prepare_historical):
    source, dump, manifest = study
    participant = dump["participants"][0]
    if field == "missing_provenance":
        participant.pop("provenance")
        dump.update(sha256=manifest["experiment"]["build"], runtime=manifest["experiment"]["runtime"])
    elif field == "malformed_provenance":
        participant["provenance"]["content"]["hints_sha256"] = "invalid"
    elif field == "unlabelled_pilot":
        participant.pop("is_pilot")
    elif field == "attempt_scorer":
        dump["attempts"][0]["scorer_version"] = "blank-substitution-v1"
    elif field == "attempt_steps":
        dump["attempts"][0]["step_results"] = [True]
    elif field == "missing_protocol":
        participant.pop("protocol_version")
    elif field == "plan_digest":
        participant["provenance"]["plan_sha256"] = "0" * 64
    elif field == "measurement":
        dump["blocks"][0]["measurement_version"] = "legacy-unversioned"
    write_json(source, dump)
    with pytest.raises(release.ReleaseError, match=message):
        analyze.load_data(source.parent, "synthetic", manifest=manifest, exclude_other_releases=True)
    with pytest.raises(release.ReleaseError, match=message):
        prepare_historical(source, source.parent / "review", "synthetic", manifest=manifest, exclude_other_releases=True)


def test_homogeneous_release_accepts_assignment_variation(tmp_path, prepare_historical):
    source = tmp_path / "dump.json"
    manifest = release.load_manifest()
    dump = simulate.snapshot(*simulate.simulate(18, seed=3), manifest)
    assert len({p["order_letter"] for p in dump["participants"]}) == 6
    assert len({p["rotation"] for p in dump["participants"]}) == 3
    assert len({p["provenance"]["plan_sha256"] for p in dump["participants"]}) == 18
    write_json(source, dump)
    blocks, flow = analyze.load_data(source.parent, "synthetic", manifest=manifest)
    assert len(blocks) == 54
    assert all(row["disposition"] == "included" for row in flow)
    assert len(prepare_historical(source, source.parent / "review", "synthetic", manifest=manifest)["entries"]) == 108  # 18 sessions x 3 blocks x (1 pre + 1 post)


@pytest.mark.parametrize("seconds", [30, 20])  # HINT_COOLDOWN_SECONDS
@pytest.mark.parametrize("conditions", [["system", "learner"], ["system"], []])  # the three R01 options
def test_cooldown_provenance_cannot_be_pooled_with_the_historical_release(study, prepare_historical, conditions,
                                                                          seconds):
    source, dump, historical = study
    amendment = copy.deepcopy(historical)
    experiment = amendment["experiment"]
    experiment["schema_version"] = release.COOLDOWN_PROVENANCE_VERSION
    experiment["runtime"]["hint_cooldown"] = {
        "policy": "elapsed-since-revelation-v1", "base_interval_ms": seconds * 1000,
        "effective_interval_ms": seconds * 1000, "conditions": conditions,
    }
    manifest_path = source.parent / "amendment.json"
    write_json(manifest_path, amendment)
    assert release.load_manifest(manifest_path) == amendment
    assert release.canonical_hash(historical) != release.canonical_hash(amendment)
    participant = dump["participants"][0]
    participant["provenance_status"] = experiment["schema_version"]
    participant["provenance"]["schema_version"] = experiment["schema_version"]
    participant["provenance"]["runtime"]["hint_cooldown"] = experiment["runtime"]["hint_cooldown"]
    write_json(source, dump)

    for selected in (historical, amendment):
        with pytest.raises(release.ReleaseError, match=r"runtime.hint_cooldown"):
            analyze.load_data(source.parent, "synthetic", manifest=selected)
        with pytest.raises(release.ReleaseError, match=r"runtime.hint_cooldown"):
            prepare_historical(source, source.parent / "review", "synthetic", manifest=selected)
    blocks, _ = analyze.load_data(source.parent, "synthetic", manifest=amendment, exclude_other_releases=True)
    assert len(blocks) == 3
    packet = prepare_historical(source, source.parent / "review", "synthetic", manifest=amendment, exclude_other_releases=True)
    assert len(packet["entries"]) == 6

    for name, broken in [("missing", None), ("too-long", 70_000), ("not-whole-seconds", 20_500)]:
        if broken is None:
            del participant["provenance"]["runtime"]["hint_cooldown"]
        else:
            participant["provenance"]["runtime"]["hint_cooldown"] = {
                "policy": "elapsed-since-revelation-v1", "base_interval_ms": broken,
                "effective_interval_ms": broken, "conditions": conditions}
        malformed = source.parent / f"malformed-{name}"
        malformed.mkdir()
        write_json(malformed / "dump.json", dump)
        with pytest.raises(release.ReleaseError, match="Invalid or missing hint cooldown policy"):
            analyze.load_data(malformed, "synthetic", manifest=historical, exclude_other_releases=True)


def test_freeze_is_reproducible_without_copying_session_fields(study, historical_texts, historical_content,
                                                              historical_rubric):
    _, dump, manifest = study
    participant = dump["participants"][0]
    participant.update(data_origin="recorded", is_pilot=True)
    participant["provenance"]["is_pilot"] = True
    frozen = release.freeze(dump, participant["session_key"], texts=historical_texts, content=historical_content,
                            rubric=historical_rubric)
    assert frozen == manifest
    assert "plan_sha256" not in str(manifest) and "is_pilot" not in str(manifest)


def test_freeze_rejects_an_accelerated_rehearsal(study):
    _, dump, _ = study
    participant = dump["participants"][0]
    participant.update(data_origin="recorded", is_pilot=True, time_scale=0.1)
    provenance = participant["provenance"]
    provenance["is_pilot"] = True
    runtime = provenance["runtime"]
    runtime["time_scale"] = 0.1
    for step in participant["plan"]:
        if step["time_limit_s"] is not None:
            step["time_limit_s"] *= 0.1
            runtime["effective_time_limits_s"][step["type"]] = step["time_limit_s"]
    provenance["plan_sha256"] = release.canonical_hash(participant["plan"])
    with pytest.raises(ValueError, match="full-duration technical rehearsal"):
        release.freeze(dump, participant["session_key"])


def test_adjudicated_scores_reach_all_outcomes_without_changing_training_or_exposure(tmp_path, prepare_historical,
                                                                                    historical_rubric):
    dump = simulate.snapshot(*simulate.simulate(18, seed=3))
    source = tmp_path / "dump.json"
    write_json(source, dump)
    frozen = tmp_path / "review"
    key = prepare_historical(source, frozen, "synthetic")
    blocks = {(b["session_key"], b["block_index"]): b for b in dump["blocks"]}
    original = copy.deepcopy(dump)
    ratings = []
    for review_id, record in key["entries"].items():
        block = blocks[record["session_key"], record["block_index"]]
        exposure = int(2 * block["full_solution_share"])
        if block["version"] == "system":
            pre, post1, post2 = exposure, 4, 3
        elif block["version"] == "learner":
            pre, post1, post2 = 4 - exposure, 0, 1
        else:
            pre, post1, post2 = 2, 1, 3
        earned = pre if record["role"] == "pre" else post1
        ratings.append({"review_id": review_id, "note": "",
                        **{step: int(i < earned) for i, step in enumerate(RATING_FIELDS[2:6])}})
    for reviewer in ("a", "b"):
        write_table(tmp_path / f"{reviewer}.csv", RATING_FIELDS, [{**r, "reviewer": reviewer} for r in ratings])
    out = tmp_path / "resolved"
    summary = resolve(frozen / "custody/key.json", frozen / "reviewers/packet.json",
                      tmp_path / "a.csv", tmp_path / "b.csv", out, rubric=historical_rubric)
    assert summary["cases"] == 108
    judgments = out / "results_PRIVATE.json"
    automatic, auto_flow = analyze.load_data(tmp_path, "synthetic", judgments_file=judgments)
    reviewed, flow = analyze.load_data(tmp_path, "synthetic", score_mode="adjudicated", judgments_file=judgments)
    assert len(automatic) == len(reviewed) == 54 and flow == auto_flow
    for row in reviewed:
        raw = blocks[row["session_key"], int(row["block_index"])]
        exposure = int(2 * raw["full_solution_share"])
        pre, post1, post2 = {"system": (25 * exposure, 100, 75), "learner": (100-25 * exposure, 0, 25),
                             "answer_first": (50, 25, 75)}[row["version"]]
        post = post1  # one post-test per block since 16 Dec 2026
        gap = raw["predicted"] - post
        assert [row[f] for f in ("pre_score", "post1_score", "post_score", "learning_gain",
                                 "matched_learning_gain", "gap", "absolute_gap")] == [
            pre, post1, post, post-pre, post1-pre, gap, abs(gap),
        ] and math.isnan(row["post2_score"])

        for preserved in ("train_score", "full_solution_share", "help_requests", "predicted", "perceived_control", "manip_check"):
            assert row[preserved] == raw[preserved]
        assert row["unaided_score_source"] == "adjudicated" and row["training_score_source"] == "automatic"
    tests = analyze.run_tests(reviewed)
    assert tests[0]["n"] == 18
    assert tests[1]["effect_size"] == tests[4]["effect_size"] == 1
    assert tests[7]["effect_size"] == pytest.approx(-1)
    assert tests[8]["effect_size"] == pytest.approx(1)
    assert tests[10]["effect_size"] == pytest.approx(1)
    assert tests[11]["effect_size"] == pytest.approx(-1)
    assert tests[14]["effect_size"] < -.9
    assert analyze.run_tests(automatic)[1]["effect_size"] != tests[1]["effect_size"]
    assert dump == original
