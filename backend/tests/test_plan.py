import pytest

from backend.content import EXPECTED_PROBLEM_IDS
from backend.counterbalance import assign
from backend.plan import build_plan

BLOCK = ["version_intro", "training", "training", "prediction", "post_test", "post_test", "questionnaire"]
EXPECTED_TYPES = ["consent", "background", "guide", "tutorial"] + BLOCK + BLOCK + ["break"] + BLOCK + ["debrief", "done"]
OUTSIDE_BLOCKS = {"consent", "background", "guide", "tutorial", "break", "debrief", "done"}
PRE_PROBLEMS = {"tp_pre", "sw_pre", "ps_pre"}  # kept in problems.json, but no pre-test since v2


def test_step_sequence_is_exactly_the_spec():
    plan = build_plan(assign(1)[2])
    assert [step["type"] for step in plan] == EXPECTED_TYPES
    assert len(plan) == 28
    assert [step["index"] for step in plan] == list(range(28))


def test_every_step_has_the_same_keys():
    keys = {"index", "type", "block_index", "version", "subtopic", "problem_id", "time_limit_s"}
    assert all(set(step) == keys for step in build_plan(assign(1)[2]))


def test_block_steps_carry_the_assignment():
    blocks = assign(8)[2]  # order B, rotation 1
    plan = build_plan(blocks)
    for block_index, (version, subtopic) in enumerate(blocks, start=1):
        steps = [step for step in plan if step["block_index"] == block_index]
        assert [step["type"] for step in steps] == BLOCK
        assert all(step["version"] == version and step["subtopic"] == subtopic for step in steps)
    for step in plan:
        if step["type"] in OUTSIDE_BLOCKS:
            assert step["block_index"] is None and step["version"] is None


def test_problem_ids_follow_the_subtopics():
    plan = build_plan(assign(7)[2])  # order A, rotation 1: sliding_window, prefix_sums, two_pointers
    problem_ids = [step["problem_id"] for step in plan if step["problem_id"]]
    assert problem_ids == [
        "tutorial",
        "sw_train1", "sw_train2", "sw_post1", "sw_post2",
        "ps_train1", "ps_train2", "ps_post1", "ps_post2",
        "tp_train1", "tp_train2", "tp_post1", "tp_post2",
    ]


def test_only_problem_steps_have_a_problem():
    problem_types = {"tutorial", "training", "post_test"}
    for step in build_plan(assign(1)[2]):
        assert (step["problem_id"] is not None) == (step["type"] in problem_types)


def test_every_study_problem_except_the_pre_tests_is_used_exactly_once():
    for n in range(1, 19):
        problem_ids = [step["problem_id"] for step in build_plan(assign(n)[2]) if step["problem_id"]]
        assert sorted(problem_ids) == sorted(set(EXPECTED_PROBLEM_IDS) - PRE_PROBLEMS)


def test_time_limits():
    limits = {step["type"]: step["time_limit_s"] for step in build_plan(assign(1)[2])}
    assert limits == {
        "consent": None,
        "background": None,
        "guide": None,
        "tutorial": 120,
        "version_intro": None,
        "training": 180,
        "prediction": None,
        "post_test": 120,
        "questionnaire": None,
        "break": 120,
        "debrief": None,
        "done": None,
    }


def test_time_scale_shortens_every_timer():
    plan = build_plan(assign(1)[2], time_scale=0.1)
    limits = {step["type"]: step["time_limit_s"] for step in plan if step["time_limit_s"] is not None}
    assert limits == pytest.approx({"tutorial": 12, "training": 18, "post_test": 12, "break": 12})
