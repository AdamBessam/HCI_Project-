"""The suggested halfway pause never contributes to a timed group."""

import pytest

from analysis.visual import break_observation


def records(ms):
    plan = [{"type": "break", "index": 12, "time_limit_s": 120}]
    rows = [
        {
            "step_type": "break",
            "step_index": 12,
            "started_at_ms": 2000,
            "submitted_at_ms": 2000 + ms,
        }
    ]
    events = [
        {"type": "break_started", "step_index": 12, "ts_server": 2000},
        {
            "type": "break_ended",
            "step_index": 12,
            "ts_server": 2000 + ms,
            "payload": {
                "duration_s": ms / 1000,
                "suggested_s": 120,
                "exceeded_suggested": ms >= 120000,
            },
        },
    ]
    return plan, rows, events


@pytest.mark.parametrize("ms", [0, 350, 119999, 120000, 196123])
def test_pause_duration_uncapped(ms):
    result = break_observation(*records(ms))
    assert result == {
        "break_status": "completed",
        "break_s": ms / 1000,
        "break_suggested_s": 120,
    }


def test_pause_missing_is_not_zero():
    plan, rows, events = records(8000)
    assert break_observation([], [], [])["break_status"] == "embedded"
    assert break_observation(plan, [], [])["break_s"] is None
    assert break_observation(plan, [], events[:1])["break_status"] == "open"
    for args in (
        ([], rows, events),
        (plan, rows, events[:1]),
        (plan, rows, events + events[:1]),
        records(-1),
    ):
        with pytest.raises(ValueError):
            break_observation(*args)
    events[-1]["payload"]["duration_s"] = 120
    with pytest.raises(ValueError):
        break_observation(plan, rows, events)
