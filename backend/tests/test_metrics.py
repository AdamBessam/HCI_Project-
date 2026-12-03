"""blocks.csv metrics (SPEC §11) on a hand-made fake session, without a database.

Participant P01, order A, rotation 0. Plan step indexes (see plan.build_plan):
    block 1 answer_first / two_pointers:   pre 3,  training 5 and 6,   prediction 7,  post 8 and 9,   questionnaire 10
    block 2 system       / sliding_window: pre 11, training 13 and 14, prediction 15, post 16 and 17, questionnaire 18
    block 3 learner      / prefix_sums:    pre 20, training 22 and 23, prediction 24, post 25 and 26, questionnaire 27
"""

import itertools

import pytest

from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS, block_rows, imi_choice
from backend.models import Attempt, Event, Participant, StepResponse
from backend.plan import build_plan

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
    # block 1: post 2 was flagged for review and the experimenter overrode 25 -> 75
    attempt(3, 1, "pre", 25, 100),
    attempt(5, 1, "train", 100, 60),
    attempt(6, 1, "train", 75, 90),
    attempt(8, 1, "post", 50, 120),
    attempt(9, 1, "post", 25, 110, override=75, needs_review=True),
    # block 2: post 2 still needs review (no override)
    attempt(11, 2, "pre", 0, 120),
    attempt(13, 2, "train", 50, 180),
    attempt(14, 2, "train", 25, 170),
    attempt(16, 2, "post", 75, 100),
    attempt(17, 2, "post", 100, 90, needs_review=True),
    # block 3: post 2 was skipped (no attempt)
    attempt(20, 3, "pre", 50, 110),
    attempt(22, 3, "train", 25, 180),
    attempt(23, 3, "train", 100, 150),
    attempt(25, 3, "post", 25, 120),
]

EVENTS = [
    # block 1 (answer_first): help on the first problem only, 12 s after it was shown
    event("problem_shown", 5, 1, ts_server=50_000, ts_client=10_000),
    event("help_requested", 5, 1, ts_server=63_000, ts_client=22_000, mode="answer_first", level_shown=4),
    event("problem_shown", 6, 1, ts_server=70_000, ts_client=30_000),
    # block 2 (system): levels 1-4 on the first problem (first after 5 s), level 1 on the second (after 30 s)
    event("problem_shown", 13, 2, ts_server=0, ts_client=100_000),
    event("help_requested", 13, 2, ts_server=0, ts_client=105_000, mode="system", level_shown=1),
    event("help_requested", 13, 2, ts_server=0, ts_client=120_000, mode="system", level_shown=2),
    event("help_requested", 13, 2, ts_server=0, ts_client=130_000, mode="system", level_shown=3),
    event("help_requested", 13, 2, ts_server=0, ts_client=150_000, mode="system", level_shown=4),
    event("problem_shown", 14, 2, ts_server=0, ts_client=300_000),
    event("help_requested", 14, 2, ts_server=0, ts_client=330_000, mode="system", level_shown=1),
    # block 3 (learner): first problem jumps straight to 4 (problem_shown lost: server clock from step_started, 8 s);
    # second problem opens 3 then 4 (4 s after it was shown)
    event("step_started", 22, 3, ts_server=500_000),
    event("help_requested", 22, 3, ts_server=508_000, ts_client=999, mode="learner", level_shown=4),
    event("problem_shown", 23, 3, ts_server=0, ts_client=700_000),
    event("help_requested", 23, 3, ts_server=0, ts_client=704_000, mode="learner", level_shown=3),
    event("help_requested", 23, 3, ts_server=0, ts_client=710_000, mode="learner", level_shown=4),
]

IMI_BLOCK_1 = {"imi_1": 6, "imi_2": 2, "imi_3": 2, "imi_4": 3, "imi_5": 1, "imi_6": 5, "imi_7": 2}
RESPONSES = [
    response("prediction", 1, predicted=70),
    response("questionnaire", 1, **IMI_BLOCK_1, manip_check=2),
    response("prediction", 2, predicted=50),
    response("questionnaire", 2, **{f"imi_{n}": 4 for n in range(1, 8)}, manip_check=6),
    # block 3: prediction and questionnaire skipped
]

ASSIGNMENT = {"participant_code": "P01", "number": 1, "order_letter": "A", "rotation": 0}


@pytest.fixture
def rows():
    return block_rows(make_participant(), ATTEMPTS, RESPONSES, EVENTS)


def test_one_row_per_block_with_the_spec_columns(rows):
    assert len(rows) == 3
    assert all(list(row) == BLOCK_COLUMNS for row in rows)


def test_block_1_answer_first(rows):
    assert rows[0] == {
        **ASSIGNMENT, "block_index": 1, "version": "answer_first", "subtopic": "two_pointers",
        "pre_score": 25, "train_score": 87.5, "post_score": 62.5, "gain": 37.5,  # post uses the override (50 + 75) / 2
        "full_solution_share": 0.5, "jumped_to_solution_count": 1, "highest_level_max": 4, "help_requests": 1,
        "time_to_first_help_s": 12.0,
        "predicted": 70, "gap": 7.5,
        "imi_choice": 5.857,  # (6 + 6 + 6 + 5 + 7 + 5 + 6) / 7 after reversing items 2, 3, 4, 5, 7
        "manip_check": 2,
        "time_pre_s": 100.0, "time_train_s": 150.0, "time_post_s": 230.0,
        "needs_review": False,  # the flagged attempt has an override
    }


def test_block_2_system(rows):
    assert rows[1] == {
        **ASSIGNMENT, "block_index": 2, "version": "system", "subtopic": "sliding_window",
        "pre_score": 0, "train_score": 37.5, "post_score": 87.5, "gain": 87.5,
        "full_solution_share": 0.5, "jumped_to_solution_count": 0, "highest_level_max": 4, "help_requests": 5,
        "time_to_first_help_s": 17.5,  # mean of 5 s and 30 s
        "predicted": 50, "gap": -37.5,
        "imi_choice": 4.0, "manip_check": 6,
        "time_pre_s": 120.0, "time_train_s": 350.0, "time_post_s": 190.0,
        "needs_review": True,
    }


def test_block_3_learner_with_skipped_steps(rows):
    assert rows[2] == {
        **ASSIGNMENT, "block_index": 3, "version": "learner", "subtopic": "prefix_sums",
        "pre_score": 50, "train_score": 62.5, "post_score": 25.0, "gain": -25.0,  # only one post-test problem
        "full_solution_share": 1.0, "jumped_to_solution_count": 1, "highest_level_max": 4, "help_requests": 3,
        "time_to_first_help_s": 6.0,  # mean of 8 s (server clock) and 4 s (browser clock)
        "predicted": None, "gap": None, "imi_choice": None, "manip_check": None,
        "time_pre_s": 110.0, "time_train_s": 330.0, "time_post_s": 120.0,
        "needs_review": False,
    }


def test_block_without_help():
    attempts = [attempt(5, 1, "train", 50, 60), attempt(6, 1, "train", 50, 60)]
    row = block_rows(make_participant(), attempts, [], [event("problem_shown", 5, 1, ts_server=0, ts_client=0)])[0]
    assert (row["full_solution_share"], row["jumped_to_solution_count"], row["highest_level_max"]) == (0.0, 0, 0)
    assert (row["help_requests"], row["time_to_first_help_s"]) == (0, None)


def test_session_without_data_gives_empty_cells():
    rows = block_rows(make_participant(), [], [], [])
    for row in rows:
        for column in ["pre_score", "train_score", "post_score", "gain", "predicted", "gap", "imi_choice", "time_pre_s"]:
            assert row[column] is None
        assert row["needs_review"] is False


def test_imi_reverses_items_2_3_4_5_7():
    assert imi_choice({f"imi_{n}": 7 for n in range(1, 8)}) == round((7 + 1 + 1 + 1 + 1 + 7 + 1) / 7, 3)
    assert imi_choice(None) is None
