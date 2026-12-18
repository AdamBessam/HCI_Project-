"""Descriptive assessment diagnostics. These never enter scoring or eligibility."""

from collections import defaultdict


def validate_view(step, data):
    index = data["index"]
    source = data["from_index"]
    if (
        step["type"] not in ("pre_test", "post_test")
        or type(index) is not int
        or not 0 <= index < 4
        or data["question_id"] != step["question_ids"][index]
        or source is not None
        and (type(source) is not int or not 0 <= source < 4)
        or data["trigger"]
        not in ("initial", "reload", "next", "prev", "jump", "review", "keyboard")
        or type(data["visit"]) is not int
        or not 1 <= data["visit"] <= 1000
        or type(data["answered"]) is not bool
    ):
        raise ValueError("Invalid visual assessment display event")


def group_history(attempt, events):
    """Count recorded transitions, without assuming delivery of the last batch."""
    visits = [[] for _ in range(4)]
    changes = [[] for _ in range(4)]
    previous = None
    interrupted = False
    sequence = 0
    outside = 0
    for event in sorted(events, key=lambda e: e["id"]):
        if (
            not attempt["started_at_ms"]
            <= event["ts_server"]
            <= attempt["submitted_at_ms"]
        ):
            outside += 1
            continue
        data = event["payload"]
        index = data.get("index")
        if type(index) is not int or not 0 <= index < 4:
            raise ValueError("Invalid assessment group index")
        if event["type"] == "question_viewed":
            # Reloads, replayed batches or missing transitions make return counts uncertain.
            if (
                data["from_index"] != previous
                or data["visit"] != len(visits[index]) + 1
                or (data["trigger"] == "initial") != (previous is None)
            ):
                interrupted = True
            if index != previous:
                sequence += 1
                visits[index].append(sequence)
                previous = index
        else:
            value = data["value"]
            if value not in ("", "A", "B", "C", "D"):
                raise ValueError("Invalid assessment selection")
            if value and (not changes[index] or changes[index][-1] != value):
                changes[index].append(value)
    if any(c and not v for c, v in zip(changes, visits)) and sequence:
        interrupted = True
    return visits, changes, outside, interrupted


def item_rows(dump, blocks):
    """One row per planned item of each reconciled, submitted assessment group."""
    included = {(b["session_key"], b["block_index"]): b for b in blocks}
    events = defaultdict(list)
    for event in dump["events"]:
        if event["type"] in ("blank_changed", "question_viewed"):
            events[event["session_key"], event["step_index"]].append(event)
    items = defaultdict(list)
    for item in dump["quiz_items"]:
        items[item["attempt_id"]].append(item)
    for attempt in dump["attempts"]:
        key = attempt["session_key"], attempt["block_index"]
        if key not in included or attempt["role"] not in ("pre", "post"):
            continue
        block = included[key]
        step = attempt["step_index"]
        visits, changes, outside, interrupted = group_history(
            attempt, events[key[0], step]
        )
        coverage = sum(bool(v) for v in visits)
        if coverage and any(
            answer and not visits[i] for i, answer in enumerate(attempt["answers"])
        ):
            interrupted = True
        path = (
            "unknown"
            if not coverage
            else "interrupted"
            if interrupted or outside
            else "linked"
        )
        for i, item in enumerate(items[attempt["id"]]):
            selections = changes[i]
            answer = item["option_id"]
            yield {
                "session_key": key[0],
                "block_index": key[1],
                "domain": block["subtopic"],
                "version": block["version"],
                "phase": item["role"],
                "form": item["form"],
                "group": item["page"],
                "position": i + 1,
                "question_id": item["question_id"],
                "submit_reason": attempt["submit_reason"],
                "correct": item["correct"],
                "omitted": answer == "",
                "group_items_with_display_record": coverage,
                "group_events_outside_interval": outside,
                "display_evidence": "recorded"
                if visits[i]
                else "no_record"
                if coverage
                else "unknown",
                "group_trace": path,
                "first_display_order": visits[i][0]
                if visits[i] and path == "linked"
                else None,
                "recorded_returns": len(visits[i]) - 1
                if visits[i] and path == "linked"
                else None,
                "recorded_revisions": len(selections) - 1 if selections else None,
                "last_logged_choice_matches": selections[-1] == answer
                if selections
                else None,
            }
