"""blocks.csv metrics (SPEC §11) on a hand-made fake session, without a database.

Participant P01, order A, rotation 0. Plan step indexes (see plan.build_plan; no pre-test since v2, guide since v3):
    block 1 answer_first / two_pointers:   training 5 and 6,   prediction 7,  post 8 and 9,   questionnaire 10
    block 2 system       / sliding_window: training 12 and 13, prediction 14, post 15 and 16, questionnaire 17
    block 3 learner      / prefix_sums:    training 20 and 21, prediction 22, post 23 and 24, questionnaire 25

Block 1 (answer_first) is the chatbot: its help measures come from llm_message events (SPEC §11).
Block 2 also has protection events (SPEC §4.1): focus losses, a PrintScreen, blocked pastes, a full-screen exit.
"""

import itertools

import pytest

from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS, block_rows, integrity_summary, perceived_control, solved_count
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
    attempt(5, 1, "train", 100, 60),
    attempt(6, 1, "train", 75, 90),
    attempt(8, 1, "post", 50, 120),
    attempt(9, 1, "post", 75, 110, override=100, needs_review=True),
    # block 2: both post-test problems solved; post 2 still needs review (no override)
    attempt(12, 2, "train", 50, 180),
    attempt(13, 2, "train", 25, 170),
    attempt(15, 2, "post", 100, 100),
    attempt(16, 2, "post", 100, 90, needs_review=True),
    # block 3: post 2 was skipped (no attempt)
    attempt(20, 3, "train", 25, 180),
    attempt(21, 3, "train", 100, 150),
    attempt(23, 3, "post", 100, 120),
]

def chat(step, ts_server, ts_client=None, latency_ms=1000, tokens=(None, None), contains_solution=False, error=None,
         cancelled=False):
    """An llm_message event (logged when the reply ends; ts_client = when the browser sent the message)."""
    return event(
        "llm_message", step, 1, ts_server=ts_server, ts_client=ts_client, participant_text="?", assistant_text="...",
        latency_ms=latency_ms, tokens_in=tokens[0], tokens_out=tokens[1], contains_solution=contains_solution,
        error=error, cancelled=cancelled,
    )


EVENTS = [
    # block 1 (answer_first, the chatbot)
    # problem 1: first message 12 s after the problem was shown, no solution; the second reply has the solution
    event("problem_shown", 5, 1, ts_server=50_000, ts_client=10_000),
    chat(5, ts_server=63_500, ts_client=22_000, latency_ms=1500, tokens=(100, 50)),
    chat(5, ts_server=70_000, ts_client=67_000, latency_ms=2500, tokens=(200, 300), contains_solution=True),
    # problem 2: the first message fails (no browser time: sent at 75 000 - 1 000 = 74 000 server ms, 4 s after the
    # problem started); the first real reply has the solution; a last reply is cancelled by the timer
    event("problem_shown", 6, 1, ts_server=70_000, ts_client=30_000),
    chat(6, ts_server=75_000, latency_ms=1000, error="HTTP 500"),
    chat(6, ts_server=80_000, ts_client=40_000, latency_ms=2000, tokens=(300, 400), contains_solution=True),
    chat(6, ts_server=90_000, ts_client=49_500, latency_ms=500, cancelled=True),
    # block 2 (system): levels 1-4 on the first problem (first after 5 s, then 15, 10 and 30 s apart), level 1 on
    # the second (after 30 s). Locks (SPEC §6.1.1): levels 1 and 2 opened by an attempt, level 3 by the timer;
    # problem 2's lock opened with the timer before the problem ended.
    event("problem_shown", 12, 2, ts_server=0, ts_client=100_000),
    event("help_requested", 12, 2, ts_server=0, ts_client=105_000, mode="system", level_shown=1),
    event("hint_unlocked", 12, 2, ts_server=0, level=1, reason="attempt", seconds_since_shown=14.2),
    event("help_requested", 12, 2, ts_server=0, ts_client=120_000, mode="system", level_shown=2),
    event("hint_unlocked", 12, 2, ts_server=0, level=2, reason="attempt", seconds_since_shown=9.5),
    event("help_requested", 12, 2, ts_server=0, ts_client=130_000, mode="system", level_shown=3),
    event("hint_unlocked", 12, 2, ts_server=0, level=3, reason="timer", seconds_since_shown=30.0),
    event("help_requested", 12, 2, ts_server=0, ts_client=160_000, mode="system", level_shown=4),
    event("problem_shown", 13, 2, ts_server=0, ts_client=300_000),
    event("help_requested", 13, 2, ts_server=0, ts_client=330_000, mode="system", level_shown=1),
    event("hint_unlocked", 13, 2, ts_server=0, level=1, reason="timer", seconds_since_shown=30.0),
    # block 3 (learner): first problem jumps straight to 4 (problem_shown lost: server clock from step_started, 8 s);
    # second problem opens 3 then 4 (4 s after it was shown)
    event("step_started", 20, 3, ts_server=500_000),
    event("help_requested", 20, 3, ts_server=508_000, ts_client=999, mode="learner", level_shown=4),
    event("problem_shown", 21, 3, ts_server=0, ts_client=700_000),
    event("help_requested", 21, 3, ts_server=0, ts_client=704_000, mode="learner", level_shown=3),
    event("help_requested", 21, 3, ts_server=0, ts_client=710_000, mode="learner", level_shown=4),
    # protection (SPEC §4.1). Block 1: the window lost during the prediction is not a training or post-test problem.
    event("focus_lost", 7, 1, ts_server=0, reason="blur"),
    event("focus_back", 7, 1, ts_server=0, away_ms=10_000),
    # block 2: twice away during training (4.2 s + 0.8 s), 25 s away during post 1, and post 2's window was lost
    # and never got back (page closed: no time); one PrintScreen, two blocked pastes, one full-screen exit.
    # Copy attempts are only in events.csv.
    event("focus_lost", 12, 2, ts_server=0, reason="blur"),
    event("focus_back", 12, 2, ts_server=0, away_ms=4200),
    event("copy_attempt", 12, 2, ts_server=0, action="copy", area="hints"),
    event("focus_lost", 13, 2, ts_server=0, reason="hidden"),
    event("focus_back", 13, 2, ts_server=0, away_ms=800),
    event("screenshot_key", 13, 2, ts_server=0),
    event("focus_lost", 15, 2, ts_server=0, reason="blur"),
    event("focus_back", 15, 2, ts_server=0, away_ms=25_000),
    event("paste_blocked", 15, 2, ts_server=0, index=0, action="paste"),
    event("paste_blocked", 15, 2, ts_server=0, index=2, action="drop"),
    event("focus_lost", 16, 2, ts_server=0, reason="blur"),
    event("fullscreen_exit", 16, 2, ts_server=0),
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
NO_LLM = {"llm_messages": None, "llm_mean_latency_ms": None, "llm_cost_usd": None}
NO_HINT_LOCK = {"unlock_by_attempt_count": None, "unlock_by_timer_count": None, "mean_time_between_hints_s": None}
NO_PROTECTION_EVENT = {
    "focus_lost_count_train": 0, "time_away_s_train": 0.0, "focus_lost_count_post": 0, "time_away_s_post": 0.0,
    "screenshot_key_count": 0, "paste_blocked_count": 0, "fullscreen_exit_count": 0,
}


@pytest.fixture
def rows():
    return block_rows(make_participant(), ATTEMPTS, RESPONSES, EVENTS)


def test_one_row_per_block_with_the_spec_columns(rows):
    assert len(rows) == 3
    assert all(list(row) == BLOCK_COLUMNS for row in rows)


def test_block_1_answer_first_uses_the_chat(rows):
    assert rows[0] == {
        **ASSIGNMENT, "block_index": 1, "version": "answer_first", "subtopic": "two_pointers",
        "train_score": 87.5, "post_score": 75.0, "post_solved": 1,  # post uses the override: (50 + 100) / 2
        "full_solution_share": 1.0,  # a reply with the solution on both problems
        "jumped_to_solution_count": 1,  # problem 2: the first reply (the failed message does not count) had it
        "highest_level_max": None,  # no hint levels in the chat
        "help_requests": 5,  # every message, failed and cancelled ones too
        "time_to_first_help_s": 8.0,  # mean of 12 s (browser clock) and 4 s (server clock, minus the latency)
        **NO_HINT_LOCK,  # no hint levels, so no locks and no time between hints
        "predicted": 2, "gap": 1,
        "perceived_control": 5.667,  # (6 + (8 - 2) + 5) / 3: pc_2 is reversed in texts.json
        "manip_check": 2,
        "llm_messages": 5,
        "llm_mean_latency_ms": 2000,  # complete replies only: (1500 + 2500 + 2000) / 3
        "llm_cost_usd": 0.00054,  # (600 x 0.15 + 750 x 0.60) / 1 000 000
        "time_train_s": 150.0, "time_post_s": 230.0,
        **NO_PROTECTION_EVENT,  # the window lost during the prediction does not count
        "needs_review": False,  # the flagged attempt has an override
    }


def test_block_2_system(rows):
    assert rows[1] == {
        **ASSIGNMENT, "block_index": 2, "version": "system", "subtopic": "sliding_window", **NO_LLM,
        "train_score": 37.5, "post_score": 100.0, "post_solved": 2,
        "full_solution_share": 0.5, "jumped_to_solution_count": 0, "highest_level_max": 4, "help_requests": 5,
        "time_to_first_help_s": 17.5,  # mean of 5 s and 30 s
        "unlock_by_attempt_count": 2, "unlock_by_timer_count": 2,
        "mean_time_between_hints_s": 18.33,  # (15 + 10 + 30) / 3; problem 2 had a single hint
        "predicted": 1, "gap": -1,
        "perceived_control": 3.0, "manip_check": None,  # (3 + 2 + 4) / 3; no manipulation check asked
        "time_train_s": 350.0, "time_post_s": 190.0,
        "focus_lost_count_train": 2, "time_away_s_train": 5.0,  # 4.2 + 0.8 s
        "focus_lost_count_post": 2, "time_away_s_post": 25.0,  # post 2's window never came back: no time
        "screenshot_key_count": 1, "paste_blocked_count": 2, "fullscreen_exit_count": 1,
        "needs_review": True,
    }


def test_block_3_learner_with_skipped_steps(rows):
    assert rows[2] == {
        **ASSIGNMENT, "block_index": 3, "version": "learner", "subtopic": "prefix_sums", **NO_LLM,
        "train_score": 62.5, "post_score": 100.0,  # only one post-test problem
        "post_solved": None,  # a skipped problem must not count as unsolved
        "full_solution_share": 1.0, "jumped_to_solution_count": 1, "highest_level_max": 4, "help_requests": 3,
        "time_to_first_help_s": 6.0,  # mean of 8 s (server clock) and 4 s (browser clock)
        "unlock_by_attempt_count": 0, "unlock_by_timer_count": 0,  # the learner tutor has no lock
        "mean_time_between_hints_s": 6.0,  # problem 2: levels 3 then 4, 6 s apart
        "predicted": 0, "gap": None, "perceived_control": None, "manip_check": None,
        "time_train_s": 330.0, "time_post_s": 120.0,
        **NO_PROTECTION_EVENT,
        "needs_review": False,
    }


def test_blocks_without_help():
    events = [event("problem_shown", 5, 1, ts_server=0, ts_client=0), event("problem_shown", 12, 2, ts_server=0, ts_client=0)]
    chatbot, hints, _ = block_rows(make_participant(), [], [], events)
    assert (chatbot["full_solution_share"], chatbot["jumped_to_solution_count"], chatbot["highest_level_max"]) == (0.0, 0, None)
    assert (chatbot["help_requests"], chatbot["time_to_first_help_s"]) == (0, None)
    assert (chatbot["llm_messages"], chatbot["llm_mean_latency_ms"], chatbot["llm_cost_usd"]) == (0, None, 0.0)
    assert (hints["full_solution_share"], hints["jumped_to_solution_count"], hints["highest_level_max"]) == (0.0, 0, 0)
    assert (hints["help_requests"], hints["time_to_first_help_s"], hints["llm_messages"]) == (0, None, None)
    assert (hints["unlock_by_attempt_count"], hints["unlock_by_timer_count"], hints["mean_time_between_hints_s"]) == (0, 0, None)
    assert all(chatbot[column] is None for column in NO_HINT_LOCK)


def test_session_without_data_gives_empty_cells():
    rows = block_rows(make_participant(), [], [], [])
    for row in rows:
        for column in ["train_score", "post_score", "post_solved", "predicted", "gap", "perceived_control", "manip_check"]:
            assert row[column] is None
        assert row["needs_review"] is False


def test_integrity_summary_adds_up_the_blocks_and_flags_a_long_absence_in_a_post_test():
    participant = make_participant()
    assert integrity_summary(participant, EVENTS) == {
        "focus_lost_count": 4, "time_away_s": 30.0,  # block 2 only: the prediction (block 1) does not count
        "screenshot_key_count": 1, "paste_blocked_count": 2, "fullscreen_exit_count": 1,
        "longest_post_away_s": 25.0, "away_limit_s": 20.0,
        "away_warning": True,  # 25 s away during post 1 > INTEGRITY_AWAY_LIMIT_S (20 s)
    }
    participant.time_scale = 2.0  # the limit follows TIME_SCALE: 40 s
    summary = integrity_summary(participant, EVENTS)
    assert (summary["away_limit_s"], summary["away_warning"]) == (40.0, False)
    # 20 s exactly is not above the limit; away times on different post-test problems are not added up
    short_absences = [event("focus_back", 15, 2, ts_server=0, away_ms=20_000), event("focus_back", 23, 3, ts_server=0, away_ms=15_000)]
    participant.time_scale = 1.0
    assert integrity_summary(participant, short_absences)["away_warning"] is False


def test_invalid_away_times_are_ignored():
    events = [event("focus_back", 12, 2, ts_server=0, away_ms=value) for value in ["5000", -3, True, None, 1500]]
    _, hints, _ = block_rows(make_participant(), [], [], events)
    assert hints["time_away_s_train"] == 1.5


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
