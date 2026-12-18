"""Extra invariants and descriptive measures for visual-mcq-v3 only."""

from collections import defaultdict

from analysis.interactive import V3, V3_MEASUREMENT


def validate_header(dump, exclude_other_releases):
    if (
        dump.get("export_schema_version") != "research-export-v2"
        or dump.get("measurement_version") != V3_MEASUREMENT
        or dump.get("measurement_versions", {}).get(V3) != V3_MEASUREMENT
    ):
        raise ValueError("Missing or incompatible v3 export measurement identifiers")
    if exclude_other_releases:
        raise ValueError("Use a single v3 release per dump")
    if any(p.get("protocol_version") != V3 for p in dump["participants"]):
        raise ValueError("Mixed protocols in visual study export")
    if any(
        type(p.get("is_pilot")) is not bool
        or p.get("data_origin") not in {"synthetic", "recorded"}
        for p in dump["participants"]
    ):
        raise ValueError("Invalid visual session origin")
    seeds, slots = set(), set()
    for name in ("events", "step_responses"):
        ids = [row["id"] for row in dump[name]]
        if len(set(ids)) != len(ids):
            raise ValueError(f"Duplicate {name} IDs")
    for event in dump["events"]:
        if event["type"] == "session_created" and not event["is_pilot"]:
            data = event["payload"]
            seed, slot = data["seed"], data["slot"]
            if (
                type(seed) is not int
                or type(slot) is not int
                or slot < 1
                or slot in slots
            ):
                raise ValueError("Invalid or repeated visual study allocation")
            seeds.add(seed)
            slots.add(slot)
    if len(seeds) > 1:
        raise ValueError("Multiple visual study seeds")


def validate_records(session, attempts, responses, events):
    plan = session["plan"]
    created = [e["payload"] for e in events if e["type"] == "session_created"]
    if (
        len(created) != 1
        or session["code"] != session["participant_code"]
        or type(session["rotation"]) is not int
        or any(
            created[0][field] != session[field]
            for field in (
                "order_letter",
                "rotation",
                "blocks",
                "time_scale",
                "protocol_version",
                "is_pilot",
            )
        )
    ):
        raise ValueError("Inconsistent visual session metadata")
    starts, submitted, revealed = {}, {}, defaultdict(set)
    for event in sorted(events, key=lambda e: e["id"]):
        i, kind, payload = event["step_index"], event["type"], event["payload"]
        if i is None:
            if kind in {
                "help_requested",
                "hint_revisited",
                "question_viewed",
                "reference_opened",
                "reference_closed",
                "step_started",
            }:
                raise ValueError("Missing event step")
            continue
        if type(i) is not int or not 0 <= i < len(plan):
            raise ValueError("Invalid event step")
        step = plan[i]
        if any(event[field] != step[field] for field in ("block_index", "problem_id")):
            raise ValueError("Event disagrees with planned step")
        if kind == "step_started":
            if i in starts or payload["type"] != step["type"]:
                raise ValueError("Duplicate or incompatible step start")
            starts[i] = event["ts_server"]
        elif kind == "question_viewed":
            from analysis.navigation import validate_view

            validate_view(step, payload)
        elif kind == "attempt_graded":
            if (
                payload["scorer_version"] != "objective-mcq-v1"
                or payload["grading_context"] != "quiz"
                or payload["score_provisional"] is not False
            ):
                raise ValueError("Invalid grading event")
        elif kind in (
            "background_submitted",
            "prediction_submitted",
            "questionnaire_submitted",
        ):
            if i in submitted or kind != step["type"] + "_submitted":
                raise ValueError("Inconsistent response event")
            submitted[i] = payload
        elif kind == "lesson_replay" and payload["context"] != "lesson":
            raise ValueError("Replay outside the lesson")
        elif kind == "help_requested":
            level = payload["level_shown"]
            if (
                step["type"] != "training"
                or payload["mode"] != step["version"]
                or type(level) is not int
                or not 1 <= level <= 4
                or level in revealed[i]
                or step["version"] == "system"
                and level != len(revealed[i]) + 1
            ):
                raise ValueError("Invalid first reveal")
            revealed[i].add(level)
        elif kind == "hint_revisited" and payload["level"] not in revealed[i]:
            raise ValueError("Revisit precedes first reveal")
    for row in [*attempts, *responses]:
        i = row["step_index"]
        if type(i) is not int or i not in starts:
            raise ValueError("Missing activation event")
        if (
            type(row["started_at_ms"]) is not int
            or type(row["submitted_at_ms"]) is not int
            or not row["started_at_ms"] <= starts[i] <= row["submitted_at_ms"]
        ):
            raise ValueError("Invalid submission clock")
        if row.get("step_type") == "consent" and row["data"] != {"agreed": True}:
            raise ValueError("Invalid consent response")
        if row.get("step_type") in ("background", "prediction", "questionnaire"):
            data = row["data"]
            if submitted.pop(i, None) != data:
                raise ValueError("Response event disagrees with submitted observation")
            if row["step_type"] == "background":
                topics = {"know_image-processing", "know_topography"}
                if (
                    set(data) != topics | {"prior_exposure"}
                    or data["prior_exposure"] not in {"yes", "no", "unsure"}
                    or any(
                        data[t] not in {"never_heard", "heard", "used", "comfortable"}
                        for t in topics
                    )
                ):
                    raise ValueError("Invalid visual background response")
            if row["step_type"] == "questionnaire":
                fields = {f"imi_pc_{n}" for n in range(1, 8)} | {"manip_check"}
                if set(data) != fields or any(
                    type(v) is not int or not 1 <= v <= 7 for v in data.values()
                ):
                    raise ValueError("Invalid IMI or manipulation check")
    if submitted:
        raise ValueError("Submitted observation missing from responses")
    if session["status"] == "completed":
        skipped = {
            e["step_index"]
            for e in events
            if e["type"] == "admin_override"
            and e["payload"].get("action") == "skip_step"
        }
        required = {
            s["index"]
            for s in plan
            if s["problem_id"]
            or s["type"]
            in (
                "consent",
                "background",
                "reference_intro",
                "version_intro",
                "break",
                "explanations",
            )
        }
        if required - skipped - {r["step_index"] for r in [*attempts, *responses]}:
            raise ValueError("Completed session has missing required steps")


def visibility(stage, events):
    """Union of server-received open/close intervals, censored at submission."""
    start, end = stage["started_at_ms"], stage["submitted_at_ms"]
    opened, total, count = None, 0, 0
    for event in sorted(events, key=lambda e: (e["ts_server"], e["id"])):
        t = event["ts_server"]
        if not start <= t <= end:
            continue
        if event["type"] == "reference_opened" and opened is None:
            opened = t
            count += 1
        elif event["type"] == "reference_closed" and opened is not None:
            total += t - opened
            opened = None
    if opened is not None:
        total += end - opened
    return count, total / 1000


def add_visibility(dump, blocks):
    events = defaultdict(list)
    for event in dump["events"]:
        if event["type"] in ("reference_opened", "reference_closed"):
            events[event["session_key"], event["step_index"]].append(event)
    grouped = defaultdict(list)
    for row in [*dump["attempts"], *dump["step_responses"]]:
        if row["protocol_version"] == V3 and row["block_index"] is not None:
            key = row["session_key"], row["block_index"]
            grouped[key, row.get("role", "other")].append(
                visibility(row, events[key[0], row["step_index"]])
            )
    for key, block in blocks.items():
        for phase in ("pre", "train", "post", "other"):
            observations = grouped[key, phase]
            for i, unit in enumerate(("opens", "visible_s")):
                block[f"{phase}_reference_{unit}"] = (
                    sum(x[i] for x in observations) if observations else None
                )


def break_observation(plan, responses, events):
    """Use only the dedicated break response. The historical pause had no boundary."""
    step = next((s for s in plan if s["type"] == "break"), None)
    timed = [e for e in events if e["type"] in ("break_started", "break_ended")]
    rows = [r for r in responses if r["step_type"] == "break"]
    if step is None:
        if rows or timed:
            raise ValueError("Unexpected break records in a plan without a break")
        return {"break_status": "embedded", "break_s": None, "break_suggested_s": None}
    index = step["index"]
    suggested = step["time_limit_s"]
    starts = [e for e in timed if e["type"] == "break_started"]
    ends = [e for e in timed if e["type"] == "break_ended"]
    if (
        any(r["step_index"] != index for r in rows + timed)
        or len(starts) > 1
        or len(rows) > 1
        or len(ends) != len(rows)
        or (rows and not starts)
    ):
        raise ValueError("Missing or conflicting break boundaries")
    result = {
        "break_status": "open" if starts else "unobserved",
        "break_s": None,
        "break_suggested_s": suggested,
    }
    if not rows:
        return result
    row = rows[0]
    elapsed = row["submitted_at_ms"] - row["started_at_ms"]
    payload = ends[0]["payload"]
    if (
        elapsed < 0
        or not row["started_at_ms"] <= starts[0]["ts_server"] <= row["submitted_at_ms"]
        or type(payload["duration_s"]) not in (int, float)
        or payload["duration_s"] != elapsed / 1000
        or payload["suggested_s"] != suggested
        or payload["exceeded_suggested"] is not (elapsed >= round(suggested * 1000))
    ):
        raise ValueError("Break event disagrees with server response")
    return {**result, "break_status": "completed", "break_s": elapsed / 1000}
