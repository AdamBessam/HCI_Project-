"""Synthetic navigation traces, independent of application event delivery."""

import pytest

from analysis.navigation import item_rows, validate_view


def event(index, value=None, time=10, source=None, visit=1):
    data = {"index": index}
    if value is not None:
        data["value"] = value
    else:
        data.update(
            question_id=f"x{index + 5}" if type(index) is int else "bad",
            from_index=source,
            answered=visit > 1,
            visit=visit,
            trigger="initial" if source is None else "jump",
        )
    return {
        "session_key": "p",
        "step_index": 4,
        "type": "question_viewed" if value is None else "blank_changed",
        "ts_server": time,
        "payload": data,
    }


def positions(events):
    attempt = {
        "session_key": "p",
        "block_index": 1,
        "id": 2,
        "answers": ["C", "", "", ""],
        "step_index": 4,
        "role": "pre",
        "started_at_ms": 0,
        "submitted_at_ms": 120000,
        "submit_reason": "timeout",
    }
    items = [
        {
            "attempt_id": 2,
            "question_id": f"x{i + 5}",
            "role": "pre",
            "form": "X",
            "page": 2,
            "option_id": answer,
            "correct": answer == "C",
        }
        for i, answer in enumerate(["C", "", "", ""])
    ]
    dump = {
        "events": [{**e, "id": i} for i, e in enumerate(events)],
        "attempts": [attempt],
        "quiz_items": items,
    }
    blocks = [
        {
            "session_key": "p",
            "block_index": 1,
            "subtopic": "image-processing",
            "version": "learner",
        }
    ]
    return list(item_rows(dump, blocks))


def test_skip_return_revise_and_expire():
    rows = positions(
        [
            event(0),
            event(0, "B"),
            event(0, "B"),
            event(2, source=0),
            event(0, source=2, visit=2),
            event(0, "C"),
        ]
    )
    a, b, c, d = rows
    assert [r["position"] for r in rows] == [1, 2, 3, 4]
    assert a["question_id"] == "x5" and a["group"] == 2
    assert a["recorded_revisions"] == a["recorded_returns"] == 1
    assert a["last_logged_choice_matches"] and a["correct"]
    assert c["omitted"] and c["first_display_order"] == 2 and c["recorded_returns"] == 0
    assert b["display_evidence"] == d["display_evidence"] == "no_record"
    assert d["group_trace"] == "linked"
    assert sum(r["omitted"] for r in rows) == 3


def test_lost_events_do_not_change_scoring():
    a, *others = positions([event(0, "A")])
    assert a["correct"] and not a["last_logged_choice_matches"]
    assert a["display_evidence"] == "unknown"
    assert all(r["recorded_returns"] is None and r["omitted"] for r in others)


@pytest.mark.parametrize("index", [-1, 4, True, "1"])
def test_bad_local_index(index):
    with pytest.raises(ValueError, match="group index"):
        positions([event(index)])


def test_reload_and_late_batch_do_not_count_as_returns():
    rows = positions([event(0), event(2, source=0), event(0), event(3, time=120001)])
    assert rows[0]["group_trace"] == "interrupted"
    assert rows[0]["recorded_returns"] is None
    assert rows[3]["group_events_outside_interval"] == 1
    assert rows[3]["display_evidence"] == "no_record"


def test_view_matches_item_and_group():
    step = {"type": "post_test", "question_ids": ["x5", "x6", "x7", "x8"]}
    payload = event(2, source=0)["payload"]
    validate_view(step, payload)
    for change in (
        {"question_id": "x3"},
        {"visit": True},
        {"from_index": 5},
        {"trigger": "unknown"},
        {"answered": 1},
    ):
        with pytest.raises(ValueError):
            validate_view(step, {**payload, **change})
    with pytest.raises(ValueError):
        validate_view({**step, "type": "training"}, payload)


def test_display_sensitivity_keeps_primary_denominator():
    from analysis.analyze import display_sensitivity

    blocks = [
        {
            "session_key": key,
            "version": version,
            "learning_gain": score,
            "time_gain_s": 0,
        }
        for key, gain in [("p", 25), ("q", -25)]
        for version, score in [("system", gain), ("learner", 0)]
    ]
    rows = [
        {"session_key": key, "group_trace": "linked", "display_evidence": "recorded"}
        for key in ["p", "q"]
        for _ in range(32)
    ]
    rows[-1]["display_evidence"] = "no_record"
    full, _, linked, _ = display_sensitivity(blocks, rows)
    assert (full["n"], full["mean_difference"]) == (2, 0)
    assert (linked["n"], linked["mean_difference"]) == (1, 25)
    rows[0]["group_trace"] = "interrupted"
    assert list(display_sensitivity(blocks, rows))[2]["mean_difference"] is None


def test_published_reload_is_a_remount_not_a_voluntary_return():
    step = {"type": "pre_test", "question_ids": ["x5", "x6", "x7", "x8"]}
    restored = event(1)
    restored["payload"].update(trigger="reload", answered=True)
    validate_view(step, restored["payload"])
    rows = positions(
        [event(0), event(2, source=0), event(1, source=2), restored, event(3, source=1)]
    )
    assert all(r["group_trace"] == "interrupted" for r in rows)
    assert all(r["recorded_returns"] is None for r in rows)
    assert rows[1]["display_evidence"] == "recorded"
    assert rows[0]["correct"]
