"""Reconcile the six exports of one complete, full-duration technical rehearsal."""

import argparse
import ast
import csv
import json
import subprocess
import traceback
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import mean
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
PHASES = {"pre": "pre_test", "train": "training", "post": "post_test"}


def canonical_hash(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode()).hexdigest()


def source_at(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=ROOT)


def read_rows(directory, name):
    with (directory / f"{name}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check_provenance(session, frontend, expected_scale, expected_cooldown=("system",), expected_seconds=30):
    snapshot = session["provenance"]
    runtime = snapshot["runtime"]
    build = snapshot["build"]
    assert snapshot["protocol_version"] == session["protocol_version"] == "paper-aligned-v1"
    assert snapshot["is_pilot"] is session["is_pilot"] is True
    assert runtime["time_scale"] == session["time_scale"] == expected_scale
    assert snapshot["plan_sha256"] == canonical_hash(session["plan"])
    assert session["provenance_status"] == snapshot["schema_version"]
    assert snapshot["schema_version"] in {"session-provenance-v1", "session-provenance-v2"}
    if snapshot["schema_version"] == "session-provenance-v2":
        assert runtime["hint_cooldown"] == {
            "policy": "elapsed-since-revelation-v1", "base_interval_ms": expected_seconds * 1000,
            "effective_interval_ms": max(1, round(expected_seconds * 1000 * expected_scale)),
            "conditions": list(expected_cooldown),
        }
    else:
        assert "hint_cooldown" not in runtime
    assert UUID(session["session_key"]).version == 4
    commit = build["commit"]
    assert build["frontend"]["commit"] == commit
    assert build["checkout_dirty"] is build["frontend"]["checkout_dirty"] is False
    manifest = json.loads((frontend / "build-info.json").read_bytes())
    assert manifest["commit"] == commit
    assert build["frontend"]["artifact_sha256"] == canonical_hash({
        path.relative_to(frontend).as_posix(): sha256(path.read_bytes()).hexdigest()
        for path in frontend.rglob("*") if path.is_file()
    })
    scoring_source = source_at(commit, "backend/scoring.py")
    matching_versions = [
        ast.literal_eval(statement.value) for statement in ast.parse(scoring_source).body
        if isinstance(statement, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "SCORER_VERSION" for target in statement.targets)
    ]
    expected_version = matching_versions[0] if matching_versions else "blank-substitution-v1"
    assert build["scoring_implementation"] == expected_version
    modules = ("semantic_grading", "grading_profiles", "grading_oracles") if matching_versions else ()
    for name in ("scoring", "runner", "harness", *modules):
        assert build[f"{name}_sha256"] == sha256(source_at(commit, f"backend/{name}.py")).hexdigest()

    originals = json.loads(source_at(commit, "content/problems.json"))
    texts = json.loads(source_at(commit, "content/texts.json"))
    problems, hints, hidden_tests = {}, {}, {}
    for problem in originals:
        name = problem["id"]
        hints[name] = problem.pop("hints")
        hidden_tests[name] = problem.pop("tests")
        for field in ("example_display", "round_decimals"):
            problem.setdefault(field, None)
        problems[name] = problem
    assert snapshot["content"] == {
        "problems_sha256": canonical_hash(problems),
        "hints_sha256": canonical_hash(hints),
        "hidden_tests_sha256": canonical_hash(hidden_tests),
        "questionnaire_sha256": canonical_hash({key: texts[key] for key in ("prediction", "questionnaire")}),
        "participant_texts_sha256": canonical_hash(texts),
    }
    assert runtime["manipulation_check"] and not runtime["external_tutor"]
    assert runtime["code_runner"] == "docker" and "@sha256:" in runtime["code_runner_image"]
    assert runtime["base_time_limits_s"] == {"tutorial": 180, "pre_test": 180, "training": 240, "post_test": 180, "break": 120}
    for step in session["plan"]:
        assert step["time_limit_s"] == runtime["effective_time_limits_s"][step["type"]]
        base_limit = runtime["base_time_limits_s"].get(step["type"])
        assert step["time_limit_s"] == (base_limit * expected_scale if base_limit is not None else None)
    return texts


def elapsed(before, after):
    field = "ts_client" if before["ts_client"] is not None and after["ts_client"] is not None else "ts_server"
    return (after[field] - before[field]) / 1000


def seconds_away(events):
    return round(sum(e["payload"].get("away_ms", 0) for e in events if e["type"] == "focus_back") / 1000, 2)


def expected_block(session, block, attempts, responses, events, texts):
    version, subtopic = session["blocks"][block - 1]
    steps = [s for s in session["plan"] if s["block_index"] == block]
    assert [s["type"] for s in steps] == [
        "pre_test", "version_intro", "training", "training", "prediction", "post_test", "post_test", "questionnaire",
    ]
    rows = [a for a in attempts if a["block_index"] == block]
    events = [e for e in events if e["block_index"] == block]
    assert not any(e["type"] == "admin_override" for e in events)
    expected = {key: session[key] for key in (
        "session_key", "participant_code", "protocol_version", "is_pilot", "data_origin", "number", "order_letter", "rotation",
    )}
    expected.update(
        measurement_version="block-metrics-v1", block_index=block, version=version, subtopic=subtopic,
        session_status="completed", session_complete=True, block_complete=True,
        session_admin_skip_count=0, admin_skip_count=0, sequence_valid=True, help_log_valid=True,
    )
    for role, step_type in PHASES.items():
        phase = [a for a in rows if a["role"] == role]
        planned = [s for s in steps if s["type"] == step_type]
        assert [a["step_index"] for a in phase] == [s["index"] for s in planned]
        indexes = {s["index"] for s in planned}
        protection = [e for e in events if e["step_index"] in indexes]
        expected.update({
            f"{role}_expected": len(planned), f"{role}_submitted": len(phase), f"{role}_complete": True,
            f"{role}_score": mean(a["score"] for a in phase),
            f"time_{role}_s": sum(a["submitted_at_ms"] - a["started_at_ms"] for a in phase) / 1000,
            f"{role}_timeout_count": sum(a["submit_reason"] == "timeout" for a in phase),
            f"{role}_review_count": sum(a["needs_review"] for a in phase),
            f"focus_lost_count_{role}": sum(e["type"] == "focus_lost" for e in protection),
            f"time_away_s_{role}": seconds_away(protection),
        })

    training = [s["index"] for s in steps if s["type"] == "training"]
    help_events = [e for e in events if e["type"] == "help_requested"]
    assert {e["step_index"] for e in help_events} <= set(training)
    assert all(e["payload"]["mode"] == version for e in help_events)
    assert not any(e["type"] in {"llm_message", "hint_unlocked", "hint_locked"} for e in events)
    requested = [[e for e in help_events if e["step_index"] == index] for index in training]
    levels = [[e["payload"]["level_shown"] for e in request] for request in requested]
    cooldown = session["provenance"]["runtime"].get("hint_cooldown")
    learner_levels = [3, 1] if cooldown else [3]
    assert levels == {"answer_first": [[4], []], "system": [[1, 2, 3, 4], []], "learner": [learner_levels, []]}[version]
    first_delays, next_delays = [], []
    for index, request in zip(training, requested):
        if request:
            shown = next(e for e in events if e["step_index"] == index and e["type"] == "problem_shown")
            first_delays.append(elapsed(shown, request[0]))
            next_delays.extend(elapsed(a, b) for a, b in zip(request, request[1:]))
            if cooldown and version in cooldown["conditions"]:
                assert all(b["ts_server"] - a["ts_server"] >= cooldown["effective_interval_ms"]
                           for a, b in zip(request, request[1:]))
    expected.update(
        full_solution_share=sum(4 in values for values in levels) / len(training),
        jumped_to_solution_count=sum(values[:1] == [4] for values in levels),
        highest_level_max=max(n for values in levels for n in values),
        help_requests=len(help_events), time_to_first_help_s=round(mean(first_delays), 2),
        mean_time_between_hints_s=round(mean(next_delays), 2) if next_delays else None,
    )

    post1, post2 = [a for a in rows if a["role"] == "post"]
    predicted = responses[block, "prediction"]["predicted"]
    questionnaire = responses[block, "questionnaire"]
    choice = [8 - questionnaire[item["id"]] if item["reversed"] else questionnaire[item["id"]]
              for item in texts["questionnaire"]["items"]]
    expected.update(
        post1_problem_id=post1["problem_id"], post1_score=post1["score"], post2_score=post2["score"],
        post_solved=sum(a["score"] == 100 for a in (post1, post2)),
        learning_gain=expected["post_score"] - expected["pre_score"],
        matched_learning_gain=post1["score"] - expected["pre_score"],
        predicted=predicted, gap=predicted - expected["post_score"], absolute_gap=abs(predicted - expected["post_score"]),
        perceived_control=mean(choice), needs_review=any(a["needs_review"] for a in rows),
        **questionnaire,
    )
    expected.update(dict.fromkeys((
        "legacy_predicted_count", "legacy_count_gap", "legacy_perceived_control", "llm_messages",
        "llm_mean_latency_ms", "llm_cost_usd", "unlock_by_attempt_count", "unlock_by_timer_count",
    )))
    counts = Counter(e["type"] for e in events)
    reasons = []
    limit = session["provenance"]["runtime"]["integrity_away_limit_s"] * session["time_scale"]
    warning = any(
        seconds_away([e for e in events if e["step_index"] == step["index"]]) > limit
        for step in steps if step["type"] in {"pre_test", "post_test"}
    )
    if warning:
        reasons.append("test_away_warning")
    if any(expected[f"focus_lost_count_{role}"] for role in PHASES):
        reasons.append("focus_lost")
    for event_type in ("screenshot_key", "paste_blocked", "fullscreen_exit"):
        expected[f"{event_type}_count"] = counts[event_type]
        if counts[event_type]:
            reasons.append(event_type)
    expected.update(away_warning=warning, integrity_flag=bool(reasons), integrity_reasons="|".join(reasons))
    return expected


def check_csv(actual, expected):
    for key, value in expected.items():
        cell = "" if value is None else str(value)
        assert actual[key] == cell, (key, actual[key], cell)


def check_rehearsal(directory, frontend, expected_scale, expected_cooldown=("system",), expected_seconds=30):
    dump = json.loads((directory / "dump.json").read_bytes())
    [session] = dump["participants"]
    assert session["status"] == "completed" and session["started_at_ms"] < session["completed_at_ms"]
    assert "token" not in session
    assert (session["order_letter"], session["rotation"], len(session["plan"])) == ("A", 0, 30)
    texts = check_provenance(session, frontend, expected_scale, expected_cooldown, expected_seconds)
    scorer_version = session["provenance"]["build"]["scoring_implementation"]
    [participant_csv] = read_rows(directory, "participants")
    responses = {(r["block_index"], r["step_type"]): r["data"] for r in dump["step_responses"]}
    participant_expected = {k: session[k] for k in participant_csv if k in session}
    participant_expected.update(responses[None, "background"], debrief_comment=responses[None, "debrief"]["comment"])
    for index, (version, subtopic) in enumerate(session["blocks"], 1):
        participant_expected.update({f"block{index}_version": version, f"block{index}_subtopic": subtopic})
    assert set(participant_csv) == {*participant_expected, "session_provenance"}
    check_csv(participant_csv, participant_expected)
    assert json.loads(participant_csv["session_provenance"]) == session["provenance"]

    for field in ("attempts", "events", "step_responses", "blocks"):
        assert all(r["session_key"] == session["session_key"] for r in dump[field])

    amounts = {}
    for csv_name, dump_name, id_column, json_column in (
        ("attempts", "attempts", "attempt_id", None), ("events", "events", "event_id", "payload"),
        ("responses", "step_responses", "response_id", "data"),
    ):
        csv_rows = read_rows(directory, csv_name)
        raw_rows = {r["id"]: r for r in dump[dump_name]}
        assert set(raw_rows) == {int(row[id_column]) for row in csv_rows}
        assert len(raw_rows) == len(csv_rows)
        for row in csv_rows:
            raw = raw_rows[int(row[id_column])]
            check_csv(row, {k: v for k, v in raw.items() if k in row and k not in {json_column, "review_reasons"}})
            if json_column:
                assert json.loads(row[json_column]) == raw[json_column]
            if csv_name == "attempts":
                step = session["plan"][raw["step_index"]]
                check_csv(row, {"version": step["version"], "subtopic": step["subtopic"]})
                assert raw["problem_id"] == step["problem_id"]
                assert sum(raw["step_results"]) * 25 == raw["score"]
                if scorer_version != "blank-substitution-v1":
                    assert json.loads(row["review_reasons"]) == raw["review_reasons"]
                    assert raw["scorer_version"] == scorer_version
                    assert raw["score_provisional"] == raw["needs_review"] == bool(raw["review_reasons"])
                else:
                    assert raw["needs_review"] == (raw["full_program_passed"] and raw["score"] < 100)
                assert float(row["duration_s"]) == (raw["submitted_at_ms"] - raw["started_at_ms"]) / 1000
                for index, (answer, correct) in enumerate(zip(raw["answers"], raw["step_results"]), 1):
                    assert row[f"answer_{index}"] == answer and row[f"step_{index}_correct"] == str(correct)
        amounts[csv_name] = len(csv_rows)

    events = dump["events"]
    if scorer_version != "blank-substitution-v1":
        grading_events = [e for e in events if e["type"] == "attempt_graded"]
        assert len(grading_events) == len(dump["attempts"])
        results = {attempt["id"]: attempt for attempt in dump["attempts"]}
        assert {e["payload"]["attempt_id"] for e in grading_events} == set(results)
        for event in grading_events:
            payload = event["payload"]
            attempt = results[payload["attempt_id"]]
            assert event["step_index"] == attempt["step_index"] and event["problem_id"] == attempt["problem_id"]
            assert all(payload[key] == attempt[key] for key in
                       ("scorer_version", "grading_context", "review_reasons", "score_provisional"))
        inclusive = next(a for a in results.values() if a["problem_id"] == "ps_pre")
        assert inclusive["score"] == 100 and inclusive["grading_context"] == "inclusive prefix indexed from zero"
        conflict = next(a for a in results.values() if a["problem_id"] == "tp_train2")
        assert conflict["score_provisional"] and conflict["full_program_passed"] and conflict["score"] == 75
        assert "unsupported syntax" in conflict["review_reasons"]
    submissions = {e["step_index"]: e["payload"] for e in events if e["type"] == "problem_submitted"}
    assert len(submissions) == len(dump["attempts"]) == 16
    for attempt in dump["attempts"]:
        assert submissions[attempt["step_index"]] == {"answers": attempt["answers"], "reason": attempt["submit_reason"]}
    if scorer_version in {"semantic-context-v2", "semantic-context-v3"}:
        accepted = [event for event in events if event["type"] == "problem_submission_pending"]
        by_step = {event["step_index"]: event for event in accepted}
        assert len(accepted) == len(by_step) == len(dump["attempts"])
        for attempt in dump["attempts"]:
            event = by_step[attempt["step_index"]]
            assert event["problem_id"] == attempt["problem_id"]
            assert event["payload"] == {
                **submissions[attempt["step_index"]], "submitted_at_ms": attempt["submitted_at_ms"],
            }
            if attempt["submit_reason"] == "submit":
                assert event["ts_server"] == attempt["submitted_at_ms"]
            else:
                step = session["plan"][attempt["step_index"]]
                deadline = attempt["started_at_ms"] + round(step["time_limit_s"] * 1000)
                assert event["ts_server"] >= attempt["submitted_at_ms"] == deadline
    for kind in ("prediction", "questionnaire"):
        for event in (e for e in events if e["type"] == f"{kind}_submitted"):
            assert event["payload"] == responses[event["block_index"], kind]

    csv_blocks = read_rows(directory, "blocks")
    assert len(csv_blocks) == len(dump["blocks"]) == 3
    for block, (csv_row, json_row) in enumerate(zip(csv_blocks, dump["blocks"]), 1):
        expected = expected_block(session, block, dump["attempts"], responses, events, texts)
        assert set(csv_row) == set(json_row) == set(expected)
        for field, value in expected.items():
            assert json_row[field] == value, (block, field, json_row[field], value)
        check_csv(csv_row, json_row)
        print(f"Block {block} {expected['version']}: {len(expected)} fields verified, "
              f"pre={expected['pre_score']}, post={expected['post_score']}, "
              f"gain={expected['learning_gain']}, gap={expected['gap']}, IMI={expected['perceived_control']:.3f}")

    duration = (session["completed_at_ms"] - session["started_at_ms"]) / 1000
    print(f"Verified {scorer_version} provenance and the six exports, including {amounts['attempts']} attempts, "
          f"{amounts['responses']} responses and {amounts['events']} events. Session duration {duration:.1f} s.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export_dir", type=Path)
    parser.add_argument("--frontend-dist", type=Path, default=ROOT / "frontend" / "dist")
    parser.add_argument("--time-scale", type=float, default=1.0)
    parser.add_argument("--hint-cooldown", choices=("system", "system,learner", "none"), default="system",
                        help="the HINT_COOLDOWN_CONDITIONS used for the rehearsal (decision R01)")
    parser.add_argument("--hint-seconds", type=int, default=30,
                        help="the HINT_COOLDOWN_SECONDS used for the rehearsal (decision R01)")
    args = parser.parse_args()
    cooldown = () if args.hint_cooldown == "none" else tuple(args.hint_cooldown.split(","))
    if not __debug__:  # python -O removes every assert, so nothing would be checked (R13)
        raise SystemExit("Run this checker without -O: its checks are assert statements.")
    try:
        check_rehearsal(args.export_dir, args.frontend_dist, args.time_scale, cooldown, args.hint_seconds)
    except AssertionError as error:  # name the failed check instead of a bare AssertionError (R13)
        frame = traceback.extract_tb(error.__traceback__)[-1]
        raise SystemExit(f"Rehearsal check FAILED at {Path(frame.filename).name}:{frame.lineno} "
                         f"in {frame.name}():\n    {frame.line}") from None
