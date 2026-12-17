"""Checks specific to the interactive MCQ response contract."""

from collections import Counter, defaultdict

PROTOCOL = "interactive-mcq-v2"
SCHEMA = "session-provenance-mcq-v2"
MEASUREMENT = "interactive-block-metrics-v2"
DOMAINS = ("compression", "transmissions")

V3 = "visual-mcq-v3"
V3_SCHEMA = "session-provenance-mcq-v3"
V3_MEASUREMENT = "visual-block-metrics-v3"
V3_DOMAINS = ("image-processing", "topography")
COUNT_PROTOCOLS = (PROTOCOL, V3)

REASONS = {
    "hint_reason": {"start", "stuck", "check", "curious", "accidental", "other", "unsure"},
    "no_hint_reason": {"unnoticed", "unclear", "enough", "independent", "time", "other", "unsure"},
}
PREFERENCES = {"system", "learner", "neither", "equal", "unsure"}


def prediction(data):
    count = data.get("predicted_correct")
    if set(data) != {"predicted_correct"} or type(count) is not int or not 0 <= count <= 8:
        raise ValueError("Expected one integer prediction out of eight")
    return count, count * 12.5


def branch(block):
    if not block["help_log_valid"]:
        return "unknown"
    return "opened" if block["help_requests"] else "not_opened"


def validate_explanations(data, blocks):
    allowed = {"interface_preference", "comment"}
    for block in blocks:
        prefix = f"part{block['block_index']}_"
        expected = branch(block)
        allowed.add(prefix + "branch")
        if data.get(prefix + "branch") != expected:
            raise ValueError("Explanation branch disagrees with help log")
        if expected != "unknown":
            kind = "hint_reason" if expected == "opened" else "no_hint_reason"
            allowed.add(prefix + kind)
            if prefix + kind in data and data[prefix + kind] not in REASONS[kind]:
                raise ValueError("Unknown hint reason")
    comment = data.get("comment", "")
    if (set(data) - allowed or not isinstance(comment, str) or len(comment) > 500
            or ("interface_preference" in data and data["interface_preference"] not in PREFERENCES)):
        raise ValueError("Unexpected explanation field or value")


def validate_responses(responses, blocks):
    by_part = {b["block_index"]: b for b in blocks}
    for response in responses:
        kind, data = response["step_type"], response["data"]
        if kind == "prediction":
            count, percent = prediction(data)
            block = by_part[response["block_index"]]
            if (type(block["predicted_correct"]) is not int or block["predicted_correct"] != count
                    or type(block["predicted"]) not in (int, float) or block["predicted"] != percent):
                raise ValueError("Prediction disagrees with its count")
        elif kind == "explanations":
            validate_explanations(data, blocks)
        elif kind == "reference_intro":
            modes = data["lesson_motion"]
            if data["ready"] is not True or not isinstance(modes, dict) or set(modes.values()) - {"played", "skipped", "static"}:
                raise ValueError("Invalid lesson confirmation")
        elif kind == "debrief" and data:
            raise ValueError("Interactive debrief has no response fields")


def add_context(blocks, responses):
    """Attach eligible codes only. Do not copy free text to analysis tables."""
    by_step = {(r["session_key"], r["step_type"], r["block_index"]): r for r in responses}
    for block in blocks:
        if block["protocol_version"] not in COUNT_PROTOCOLS:
            continue
        key, index = block["session_key"], block["block_index"]
        explanation = by_step.get((key, "explanations", None))
        data = explanation["data"] if explanation else {}
        prefix = f"part{index}_"
        route = data.get(prefix + "branch", "missing_step")
        reason = data.get(prefix + "hint_reason", data.get(prefix + "no_hint_reason"))
        background = by_step.get((key, "background", None), {}).get("data", {})
        lesson = by_step.get((key, "reference_intro", index))
        block.update(hint_branch=route, hint_reason_code=reason,
                     preference=data.get("interface_preference") if index == 1 else None,
                     familiarity=background.get("know_" + block["subtopic"]),
                     lesson_seconds=(lesson["submitted_at_ms"] - lesson["started_at_ms"]) / 1000 if lesson else None)


def explanation_counts(blocks):
    counts = defaultdict(Counter)
    for block in blocks:
        route = block["hint_branch"]
        if route in ("unknown", "missing_step"):
            counts[block["version"], "coverage"][route] += 1
        else:
            counts[block["version"], route][block["hint_reason_code"] or "skipped"] += 1
        if block["block_index"] == 1:
            missing = "missing_step" if route == "missing_step" else "skipped"
            counts["both", "preference"][block["preference"] or missing] += 1
    for (version, group), frequencies in sorted(counts.items()):
        for code, n in sorted(frequencies.items()):
            yield dict(version=version, group=group, code=code, n=n, group_total=sum(frequencies.values()))
