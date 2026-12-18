"""Validate session-time provenance against one explicitly frozen release."""

import argparse
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis import mcq_release

CANDIDATE = HERE / "release_manifest.json"
CONTENT = ROOT / "content/problems.json"
TEXTS = ROOT / "content/texts.json"
RUBRIC = HERE / "SCORING_MANUAL.md"
RUBRIC_VERSION = "semantic-rubric-draft-v3"  # simpler scaffolds and quizzes (16 Dec 2026)
# Frozen releases may name an earlier manual; its archived copy must then be supplied with --rubric.
KNOWN_RUBRIC_VERSIONS = {"semantic-rubric-draft-v1", "semantic-rubric-draft-v2", RUBRIC_VERSION}


def rubric_version(path) -> str:
    """The version named in the manual's own first line, so a record can never claim another manual."""
    match = re.search(r"Version `(semantic-rubric-[\w.-]+)`", Path(path).read_text(encoding="utf-8"))
    if not match or match.group(1) not in KNOWN_RUBRIC_VERSIONS:
        raise ValueError(f"Unknown scoring manual version in {path}")
    return match.group(1)
PAPER_PROTOCOL = "paper-aligned-v1"
MEASUREMENT_VERSION = "block-metrics-v1"
PROVENANCE_VERSION = "session-provenance-v1"
COOLDOWN_PROVENANCE_VERSION = "session-provenance-v2"
MANIFEST_VERSION = "study-release-v1"
ROLE_BY_STEP = {"pre_test": "pre", "training": "train", "post_test": "post", "tutorial": "tutorial"}
CONTENT_FIELDS = ("problems_sha256", "hidden_tests_sha256", "hints_sha256", "questionnaire_sha256", "participant_texts_sha256")
SCORER_HASHES = ("semantic_grading_sha256", "grading_profiles_sha256", "grading_oracles_sha256")
RUNTIME_FIELDS = (
    "time_scale", "base_time_limits_s", "effective_time_limits_s", "integrity_away_limit_s", "manipulation_check",
    "external_tutor", "python", "host_system", "host_architecture", "code_runner", "code_runner_image", "execution_timeout_s",
    "runner_response_timeout_s", "docker_limits",
)
TIMED_STEPS = {"tutorial", "pre_test", "training", "post_test", "break"}


class ReleaseError(ValueError):
    def __init__(self, flow):
        self.flow = flow
        failed = [f"{r['session_key']} ({r['release_detail']})" for r in flow if r["release_status"] == "rejected"]
        super().__init__("Release validation rejected " + ", ".join(failed))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fingerprint(value, label, size=64):
    if not isinstance(value, str) or re.fullmatch(f"[0-9a-f]{{{size}}}", value) is None:
        raise ValueError(f"Invalid {label} fingerprint")
    return value


def duration(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"Invalid {label} duration")
    return float(value)


def release_invariants(provenance, measurement_version):
    """Project session setup fields shared within a release. The assignment and plan hash stay per session."""
    if provenance["protocol_version"] in mcq_release.PROTOCOLS:
        return mcq_release.invariants(provenance, measurement_version)
    version = provenance["schema_version"]
    if (version not in (PROVENANCE_VERSION, COOLDOWN_PROVENANCE_VERSION) or provenance["protocol_version"] != PAPER_PROTOCOL
            or measurement_version != MEASUREMENT_VERSION):
        raise ValueError("Unsupported provenance, protocol or measurement version")
    build = provenance["build"]
    implementation = build["scoring_implementation"]
    if not isinstance(implementation, str) or not re.fullmatch(r"(?:blank-substitution|semantic-context)-v[1-9]\d*", implementation):
        raise ValueError("Unsupported scoring implementation")
    hashes = ("scoring_sha256", "runner_sha256", "harness_sha256")
    if implementation.startswith("semantic-context-"):
        hashes += SCORER_HASHES
    frontend = build["frontend"]
    commit = fingerprint(build["commit"], "application commit", 40)
    if build["checkout_dirty"] is not False or frontend["checkout_dirty"] is not False or frontend["commit"] != commit:
        raise ValueError("Invalid clean-build or frontend provenance")
    frozen_build = {"commit": commit, "checkout_dirty": False, "scoring_implementation": implementation,
                    "frontend": {"commit": commit, "checkout_dirty": False,
                                 "artifact_sha256": fingerprint(frontend["artifact_sha256"], "frontend")},
                    **{field: fingerprint(build[field], field) for field in hashes}}
    content = {field: fingerprint(provenance["content"][field], field) for field in CONTENT_FIELDS}
    runtime = {field: provenance["runtime"][field] for field in RUNTIME_FIELDS}
    for key in ("time_scale", "integrity_away_limit_s", "execution_timeout_s"):
        runtime[key] = duration(runtime[key], key)
    if version == COOLDOWN_PROVENANCE_VERSION:
        cooldown = provenance["runtime"].get("hint_cooldown")
        # The interval is a setting (HINT_COOLDOWN_SECONDS, whole seconds from 5 to 60; 30 by default).
        base_ms = cooldown.get("base_interval_ms") if isinstance(cooldown, dict) else None
        if type(base_ms) is not int or base_ms % 1000 or not 5_000 <= base_ms <= 60_000:
            base_ms = 30_000
        expected = {
            "policy": "elapsed-since-revelation-v1",
            "base_interval_ms": base_ms,
            "effective_interval_ms": max(1, round(base_ms * runtime["time_scale"])),
        }
        # ["system", "learner"]: equal pacing (first pilots). ["system"]: the learner may request any level at
        # any time. []: no interval in any condition (paper §2.6).
        conditions = cooldown.get("conditions") if isinstance(cooldown, dict) else None
        if conditions in (["system", "learner"], ["system"], []):
            expected["conditions"] = conditions
        if (cooldown != expected or type(cooldown["base_interval_ms"]) is not int
                or type(cooldown["effective_interval_ms"]) is not int):
            raise ValueError("Invalid or missing hint cooldown policy")
        runtime["hint_cooldown"] = cooldown
    elif "hint_cooldown" in provenance["runtime"]:
        raise ValueError("Historical provenance cannot carry a hint cooldown policy")
    base, effective = runtime["base_time_limits_s"], runtime["effective_time_limits_s"]
    if (not isinstance(base, dict) or not isinstance(effective, dict) or set(base) != TIMED_STEPS
            or {key for key, value in effective.items() if value is not None} != TIMED_STEPS):
        raise ValueError("Missing or unexpected experimental timers")
    for step in TIMED_STEPS:
        actual = duration(effective[step], step)
        if actual != duration(base[step], step) * runtime["time_scale"]:
            raise ValueError(f"Inconsistent effective timer for {step}")
    if runtime["manipulation_check"] is not True or runtime["external_tutor"] is not False:
        raise ValueError("Incompatible manipulation check or external tutor setting")
    if any(not isinstance(runtime[key], str) or not runtime[key] for key in ("python", "host_system", "host_architecture")):
        raise ValueError("Missing runner environment")
    if runtime["code_runner"] == "docker":
        if (not isinstance(runtime["code_runner_image"], str)
                or not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", runtime["code_runner_image"])
                or not isinstance(runtime["docker_limits"], dict) or not runtime["docker_limits"]):
            raise ValueError("Missing pinned container or container limits")
        duration(runtime["runner_response_timeout_s"], "runner response")
    elif runtime["code_runner"] != "local" or any(runtime[key] is not None for key in
                                                    ("code_runner_image", "runner_response_timeout_s", "docker_limits")):
        raise ValueError("Invalid runner configuration")
    return {"schema_version": version, "protocol_version": PAPER_PROTOCOL,
            "measurement_version": MEASUREMENT_VERSION, "build": frozen_build, "content": content, "runtime": runtime}


def load_manifest(path=CANDIDATE):
    manifest = read_json(path)
    try:
        if manifest["manifest_version"] != MANIFEST_VERSION:
            raise ValueError("Unknown release manifest version")
        experiment = manifest["experiment"]
        if release_invariants(experiment, experiment["measurement_version"]) != experiment:
            raise ValueError("Unexpected or missing fields in release manifest")
        if experiment["protocol_version"] in mcq_release.PROTOCOLS:
            if manifest["rubric"] != {"version": mcq_release.SCORER}:
                raise ValueError("Invalid objective scoring manifest")
        else:
            if manifest["rubric"]["version"] not in KNOWN_RUBRIC_VERSIONS:
                raise ValueError("Unknown rubric version")
            fingerprint(manifest["rubric"]["sha256"], "rubric")
        canonical_hash(manifest)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Malformed release manifest {path}") from error
    return manifest


def materials_fingerprints(content, texts):
    problems, hints, hidden = {}, {}, {}
    for row in read_json(content):
        item = {"example_display": None, "round_decimals": None, **row}
        key = item["id"]
        if key in problems:
            raise ValueError(f"Duplicate problem {key} in task material")
        hints[key] = item.pop("hints")
        hidden[key] = item.pop("tests")
        problems[key] = item
    wording = read_json(texts)
    return {"problems_sha256": canonical_hash(problems), "hidden_tests_sha256": canonical_hash(hidden),
            "hints_sha256": canonical_hash(hints), "participant_texts_sha256": canonical_hash(wording),
            "questionnaire_sha256": canonical_hash({key: wording[key] for key in ("prediction", "questionnaire")})}


def differing_fields(expected, actual, prefix=""):
    if isinstance(expected, dict) and isinstance(actual, dict):
        return [field for key in sorted(expected.keys() | actual.keys())
                for field in differing_fields(expected.get(key), actual.get(key), prefix + key + ".")]
    return [] if expected == actual else [prefix.rstrip(".")]


def validate_materials(manifest, content=CONTENT, texts=TEXTS, rubric=RUBRIC):
    experiment = manifest["experiment"]
    if experiment["protocol_version"] in mcq_release.PROTOCOLS:
        content, texts = mcq_release.materials_paths(content, texts, CONTENT, TEXTS, experiment["protocol_version"])
        fingerprints, keys = mcq_release.materials(content, texts, TEXTS, experiment["protocol_version"])
        changed = differing_fields(experiment, {**experiment, "content": fingerprints, "objective_keys": keys})
        if changed:
            raise ValueError("Frozen multiple-choice material mismatch: " + ", ".join(changed))
        return
    changed = differing_fields(experiment["content"], materials_fingerprints(content, texts))
    if changed:
        raise ValueError("Frozen task or participant material mismatch: " + ", ".join(changed))
    if digest(rubric) != manifest["rubric"]["sha256"] or rubric_version(rubric) != manifest["rubric"]["version"]:
        raise ValueError("Scoring manual differs from the frozen release rubric")


def session_cohort(session):
    pilot = session.get("is_pilot")
    if session.get("data_origin") == "synthetic" and type(pilot) is bool:
        return "synthetic"
    if session.get("data_origin") == "recorded" and type(pilot) is bool:
        return "pilot" if pilot else "real"
    return "unknown"


def session_invariants(session, measurement_version):
    provenance = session.get("provenance")
    if (not isinstance(provenance, dict)
            or session.get("provenance_status") not in (PROVENANCE_VERSION, COOLDOWN_PROVENANCE_VERSION, *mcq_release.SCHEMAS)):
        raise ValueError("Missing session-time provenance")
    if (provenance["schema_version"] != session["provenance_status"]
            or provenance["is_pilot"] is not session["is_pilot"] or provenance["protocol_version"] != session["protocol_version"]
            or provenance["runtime"]["time_scale"] != session["time_scale"]):
        raise ValueError("Session metadata conflicts with its provenance")
    plan = session["plan"]
    if not plan or provenance["plan_sha256"] != canonical_hash(plan):
        raise ValueError("Participant plan fingerprint disagrees with provenance")
    limits = provenance["runtime"]["effective_time_limits_s"]
    if (set(limits) != {step["type"] for step in plan} or any(step["time_limit_s"] != limits[step["type"]] for step in plan)
            or any(step["index"] != i for i, step in enumerate(plan))):
        raise ValueError("Participant plan disagrees with the frozen timing or step indices")
    experiment = release_invariants(provenance, measurement_version)
    if experiment["protocol_version"] in mcq_release.PROTOCOLS:
        mcq_release.validate_plan(session, experiment)
    return experiment


def validate_attempts(session, attempts, implementation):
    seen = set()
    plan = session["plan"]
    for attempt in attempts:
        index = attempt["step_index"]
        if type(index) is not int or not 0 <= index < len(plan) or index in seen:
            raise ValueError("Duplicate or invalid attempt step")
        step = plan[index]
        if (ROLE_BY_STEP.get(step["type"]) != attempt["role"] or attempt["problem_id"] != step["problem_id"]
                or attempt["block_index"] != step["block_index"] or attempt["protocol_version"] != session["protocol_version"]):
            raise ValueError("Attempt disagrees with the frozen participant plan")
        if attempt.get("scorer_version") != implementation:
            raise ValueError(f"Attempt {attempt['id']} scorer version disagrees with session release")
        if implementation == mcq_release.SCORER:
            mcq_release.validate_grade(attempt, step, session["provenance"]["objective_keys"][step["problem_id"]])
            seen.add(index)
            continue
        score, results, answers = attempt["score"], attempt["step_results"], attempt["answers"]
        if (type(score) is not int or len(results) != 4 or any(type(value) is not bool for value in results)
                or score != 25 * sum(results) or len(answers) != 4 or any(not isinstance(value, str) for value in answers)):
            raise ValueError(f"Attempt {attempt['id']} has malformed raw grading evidence")
        seen.add(index)


def validate_cohort(dump, manifest, cohort, *, exclude_other_releases=False):
    """Fail closed by default. Explicit selection can omit a different, internally valid release."""
    participants = {row["session_key"]: row for row in dump["participants"]}
    if len(participants) != len(dump["participants"]) or not all(participants):
        raise ValueError("Missing or duplicate session keys in dump")
    attempts, blocks = defaultdict(list), defaultdict(list)
    for field, groups in (("attempts", attempts), ("blocks", blocks)):
        for row in dump[field]:
            if row["session_key"] not in participants:
                raise ValueError(f"Orphan record in dump {field}")
            groups[row["session_key"]].append(row)
    if len({a["id"] for a in dump["attempts"]}) != len(dump["attempts"]):
        raise ValueError("Duplicate attempt IDs in dump")
    expected = manifest["experiment"]
    expected_protocol = expected["protocol_version"]
    if expected_protocol == mcq_release.interactive.V3:
        from analysis.visual import validate_header
        validate_header(dump, exclude_other_releases)
    mcq = expected_protocol in mcq_release.PROTOCOLS
    raw = {field: defaultdict(list) for field in ("step_responses", "events", "quiz_items")} if mcq else {}
    for field, groups in raw.items():
        for row in dump[field]:
            if row["session_key"] not in participants:
                raise ValueError(f"Orphan record in dump {field}")
            groups[row["session_key"]].append(row)
    flow = []
    selected_origin = "synthetic" if cohort == "synthetic" else "recorded"
    for key, session in participants.items():
        origin = session_cohort(session)
        protocol = session.get("protocol_version")
        status, detail = "selected", ""
        break_fields = {}
        if not protocol and session.get("data_origin") == selected_origin and origin in (cohort, "unknown"):
            status, detail = "rejected", "Missing explicit protocol version"
        elif protocol in {PAPER_PROTOCOL, *mcq_release.PROTOCOLS} and protocol != expected_protocol and origin == cohort:
            status = "other_release" if exclude_other_releases else "rejected"
            detail = f"Incompatible study protocol {protocol}"
        elif protocol != expected_protocol:
            status = "legacy_or_unknown_protocol"
        elif origin == "unknown":
            status = "rejected" if session.get("data_origin") in (selected_origin, None) else "unknown_origin"
            detail = "Missing or invalid data origin or pilot status"
        elif origin != cohort and expected_protocol != mcq_release.interactive.V3:
            status = "other_cohort"
        else:
            try:
                measurement = dump.get("measurement_versions", {}).get(protocol, dump["measurement_version"])
                actual = session_invariants(session, measurement)
                if any(row["measurement_version"] != actual["measurement_version"] for row in blocks[key]):
                    raise ValueError("Block measurement version disagrees with the release")
                validate_attempts(session, attempts[key], actual["build"]["scoring_implementation"])
                if mcq:
                    mcq_release.reconcile(session, attempts[key], blocks[key],
                                          raw["step_responses"][key], raw["events"][key], raw["quiz_items"][key])
                if protocol == mcq_release.interactive.V3:
                    from analysis.visual import break_observation
                    break_fields = break_observation(session["plan"], raw["step_responses"][key], raw["events"][key])
                changed = differing_fields(expected, actual)
                if origin != cohort:
                    status = "other_cohort"
                if changed:
                    status = "other_release" if exclude_other_releases else "rejected"
                    detail = "Incompatible release fields: " + ", ".join(changed)
            except (KeyError, TypeError, AttributeError, IndexError, ValueError) as error:
                status, detail = "rejected", str(error)
        flow.append({"session_key": key, "cohort": origin, "protocol_version": protocol,
                     "release_status": status, "release_detail": detail,
                     **({**dict.fromkeys(("break_status", "break_s", "break_suggested_s")), **break_fields}
                        if expected_protocol == mcq_release.interactive.V3 else {})})
    if any(row["release_status"] == "rejected" for row in flow):
        raise ReleaseError(flow)
    return {row["session_key"] for row in flow if row["release_status"] == "selected"}, flow


def freeze(dump, session_key, content=CONTENT, texts=TEXTS, rubric=RUBRIC):
    witnesses = [p for p in dump["participants"] if p["session_key"] == session_key]
    if len(witnesses) != 1 or session_cohort(witnesses[0]) != "pilot":
        raise ValueError("Select one explicitly marked recorded pilot rehearsal session")
    witness = witnesses[0]
    protocol = witness["protocol_version"]
    measurement = dump.get("measurement_versions", {}).get(protocol, dump["measurement_version"])
    experiment = session_invariants(witness, measurement)
    attempts = [a for a in dump["attempts"] if a["session_key"] == session_key]
    blocks = [b for b in dump["blocks"] if b["session_key"] == session_key]
    experimental_steps = {step["index"] for step in witnesses[0]["plan"] if step["type"] in ("pre_test", "training", "post_test")}
    if protocol in mcq_release.PROTOCOLS:
        if (experiment["runtime"]["time_scale"] != 1 or witness["status"] != "completed"
                or len(experimental_steps) != 12 or len(blocks) != 2
                or any(b["session_complete"] is not True for b in blocks)
                or experimental_steps != {a["step_index"] for a in attempts}):
            raise ValueError("Freeze a completed, scored, full-duration multiple-choice pilot")
        manifest = {"manifest_version": MANIFEST_VERSION, "experiment": experiment,
                    "rubric": {"version": mcq_release.SCORER}}
        validate_materials(manifest, content, texts, rubric)
        validate_cohort(dump, manifest, "pilot", exclude_other_releases=protocol != mcq_release.interactive.V3)
        return manifest
    if (experiment["runtime"]["code_runner"] != "docker" or experiment["runtime"]["time_scale"] != 1
            or witnesses[0]["status"] != "completed"
            or len(experimental_steps) not in (12, 15) or len(blocks) != 3  # 12 since one post-test per block
            or any(b["session_complete"] is not True or b["measurement_version"] != dump["measurement_version"] for b in blocks)
            or not experimental_steps.issubset({a["step_index"] for a in attempts})):
        raise ValueError("Freeze a completed, scored full-duration technical rehearsal on the pinned Docker runner")
    validate_attempts(witnesses[0], attempts, experiment["build"]["scoring_implementation"])
    manifest = {"manifest_version": MANIFEST_VERSION, "experiment": experiment,
                "rubric": {"version": rubric_version(rubric), "sha256": digest(rubric)}}
    validate_materials(manifest, content, texts, rubric)
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Freeze a candidate release from one named technical rehearsal session.")
    for name in ("dump", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--session-key", required=True)
    for name, default in (("content", CONTENT), ("texts", TEXTS), ("rubric", RUBRIC)):
        parser.add_argument(f"--{name}", type=Path, default=default)
    args = parser.parse_args()
    try:
        manifest = freeze(read_json(args.dump), args.session_key, args.content, args.texts, args.rubric)
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(manifest, file, indent=2, sort_keys=True, allow_nan=False)
            file.write("\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Cannot freeze release. {error}\n")
    print(f"Candidate release {canonical_hash(manifest)}")


if __name__ == "__main__":
    main()
