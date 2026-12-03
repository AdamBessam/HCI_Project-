"""blocks.csv metrics (SPEC §11) on a hand-made fake session, without a database.

Participant P01, order A, rotation 0. Plan step indexes (see plan.build_plan; no pre-test since v2):
    block 1 answer_first / two_pointers:   training 4 and 5,   prediction 6,  post 7 and 8,   questionnaire 9
    block 2 system       / sliding_window: training 11 and 12, prediction 13, post 14 and 15, questionnaire 16
    block 3 learner      / prefix_sums:    training 19 and 20, prediction 21, post 22 and 23, questionnaire 24

v2 step A: pre_score, gain and time_pre_s are always empty (removed in step C).
"""

import itertools

import pytest

from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS, block_rows, perceived_control, solved_count
from backend.models import Attempt, Event, Participant, StepResponse
from backend.plan import build_plan
from backend.questionnaires import control_items

event_ids = itertools.count(1)


def make_participant():
    blocks = blocks_for("A", 0)
    return Participant(
        id=1, number=1, code="P01", token="t", order_letter="A", rotation=0,
        blocks=[list(block) for block in blocks], plan=build_plan(blocks), created_at_ms=0,
    )


def attempt(step, block, role, score, seconds, override=None, needs_review=False):
    return Attempt(
        participant_id=1, step_index=step, block_index=block, problem_id=f"problem_{step}", role=role,
        answers=["a", "b", "c", "d"], step_results=[False] * 4, score=score, override_score=override,
        full_program_passed=False, needs_review=needs_review, submit_reason="submit",
        started_at_ms=1_000_000, submitted_at_ms=1_000_000 + seconds * 1000,
    )


def event(event_type, step, block, ts_server, ts_client=None, **payload):
    return Event(
        id=next(event_ids), participant_id=1, type=event_type, step_index=step, block_index=block,
        ts_server=ts_server, ts_client=ts_client, payload=payload,
    )


def response(step_type, block, **data):
    return StepResponse(
        participant_id=1, step_index=0, step_type=step_type, block_index=block, data=data,
        started_at_ms=0, submitted_at_ms=0,
    )


ATTEMPTS = [
    # block 1: post 2 was flagged for review and the experimenter overrode 75 -> 100 (so it counts as solved)
    attempt(4, 1, "train", 100, 60),
    attempt(5, 1, "train", 75, 90),
    attempt(7, 1, "post", 50, 120),
    attempt(8, 1, "post", 75, 110, override=100, needs_review=True),
    # block 2: both post-test problems solved; post 2 still needs review (no override)
    attempt(11, 2, "train", 50, 180),
    attempt(12, 2, "train", 25, 170),
    attempt(14, 2, "post", 100, 100),
    attempt(15, 2, "post", 100, 90, needs_review=True),
    # block 3: post 2 was skipped (no attempt)
    attempt(19, 3, "train", 25, 180),
    attempt(20, 3, "train", 100, 150),
    attempt(22, 3, "post", 100, 120),
]

EVENTS = [
    # block 1 (answer_first): help on the first problem only, 12 s after it was shown
    event("problem_shown", 4, 1, ts_server=50_000, ts_client=10_000),
    event("help_requested", 4, 1, ts_server=63_000, ts_client=22_000, mode="answer_first", level_shown=4),
    event("problem_shown", 5, 1, ts_server=70_000, ts_client=30_000),
    # block 2 (system): levels 1-4 on the first problem (first after 5 s), level 1 on the second (after 30 s)
    event("problem_shown", 11, 2, ts_server=0, ts_client=100_000),
    event("help_requested", 11, 2, ts_server=0, ts_client=105_000, mode="system", level_shown=1),
    event("help_requested", 11, 2, ts_server=0, ts_client=120_000, mode="system", level_shown=2),
    event("help_requested", 11, 2, ts_server=0, ts_client=130_000, mode="system", level_shown=3),
    event("help_requested", 11, 2, ts_server=0, ts_client=150_000, mode="system", level_shown=4),
    event("problem_shown", 12, 2, ts_server=0, ts_client=300_000),
    event("help_requested", 12, 2, ts_server=0, ts_client=330_000, mode="system", level_shown=1),
    # block 3 (learner): first problem jumps straight to 4 (problem_shown lost: server clock from step_started, 8 s);
    # second problem opens 3 then 4 (4 s after it was shown)
    event("step_started", 19, 3, ts_server=500_000),
    event("help_requested", 19, 3, ts_server=508_000, ts_client=999, mode="learner", level_shown=4),
    event("problem_shown", 20, 3, ts_server=0, ts_client=700_000),
    event("help_requested", 20, 3, ts_server=0, ts_client=704_000, mode="learner", level_shown=3),
    event("help_requested", 20, 3, ts_server=0, ts_client=710_000, mode="learner", level_shown=4),
]

RESPONSES = [
    response("prediction", 1, predicted=2),
    response("questionnaire", 1, pc_1=6, pc_2=2, pc_3=5, manip_check=2),
    response("prediction", 2, predicted=1),
    response("questionnaire", 2, pc_1=3, pc_2=6, pc_3=4),  # answered with ASK_MANIP_CHECK=false
    response("prediction", 3, predicted=0),
    # block 3: questionnaire skipped
]

ASSIGNMENT = {"participant_code": "P01", "number": 1, "order_letter": "A", "rotation": 0}
NO_PRE_TEST = {"pre_score": None, "gain": None, "time_pre_s": None}


@pytest.fixture
def rows():
    return block_rows(make_participant(), ATTEMPTS, RESPONSES, EVENTS)


def test_one_row_per_block_with_the_spec_columns(rows):
    assert len(rows) == 3
    assert all(list(row) == BLOCK_COLUMNS for row in rows)


def test_block_1_answer_first(rows):
    assert rows[0] == {
        **ASSIGNMENT, "block_index": 1, "version": "answer_first", "subtopic": "two_pointers", **NO_PRE_TEST,
        "train_score": 87.5, "post_score": 75.0, "post_solved": 1,  # post uses the override: (50 + 100) / 2
        "full_solution_share": 0.5, "jumped_to_solution_count": 1, "highest_level_max": 4, "help_requests": 1,
        "time_to_first_help_s": 12.0,
        "predicted": 2, "gap": 1,
        "perceived_control": 5.667,  # (6 + (8 - 2) + 5) / 3: pc_2 is reversed in texts.json
        "manip_check": 2,
        "time_train_s": 150.0, "time_post_s": 230.0,
        "needs_review": False,  # the flagged attempt has an override
    }


def test_block_2_system(rows):
    assert rows[1] == {
        **ASSIGNMENT, "block_index": 2, "version": "system", "subtopic": "sliding_window", **NO_PRE_TEST,
        "train_score": 37.5, "post_score": 100.0, "post_solved": 2,
        "full_solution_share": 0.5, "jumped_to_solution_count": 0, "highest_level_max": 4, "help_requests": 5,
        "time_to_first_help_s": 17.5,  # mean of 5 s and 30 s
        "predicted": 1, "gap": -1,
        "perceived_control": 3.0, "manip_check": None,  # (3 + 2 + 4) / 3; no manipulation check asked
        "time_train_s": 350.0, "time_post_s": 190.0,
        "needs_review": True,
    }


def test_block_3_learner_with_skipped_steps(rows):
    assert rows[2] == {
        **ASSIGNMENT, "block_index": 3, "version": "learner", "subtopic": "prefix_sums", **NO_PRE_TEST,
        "train_score": 62.5, "post_score": 100.0,  # only one post-test problem
        "post_solved": None,  # a skipped problem must not count as unsolved
        "full_solution_share": 1.0, "jumped_to_solution_count": 1, "highest_level_max": 4, "help_requests": 3,
        "time_to_first_help_s": 6.0,  # mean of 8 s (server clock) and 4 s (browser clock)
        "predicted": 0, "gap": None, "perceived_control": None, "manip_check": None,
        "time_train_s": 330.0, "time_post_s": 120.0,
        "needs_review": False,
    }


def test_block_without_help():
    attempts = [attempt(4, 1, "train", 50, 60), attempt(5, 1, "train", 50, 60)]
    row = block_rows(make_participant(), attempts, [], [event("problem_shown", 4, 1, ts_server=0, ts_client=0)])[0]
    assert (row["full_solution_share"], row["jumped_to_solution_count"], row["highest_level_max"]) == (0.0, 0, 0)
    assert (row["help_requests"], row["time_to_first_help_s"]) == (0, None)


def test_session_without_data_gives_empty_cells():
    rows = block_rows(make_participant(), [], [], [])
    for row in rows:
        for column in ["train_score", "post_score", "post_solved", "predicted", "gap", "perceived_control", "manip_check"]:
            assert row[column] is None
        assert row["needs_review"] is False


def test_solved_means_a_final_score_of_100():
    assert solved_count([100, 75], 2) == 1
    assert solved_count([100, 100], 2) == 2
    assert solved_count([0, 99], 2) == 0
    assert solved_count([100], 2) is None  # one post-test problem missing


def test_perceived_control_reads_the_reversed_flags():
    items = [{"id": "a", "reversed": False}, {"id": "b", "reversed": True}]
    assert perceived_control({"a": 7, "b": 7}, items) == 4.0
    assert perceived_control(None, items) is None
    assert perceived_control({"pc_1": 7, "pc_2": 7, "pc_3": 7}, control_items()) == round((7 + 1 + 7) / 3, 3)
