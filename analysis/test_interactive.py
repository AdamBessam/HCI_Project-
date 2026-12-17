import math
from itertools import product

import pytest

from analysis import analyze, interactive, mcq_diagnostics, mcq_release, release
from analysis.allocation import mcq_schedule


@pytest.mark.parametrize("value", [True, False, -1, 9, 6.0, 3.5, "6", None])
def test_prediction_requires_count(value):
    with pytest.raises(ValueError):
        interactive.prediction({"predicted_correct": value})


def test_half_points_and_missing():
    for k in range(9):
        assert interactive.prediction({"predicted_correct": k}) == (k, 12.5 * k)
    with pytest.raises(ValueError):
        interactive.prediction({"predicted": 6})
    response = dict(step_type="prediction", block_index=1, data={"predicted_correct": 5})
    block = dict(block_index=1, predicted_correct=5, predicted=62.5)
    interactive.validate_responses([response], [block])
    with pytest.raises(ValueError, match="disagrees"):
        interactive.validate_responses([response], [dict(block, predicted=63)])


def test_branch_and_missing_step():
    blocks = [dict(session_key="s", protocol_version=interactive.PROTOCOL, subtopic="compression",
                   block_index=i, help_log_valid=True, help_requests=2 - i) for i in (1, 2)]
    data = dict(part1_branch="opened", part2_branch="not_opened", part2_no_hint_reason="unclear")
    interactive.validate_explanations(data, blocks)
    for extra in ({"part1_branch": "unknown"}, {"part2_hint_reason": "start"},
                  {"part1_hint_reason": "yes"}, {"comment": "x" * 501}):
        with pytest.raises(ValueError):
            interactive.validate_explanations({**data, **extra}, blocks)
    interactive.add_context(blocks, [])
    assert blocks[0]["hint_branch"] == "missing_step"
    interactive.add_context(blocks, [dict(session_key="s", block_index=None, step_type="explanations", data=data)])
    assert blocks[0]["hint_branch"] == "opened" and blocks[0]["hint_reason_code"] is None
    assert blocks[1]["hint_reason_code"] == "unclear"
    blocks[1]["help_log_valid"] = False
    with pytest.raises(ValueError):
        interactive.validate_explanations(dict(data, part2_branch="unknown"), blocks)


def test_exercise_revisit_and_timeout():
    attempt = dict(session_key="s", block_index=1, role="train", step_index=5, problem_id="training",
                   submit_reason="timeout", started_at_ms=1000, submitted_at_ms=181000)
    blocks = {("s", 1): dict(version="learner", subtopic="compression", help_log_valid=True)}
    reveal = dict(session_key="s", step_index=5, type="help_requested", id=1, ts_server=2500,
                  payload={"level_shown": 4})
    revisit = dict(reveal, id=2, type="hint_revisited")
    row, = mcq_diagnostics.exercise_rows([attempt], [revisit, reveal], blocks)
    assert (row["first_s"], row["direct_solution"], row["solution_to_end_s"], row["revisits"]) == (1.5, True, 178.5, 1)
    row, = mcq_diagnostics.exercise_rows([attempt], [], blocks)
    assert row["any_reveal"] is False and row["first_s"] is None
    blocks["s", 1]["help_log_valid"] = False
    row, = mcq_diagnostics.exercise_rows([attempt], [], blocks)
    assert row["any_reveal"] is None


def test_allocation_intercept_and_sparse_design():
    blocks = []
    for i, (order, rotation) in enumerate(product("ABCD", range(4))):
        pair = mcq_release.allocation(order, rotation, interactive.PROTOCOL)
        for period, (version, domain, pre, post) in enumerate(pair, 1):
            gain = 5 * (version == "system") + 10 * (domain == "compression") + 3 * period + 4 * (pre == "X")
            blocks.append(dict(session_key=i, version=version, subtopic=domain, pre_form=pre,
                               block_index=period, learning_gain=gain))
    assert mcq_diagnostics.allocation_check(blocks)["estimate"] == pytest.approx(5)
    assert mcq_diagnostics.allocation_check(blocks[2:])["estimate"] is None
    sparse = [dict(b, session_key=i // 2) for i, b in enumerate(blocks[:2] * 16)]
    assert mcq_diagnostics.allocation_check(sparse)["estimate"] is None
    blocks[0]["learning_gain"] += 8
    fit = mcq_diagnostics.allocation_check(blocks)
    assert fit["ci_low"] < 5.5 < fit["ci_high"]
    assert all("compression" in str(row) for row in mcq_schedule(4, protocol=interactive.PROTOCOL))


def test_interactive_release_and_isolation():
    keys = {}
    for domain in interactive.DOMAINS:
        for phase, form, page in product(("pre", "post"), "XY", (1, 2)):
            keys[f"{domain}_{phase}_{form}_page{page}"] = [[f"{form}_{page}_{i}", "B"] for i in range(4)]
        for exercise in (1, 2):
            keys[f"{domain}_train{exercise}"] = [["item", "A"]]
    limits = dict(mcq_release.MCQ_TIME_LIMITS)
    untimed = "consent background reference_intro version_intro prediction questionnaire explanations debrief done"
    commit, digest = "a" * 40, "b" * 64
    provenance = dict(protocol_version=interactive.PROTOCOL, schema_version=interactive.SCHEMA,
                      measurement_version=interactive.MEASUREMENT, objective_keys=keys,
                      build=dict(commit=commit, checkout_dirty=False, scoring_implementation=mcq_release.SCORER,
                                 scoring_sha256=digest, frontend=dict(commit=commit, checkout_dirty=False,
                                                                      artifact_sha256=digest)),
                      content=dict(domain_banks_sha256=digest, participant_texts_sha256=digest),
                      runtime=dict(time_scale=1, integrity_away_limit_s=2, base_time_limits_s=limits,
                                   effective_time_limits_s={**limits, **dict.fromkeys(untimed.split())},
                                   hint_cooldown=None, training_extensions=False, manipulation_check=True))
    assert release.release_invariants(provenance, interactive.MEASUREMENT) == provenance
    for extra in (dict(schema_version=mcq_release.SCHEMA), dict(measurement_version=mcq_release.MEASUREMENT),
                  dict(runtime=dict(provenance["runtime"], hint_cooldown=2))):
        with pytest.raises(ValueError):
            release.release_invariants({**provenance, **extra}, interactive.MEASUREMENT)
    dump = dict(participants=[dict(session_key="old", is_pilot=False, data_origin="recorded",
                                   protocol_version=mcq_release.PROTOCOL)], attempts=[], blocks=[],
                step_responses=[], events=[], quiz_items=[])
    with pytest.raises(release.ReleaseError):
        release.validate_cohort(dump, {"experiment": provenance}, "real")


def test_timing_sensitivity_excludes_pair_with_one_blank():
    blocks = [dict(session_key="s", block_index=i, protocol_version=mcq_release.PROTOCOL,
                   version=v, time_gain_s=i) for i, v in enumerate(("system", "learner"), 1)]
    items = [dict(session_key="s", block_index=i, role=role, option_id="A")
             for i, role, _ in product((1, 2), ("pre", "post"), range(8))]
    items[0]["option_id"] = ""
    mcq_diagnostics.add_diagnostics(dict(quiz_items=items, events=[], attempts=[], step_responses=[]), blocks)
    assert blocks[0]["pre_omissions"] == 1
    assert len(analyze.by_participant(blocks, "time_gain_s", analyze.CENTRAL_PAIR)) == 1
    assert analyze.answered_timing(blocks) == {"n": 0, "mean_difference": None}


def test_reason_denominators():
    blocks = [
        dict(block_index=1, version="system", hint_branch="not_opened", hint_reason_code=None, preference="equal"),
        dict(block_index=2, version="learner", hint_branch="opened", hint_reason_code="start"),
        dict(block_index=1, version="learner", hint_branch="opened", hint_reason_code=None, preference=None),
        dict(block_index=2, version="system", hint_branch="unknown", hint_reason_code=None),
    ]
    rows = {(r["group"], r["code"]): r for r in interactive.explanation_counts(blocks)}
    assert rows["opened", "start"]["group_total"] == 2
    assert rows["not_opened", "skipped"]["group_total"] == 1
    assert rows["preference", "equal"]["group_total"] == 2
    assert rows["coverage", "unknown"]["n"] == 1


def test_unknown_lesson_mode_and_second_comment():
    for step, data in [("reference_intro", {"ready": True, "lesson_motion": {"first": "watched"}}),
                       ("debrief", {"comment": "duplicate"})]:
        with pytest.raises(ValueError):
            interactive.validate_responses([dict(step_type=step, data=data)], [])


def test_constant_effect_has_no_interval():
    blocks = [dict(session_key=i, version=version, learning_gain=0, gap=0, time_gain_s=0, perceived_control=4)
              for i, version in product(range(2), analyze.CENTRAL_PAIR)]

    for result in analyze.mcq_tests(blocks)[:-1]:
        assert result["mean_difference"] == 0
        assert all(math.isnan(result[key]) for key in ("ci_low", "ci_high", "p"))
