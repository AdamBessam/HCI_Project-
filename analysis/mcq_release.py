"""Release validation for the two-domain objective study."""

from pathlib import Path
from types import SimpleNamespace

from analysis import interactive
from backend import counterbalance
from backend.plan import build_mcq_plan, make_step

# Pin the study clocks independently of the installed application's global table.
MCQ_TIME_LIMITS = {"pre_test": 120, "post_test": 120, "training": 180}
WITH_SUGGESTION = {**MCQ_TIME_LIMITS, "break": 120}

PROTOCOL = "dual-domain-mcq-v1"
V1_DOMAINS = ("genetics", "transmissions")
SCHEMA = "session-provenance-mcq-v1"
MEASUREMENT = "dual-domain-block-metrics-v1"
PROTOCOLS = (PROTOCOL, *interactive.COUNT_PROTOCOLS)
SCHEMAS = (SCHEMA, interactive.SCHEMA, interactive.V3_SCHEMA)
SCORER = "objective-mcq-v1"


def invariants(provenance, measurement):
    from analysis.release import duration, fingerprint

    protocol = provenance["protocol_version"]
    visual = protocol in interactive.COUNT_PROTOCOLS
    v3 = protocol == interactive.V3
    schema = interactive.V3_SCHEMA if v3 else interactive.SCHEMA if visual else SCHEMA
    metric = interactive.V3_MEASUREMENT if v3 else interactive.MEASUREMENT if visual else MEASUREMENT
    if (protocol not in PROTOCOLS or provenance["schema_version"] != schema
            or measurement != metric
            or visual and provenance.get("measurement_version") != measurement):
        raise ValueError("Unsupported multiple-choice provenance or measurement")
    build = provenance["build"]
    frontend = build["frontend"]
    commit = fingerprint(build["commit"], "application commit", 40)
    if (build["checkout_dirty"] is not False or frontend["checkout_dirty"] is not False
            or frontend["commit"] != commit or build["scoring_implementation"] != SCORER):
        raise ValueError("Invalid multiple-choice build or scoring provenance")
    content = {field: fingerprint(provenance["content"][field], field)
               for field in ("domain_banks_sha256", "participant_texts_sha256")}
    if v3:
        content["assets_sha256"] = fingerprint(provenance["content"]["assets_sha256"], "visual assets")
    runtime = provenance["runtime"]
    scale = duration(runtime["time_scale"], "time scale")
    duration(runtime["integrity_away_limit_s"], "integrity threshold")
    additional = {}
    if "reference_intro" in runtime["effective_time_limits_s"]:
        additional = {"reference_intro": None, "explanations": None}
    if v3 and "break" in runtime["effective_time_limits_s"] and additional:
        additional["break"] = 120 * scale
    if (visual and not additional or runtime["base_time_limits_s"] not in (MCQ_TIME_LIMITS, WITH_SUGGESTION)
            or runtime["effective_time_limits_s"] != {
                **additional,
                **{step: limit * scale for step, limit in MCQ_TIME_LIMITS.items()},
                **dict.fromkeys(("consent", "background", "version_intro", "prediction", "questionnaire", "debrief", "done")),
            }
            or runtime["hint_cooldown"] is not None or runtime["training_extensions"] is not False
            or runtime["manipulation_check"] is not True):
        raise ValueError("Incompatible multiple-choice timers or tutor settings")

    keys = provenance["objective_keys"]
    for problem_id, items in keys.items():
        valid_size = 1 <= len(items) <= 100 if "_train" in problem_id else len(items) == 4
        if v3 and "_train" in problem_id:
            valid_size = len(items) == 2
        if not valid_size or any(not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str)
                                 or not item[0].strip() or item[1] not in ("A", "B", "C", "D") for item in items):
            raise ValueError(f"{problem_id} has invalid objective keys")
        if len({item[0] for item in items}) != len(items):
            raise ValueError(f"{problem_id} repeats an item")
    expected = set()
    for domain in (interactive.V3_DOMAINS if v3 else interactive.DOMAINS if visual else V1_DOMAINS):
        expected.update(f"{domain}_train{number}" for number in (1, 2))
        for form in ("X", "Y"):
            for page in (1, 2):
                pre, post = (f"{domain}_{phase}_{form}_page{page}" for phase in ("pre", "post"))
                if keys.get(pre) != keys.get(post):
                    raise ValueError(f"{domain} form {form} changes between pre-test and post-test")
                expected.update((pre, post))
            if v3 and len({item[0] for page in (1, 2)
                           for item in keys[f"{domain}_pre_{form}_page{page}"]}) != 8:
                raise ValueError("Repeated question across assessment pages")
    if set(keys) != expected:
        raise ValueError("Missing or unexpected objective keys")
    return {
        "schema_version": schema, "protocol_version": protocol, "measurement_version": measurement,
        "build": {"commit": commit, "checkout_dirty": False, "scoring_implementation": SCORER,
                  "scoring_sha256": fingerprint(build["scoring_sha256"], "scorer"),
                  "frontend": {"commit": commit, "checkout_dirty": False,
                               "artifact_sha256": fingerprint(frontend["artifact_sha256"], "frontend")}},
        "content": content, "objective_keys": keys, "runtime": runtime,
    }


def allocation(order, rotation, protocol):
    if protocol not in PROTOCOLS:
        raise ValueError("Unknown allocation protocol")
    return counterbalance.mcq_blocks(order, rotation, protocol=protocol)


def validate_plan(session, experiment):
    assignment = allocation(session["order_letter"], session["rotation"], experiment["protocol_version"])
    problems = {problem_id: SimpleNamespace(questions=[SimpleNamespace(id=item_id) for item_id, _ in items])
                for problem_id, items in experiment["objective_keys"].items()}
    original = "reference_intro" not in experiment["runtime"]["effective_time_limits_s"]
    expected = build_mcq_plan(assignment, problems, session["time_scale"], original=original)
    if experiment["protocol_version"] == interactive.V3:
        # Keep the older v3 plan reproducible even when the application default changes.
        expected = [s for s in expected if s["type"] != "break"]
        if "break" in experiment["runtime"]["effective_time_limits_s"]:
            boundary = next(i for i, step in enumerate(expected) if step["block_index"] == 2)
            expected.insert(boundary, make_step("break", session["time_scale"]))
        expected = [{**s, "index": i} for i, s in enumerate(expected)]
    if (session["plan"] != expected
            or session["blocks"] != [[tutor, domain] for tutor, domain, _, _ in assignment]
            or session["provenance"]["data_origin"] != session["data_origin"]):
        raise ValueError("The session disagrees with its objective allocation, plan or data origin")


def validate_grade(attempt, step, keys):
    answers = attempt["answers"]
    results = attempt["step_results"]
    expected = [answer == key for answer, (_, key) in zip(answers, keys)]
    elapsed_ms = attempt["submitted_at_ms"] - attempt["started_at_ms"]
    limit_ms = round(step["time_limit_s"] * 1000)
    reason = attempt["submit_reason"]
    if (len(answers) != len(keys) or any(answer not in ("", "A", "B", "C", "D") for answer in answers)
            or any(type(value) is not bool for value in results) or results != expected
            or type(attempt["score"]) is not int or attempt["score"] != round(100 * sum(results) / len(keys))
            or attempt["full_program_passed"] is not all(results) or attempt["needs_review"] is not False
            or attempt.get("score_provisional") is not False or attempt.get("grading_context") != "quiz"
            or not ((reason == "timeout" and elapsed_ms == limit_ms)
                    or (reason == "submit" and 0 <= elapsed_ms < limit_ms))):
        raise ValueError(f"Attempt {attempt['id']} disagrees with the objective key or timer")


def reconcile(session, attempts, blocks, responses, events, items):
    from backend.metrics import METRIC_EVENT_TYPES, block_rows

    if session["protocol_version"] == interactive.V3:
        from analysis.visual import validate_records
        validate_records(session, attempts, responses, events)

    joins = ("session_key", "participant_code", "protocol_version", "is_pilot", "data_origin")
    for record in [*attempts, *responses, *events, *items, *blocks]:
        if any(record.get(field) != session[field] for field in joins):
            raise ValueError("Record metadata disagrees with the session")

    if not session["is_pilot"] and "reference_intro" in session["provenance"]["runtime"]["effective_time_limits_s"]:
        from backend.counterbalance import study_cell

        created = [event["payload"] for event in events if event["type"] == "session_created"]
        if len(created) != 1:
            raise ValueError("Missing or duplicate allocation event")
        allocation = created[0]
        cell = study_cell(allocation["seed"], allocation["slot"])
        if (cell != (session["order_letter"], session["rotation"])
                or cell != (allocation["planned_order"], allocation["planned_rotation"])):
            raise ValueError("Study session disagrees with its shuffled allocation")
    grouped_events = {}
    tracked = {"problem_submission_pending", "attempt_graded", "problem_submitted"}
    for event in events:
        if event["type"] in tracked:
            per_step = grouped_events.setdefault(event["step_index"], {})
            if event["type"] in per_step:
                raise ValueError("Duplicate submission event")
            per_step[event["type"]] = event["payload"]

    expected = []
    for attempt in attempts:
        submission = grouped_events.pop(attempt["step_index"], {})
        answers, reason = attempt["answers"], attempt["submit_reason"]
        if (submission.get("problem_submission_pending") != {
                "answers": answers, "reason": reason, "submitted_at_ms": attempt["submitted_at_ms"]}
                or submission.get("problem_submitted") != {"answers": answers, "reason": reason}
                or submission.get("attempt_graded", {}).get("attempt_id") != attempt["id"]):
            raise ValueError("Submission or grading events disagree with the attempt")
        step = session["plan"][attempt["step_index"]]
        for question_id, answer, correct in zip(step["question_ids"], attempt["answers"], attempt["step_results"]):
            expected.append({
                **{name: session[name] for name in joins},
                "attempt_id": attempt["id"], "step_index": attempt["step_index"], "block_index": step["block_index"],
                "problem_id": step["problem_id"], "role": attempt["role"], "form": step.get("form"),
                "page": step.get("page"), "question_id": question_id, "option_id": answer, "correct": correct,
            })
    if items != expected:
        raise ValueError("Item export disagrees with the raw attempts")
    if any(set(events) != {"problem_submission_pending"} for events in grouped_events.values()):
        raise ValueError("Finalized submission event has no attempt")
    if any(event["type"] in {"code_run", "time_extended"} for event in events):
        raise ValueError("Incompatible code execution or extension event")

    seen = set()
    for response in responses:
        index = response["step_index"]
        step = session["plan"][index]
        if (index in seen or index < 0 or step["type"] == "done" or step["problem_id"] is not None
                or response["step_type"] != step["type"] or response["block_index"] != step["block_index"]
                or response["submitted_at_ms"] < response["started_at_ms"]):
            raise ValueError("Duplicate or incompatible step response")
        seen.add(index)
    derived = []
    if session["status"] != "created":
        derived = block_rows(SimpleNamespace(**session), [SimpleNamespace(**row) for row in attempts],
                             [SimpleNamespace(**row) for row in responses],
                             [SimpleNamespace(**row) for row in events if row["type"] in METRIC_EVENT_TYPES])
    if session["protocol_version"] in interactive.COUNT_PROTOCOLS:
        interactive.validate_responses(responses, blocks)
    else:
        # A combined export can add a blank count column to historical rows.
        for row in derived:
            if row.get("predicted_correct") is None:
                row.pop("predicted_correct", None)
        blocks = [{k: v for k, v in row.items() if k != "predicted_correct" or v is not None} for row in blocks]
    if blocks != derived:
        raise ValueError("Block measures disagree with raw responses, attempts or events")


def materials_paths(content, texts, default_content, default_texts, protocol=PROTOCOL):
    folder = {interactive.V3: "visual", interactive.PROTOCOL: "interactive", PROTOCOL: "dual-domain"}[protocol]
    return (default_content.parent / folder if content == default_content else Path(content),
            default_texts.parent / f"{folder}-texts.json" if texts == default_texts else Path(texts))


def materials(content, texts, legacy_texts, protocol=PROTOCOL):
    from backend.dual_domain import load_banks, make_problems, participant_texts
    from backend.provenance import mcq_content_snapshot, mcq_key

    visual = protocol in interactive.COUNT_PROTOCOLS
    banks = load_banks(content, protocol=protocol)
    copy = participant_texts(legacy_texts, texts, interactive=visual)
    return (mcq_content_snapshot(banks, copy, content_dir=content, include_assets=protocol == interactive.V3),
            mcq_key(make_problems(banks)))
