"""Block measures on generated submissions and events."""

from types import SimpleNamespace

import pytest

from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS, IMI_ITEMS, PAPER_PROTOCOL, block_rows, integrity_summary, perceived_control
from backend.models import Attempt, Event, StepResponse
from backend.plan import PROBLEM_PREFIX, build_plan


def session(corrected=True):
    blocks = blocks_for("A", 0)
    plan = build_plan(blocks)
    # The fixture builds the contract even before the app restores pre-test screens.
    if corrected and not any(step["type"] == "pre_test" for step in plan):
        corrected_plan = []
        for step in plan:
            if step["type"] == "version_intro":
                corrected_plan.append({**step, "type": "pre_test", "time_limit_s": 120,
                                       "problem_id": f"{PROBLEM_PREFIX[step['subtopic']]}_pre"})
            corrected_plan.append(step)
        plan = [{**step, "index": index} for index, step in enumerate(corrected_plan)]
    elif not corrected:
        plan = [{**step, "index": index} for index, step in
                enumerate(step for step in plan if step["type"] != "pre_test")]
    participant = SimpleNamespace(code="T01", token="fixture-only-token", number=1, order_letter="A", rotation=0,
                                  blocks=blocks, plan=plan, status="completed", time_scale=1,
                                  protocol_version=PAPER_PROTOCOL if corrected else None,
                                  is_pilot=corrected)
    return participant


def event(step, kind, event_id=1, server=0, client=None, **payload):
    return Event(id=event_id, participant_id=1, step_index=step["index"], block_index=step["block_index"],
                 problem_id=step["problem_id"], type=kind, ts_server=server, ts_client=client, payload=payload)


@pytest.fixture
def records():
    return make_records(session())


def make_records(participant):
    attempts, responses, events = [], [], []
    for step in participant.plan:
        if not step["block_index"]:
            continue
        index = step["index"]
        start = index * 100_000
        role = {"pre_test": "pre", "training": "train", "post_test": "post"}.get(step["type"])
        if role:
            score = {"pre": 25, "train": 0, "post": 50}[role]
            attempts.append(Attempt(participant_id=1, step_index=index, block_index=step["block_index"],
                                    problem_id=step["problem_id"], role=role,
                                    answers=["fixture step" if i < score / 25 else "" for i in range(4)],
                                    step_results=[i < score / 25 for i in range(4)], score=score,
                                    full_program_passed=False, needs_review=False, submit_reason="submit",
                                    started_at_ms=start, submitted_at_ms=start + 11_250))
        if step["type"] == "prediction":
            data = {"predicted": 30 if participant.protocol_version else 2}
        elif step["type"] == "questionnaire":
            data = ({**dict.fromkeys(IMI_ITEMS, 7), "manip_check": 5} if participant.protocol_version
                    else {"pc_1": 7, "pc_2": 1, "pc_3": 6, "manip_check": 5})
        else:
            continue
        responses.append(StepResponse(participant_id=1, step_index=index, step_type=step["type"],
                                      block_index=step["block_index"], data=data, started_at_ms=start,
                                      submitted_at_ms=start + 1000))
    return participant, attempts, responses, events


def test_learning_gain_calibration_and_durations(records):
    rows = block_rows(*records)
    assert len(rows) == 3
    assert all(list(row) == BLOCK_COLUMNS and row["block_complete"] and row["session_complete"] for row in rows)
    row = rows[0]
    assert (row["pre_score"], row["train_score"], row["post_score"], row["learning_gain"]) == (25, 0, 50, 25)
    assert (row["time_pre_s"], row["time_train_s"], row["time_post_s"]) == (11.25, 22.5, 22.5)
    assert (row["predicted"], row["gap"], row["absolute_gap"]) == (30, -20, 20)
    assert row["perceived_control"] == pytest.approx(19 / 7)
    assert row["manip_check"] == 5
    assert all(row[item] == 7 for item in IMI_ITEMS)
    assert row["is_pilot"] is True
    assert row["full_solution_share"] == 0


@pytest.mark.parametrize("role", ["pre", "train", "post"])
def test_missing_or_duplicate_submissions_leave_the_phase_missing(records, role):
    participant, attempts, responses, events = records
    index = next(i for i, a in enumerate(attempts) if a.block_index == 1 and a.role == role)
    row = block_rows(participant, attempts[:index] + attempts[index + 1:], responses, events)[0]
    assert row[f"{role}_submitted"] == row[f"{role}_expected"] - 1
    assert row[f"{role}_score"] is row[f"time_{role}_s"] is row["learning_gain"] is None
    assert not row[f"{role}_complete"] and not row["block_complete"] and not row["session_complete"]
    assert block_rows(participant, attempts + [attempts[index]], responses, events)[0][f"{role}_score"] is None
    attempts[index].problem_id = "wrong_problem"
    assert block_rows(*records)[0][f"{role}_score"] is None


def test_wrong_rubric_and_missing_plan_problem_are_rejected(records):
    participant, attempts, _, _ = records
    first = next(a for a in attempts if a.role == "post")
    first.score = 75
    assert not block_rows(*records)[0]["post_complete"]
    participant.plan = [step for step in participant.plan if step["index"] != first.step_index]
    row = block_rows(*records)[0]
    assert row["post_expected"] == 2 and row["post_submitted"] == 1 and not row["sequence_valid"]


def test_timeout_with_empty_answers_is_an_observed_zero(records):
    _, attempts, _, _ = records
    attempt = next(a for a in attempts if a.role == "pre")
    attempt.score = 0
    attempt.answers = [""] * 4
    attempt.step_results = [False] * 4
    attempt.submit_reason = "timeout"
    row = block_rows(*records)[0]
    assert (row["pre_score"], row["pre_timeout_count"], row["learning_gain"]) == (0, 1, 50)


def test_block_skip_invalidates_even_if_an_attempt_exists(records):
    participant, _, _, events = records
    intro = next(s for s in participant.plan if s["type"] == "version_intro")
    events.append(event(intro, "admin_override", action="skip_step"))
    row = block_rows(*records)[0]
    assert row["pre_complete"] and row["post_complete"]
    assert row["learning_gain"] is row["gap"] is None
    assert row["integrity_flag"] and "admin_skip" in row["integrity_reasons"]
    assert not row["block_complete"] and not row["session_complete"]


def test_skip_of_tutorial_is_visible_for_entire_session(records):
    participant, _, _, events = records
    events.append(event(next(step for step in participant.plan if step["type"] == "tutorial"), "admin_override", action="skip_step"))
    assert all(row["block_complete"] and not row["session_complete"] and row["session_admin_skip_count"] == 1
               for row in block_rows(*records))


def test_prediction_extremes_and_wrong_step(records):
    _, _, responses, _ = records
    prediction = responses[0]
    prediction.data["predicted"] = 0
    assert block_rows(*records)[0]["gap"] == -50
    prediction.data["predicted"] = 100
    assert block_rows(*records)[0]["gap"] == 50
    prediction.data["predicted"] = True
    assert block_rows(*records)[0]["predicted"] is None
    prediction.data["predicted"] = 100
    prediction.step_index = 0
    assert block_rows(*records)[0]["gap"] is None


def test_seven_item_reversal_and_missing_or_wrong_version(records):
    raw = {item: 7 if item in {"imi_pc_1", "imi_pc_6"} else 1 for item in IMI_ITEMS}
    assert perceived_control(raw) == 7
    assert perceived_control({item: 8 - value for item, value in raw.items()}) == 1
    assert perceived_control({**raw, "imi_pc_7": "1"}) is None
    assert perceived_control({**raw, "pc_1": 1}) is None
    _, _, responses, _ = records
    responses[1].data.pop("imi_pc_7")
    row = block_rows(*records)[0]
    assert row["perceived_control"] is None and row["manip_check"] == 5 and not row["block_complete"]


def test_legacy_measures_keep_their_own_columns():
    row = block_rows(*make_records(session(corrected=False)))[0]
    assert row["protocol_version"] == "legacy-unversioned"
    assert row["legacy_predicted_count"] == row["legacy_count_gap"] == 2
    assert row["legacy_perceived_control"] == 6.667
    assert row["pre_expected"] == 0 and row["post_score"] == 50
    assert row["learning_gain"] is row["predicted"] is row["gap"] is row["perceived_control"] is None


def test_answer_first_exposure_and_clock_fallback(records):
    participant, _, _, events = records
    steps = [s for s in participant.plan if s["type"] == "training" and s["block_index"] == 1]
    events.extend([event(steps[0], "step_started", server=1000),
                   event(steps[0], "help_requested", 2, server=5000, client=1, level_shown=4)])
    row = block_rows(*records)[0]
    assert (row["full_solution_share"], row["jumped_to_solution_count"], row["highest_level_max"]) == (.5, 1, 4)
    assert row["time_to_first_help_s"] == 4
    assert row["mean_time_between_hints_s"] is row["llm_messages"] is row["unlock_by_attempt_count"] is None
    events.append(event(steps[1], "help_requested", 3, server=6000, level_shown=3))
    row = block_rows(*records)[0]
    assert row["full_solution_share"] is None and row["integrity_flag"] and not row["block_complete"]


def test_integrity_uses_pre_and_post_steps_and_keeps_raw_review_flag(records):
    participant, attempts, _, events = records
    first_post = next(step for step in participant.plan if step["type"] == "post_test")
    first_pre = next(step for step in participant.plan if step["type"] == "pre_test")
    events.extend([event(first_pre, "focus_lost"), event(first_pre, "focus_back", 2, away_ms=1500),
                   event(first_post, "focus_lost", 3), event(first_post, "focus_back", 4, away_ms=25000)])
    attempts[0].needs_review = True
    row = block_rows(*records)[0]
    assert (row["time_away_s_pre"], row["time_away_s_post"]) == (1.5, 25)
    assert row["away_warning"] and row["needs_review"] and row["pre_review_count"] == 1
    assert row["learning_gain"] == 25
    assert integrity_summary(participant, events)["away_warning"]
