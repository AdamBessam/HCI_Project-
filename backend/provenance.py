"""Provenance of the running study, captured before a session opens."""

import json
import platform
import subprocess
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from backend import config, runner
from backend.content import get_problems, study_texts
from backend.dual_domain import study_banks, study_copy, study_problems
from backend.plan import MCQ_TIME_LIMITS, TIME_LIMITS
from backend.scoring import MCQ_SCORER_VERSION, SCORER_VERSION

SCORING_MODULES = ("scoring", "semantic_grading", "grading_profiles", "grading_oracles")
SCHEMA_VERSION = "session-provenance-v2"
MCQ_SCHEMA_VERSION = "session-provenance-mcq-v1"
INTERACTIVE_SCHEMA_VERSION = "session-provenance-mcq-v2"
INTERACTIVE_MEASUREMENT_VERSION = "interactive-block-metrics-v2"  # the same name as backend.metrics
VISUAL_SCHEMA_VERSION = "session-provenance-mcq-v3"
VISUAL_MEASUREMENT_VERSION = "visual-block-metrics-v3"  # the same name as backend.metrics
HINT_COOLDOWN_MS = config.HINT_COOLDOWN_SECONDS * 1000  # set in .env (R01)
# Only the system-controlled version spaces its hints: the learner can request any level at any time (paper §2.6).
HINT_COOLDOWN_CONDITIONS = config.HINT_COOLDOWN_CONDITIONS  # set in .env (R01)


def canonical_hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def git_output(*args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "-C", str(config.ROOT), *args], text=True, stderr=subprocess.DEVNULL, timeout=3
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def frontend_build(path: Path) -> dict | None:
    manifest_path = path / "build-info.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = {file.relative_to(path).as_posix(): sha256(file.read_bytes()).hexdigest()
             for file in sorted(path.rglob("*")) if file.is_file()}
    return {**manifest, "artifact_sha256": canonical_hash(files)}


@lru_cache(maxsize=1)
def build_snapshot() -> dict:
    checkout = git_output("rev-parse", "--show-toplevel")
    commit = git_output("rev-parse", "--verify", "HEAD") if checkout and Path(checkout).resolve() == config.ROOT else None
    if config.APP_BUILD_COMMIT and commit and config.APP_BUILD_COMMIT != commit:
        raise RuntimeError("APP_BUILD_COMMIT differs from the checked-out commit.")
    status = git_output("status", "--porcelain", "--untracked-files=no") if commit else None
    return {
        "commit": commit or config.APP_BUILD_COMMIT,
        "checkout_dirty": bool(status) if status is not None else None,
        "frontend": frontend_build(config.ROOT / "frontend" / "dist"),
        "scoring_implementation": SCORER_VERSION,
        **{f"{name}_sha256": sha256((config.ROOT / "backend" / f"{name}.py").read_bytes()).hexdigest()
           for name in SCORING_MODULES},
        "runner_sha256": sha256(Path(runner.__file__).read_bytes()).hexdigest(),
        "harness_sha256": sha256(runner.HARNESS_SOURCE.encode("utf-8")).hexdigest(),
    }


def problem_record(problem) -> dict:
    """The hashed form of a problem. Code problems keep the record shape used before quizzes existed, so a
    snapshot of unchanged content hashes as it did in earlier releases."""
    record = problem.model_dump(mode="json", exclude={"hints", "tests", "hint_media"})
    if record.get("visual") is None:
        record.pop("visual", None)  # interactive scenes: absent from earlier records
    for question in record.get("questions") or []:
        if question.get("visual") is None:
            question.pop("visual", None)
        if question.get("id") is None:
            del question["id"], question["option_ids"]
    if record["kind"] == "code":
        record.pop("kind")
        record.pop("questions")
    return record


@lru_cache(maxsize=1)
def content_snapshot() -> dict:
    problems, hints, hidden_tests = {}, {}, {}
    for problem_id, problem in get_problems().items():
        problems[problem_id] = problem_record(problem)
        hints[problem_id] = problem.hints
        hidden_tests[problem_id] = [test.model_dump(mode="json") for test in problem.tests]
    texts = study_texts()
    return {
        "problems_sha256": canonical_hash(problems),
        "hints_sha256": canonical_hash(hints),
        "hidden_tests_sha256": canonical_hash(hidden_tests),
        "questionnaire_sha256": canonical_hash({key: texts[key] for key in ("prediction", "questionnaire")}),
        "participant_texts_sha256": canonical_hash(texts),
    }


def session_provenance(plan: list, time_scale: float, is_pilot: bool) -> dict:
    if config.PROTOCOL_VERSION in config.MCQ_PROTOCOLS:
        return mcq_provenance(plan, time_scale, is_pilot)
    return {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": config.PROTOCOL_VERSION,
        "is_pilot": is_pilot,
        "build": build_snapshot(),
        "content": content_snapshot(),
        "runtime": {
            "time_scale": time_scale,
            "base_time_limits_s": dict(TIME_LIMITS),
            "effective_time_limits_s": {step["type"]: step["time_limit_s"] for step in plan},
            "integrity_away_limit_s": config.INTEGRITY_AWAY_LIMIT_S,
            "manipulation_check": True,
            "external_tutor": False,
            "hint_cooldown": {
                "policy": "elapsed-since-revelation-v1",
                "base_interval_ms": HINT_COOLDOWN_MS,
                "effective_interval_ms": max(1, round(HINT_COOLDOWN_MS * time_scale)),
                "conditions": list(HINT_COOLDOWN_CONDITIONS),
            },
            "allow_remote_admin": config.ALLOW_REMOTE_ADMIN,
            "python": platform.python_version(),
            "host_system": platform.system(),
            "host_architecture": platform.machine(),
            "code_runner": config.CODE_RUNNER,
            "code_runner_image": config.CODE_RUNNER_IMAGE if config.CODE_RUNNER == "docker" else None,
            "execution_timeout_s": runner.TIMEOUT_S,
            "runner_response_timeout_s": runner.DOCKER_TIMEOUT_S if config.CODE_RUNNER == "docker" else None,
            "docker_limits": {**runner.DOCKER_LIMITS, "ulimits": list(runner.DOCKER_ULIMITS)}
            if config.CODE_RUNNER == "docker" else None,
        },
        "plan_sha256": canonical_hash(plan),
    }


def asset_digests(content_dir: Path, domains) -> dict[str, str]:
    """sha256 of every file under content_dir/assets/<domain>/, so asset-only edits break provenance equality."""
    digests = {}
    root = (content_dir / "assets").resolve()
    for domain in sorted(domains):
        folder = (root / domain).resolve()
        if not folder.is_dir() or not folder.is_relative_to(root):
            continue
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                digests[file.relative_to(root).as_posix()] = sha256(file.read_bytes()).hexdigest()
    return digests


def mcq_content_snapshot(banks, texts, *, content_dir: Path | None = None, include_assets: bool = False):
    snapshot = {
        "domain_banks_sha256": canonical_hash({key: bank.model_dump(mode="json") for key, bank in banks.items()}),
        "participant_texts_sha256": canonical_hash(texts),
    }
    if include_assets:
        assets = asset_digests(content_dir or config.STUDY_CONTENT_DIR, banks.keys())
        snapshot["assets_sha256"] = canonical_hash(assets)
    return snapshot


def mcq_key(problems):
    return {problem_id: [[question.id, key] for question, key in zip(problem.questions, problem.reference_blanks)]
            for problem_id, problem in problems.items()}


@lru_cache(maxsize=1)
def mcq_snapshot():
    visual = config.PROTOCOL_VERSION == config.VISUAL_PROTOCOL
    return (
        mcq_content_snapshot(study_banks(), study_copy(), content_dir=config.STUDY_CONTENT_DIR, include_assets=visual),
        mcq_key(study_problems()),
    )


def mcq_provenance(plan, time_scale, is_pilot):
    content, keys = mcq_snapshot()
    build = build_snapshot()
    visual = config.PROTOCOL_VERSION == config.VISUAL_PROTOCOL
    interactive = config.PROTOCOL_VERSION == config.INTERACTIVE_PROTOCOL
    schema = VISUAL_SCHEMA_VERSION if visual else INTERACTIVE_SCHEMA_VERSION if interactive else MCQ_SCHEMA_VERSION
    m_ver = VISUAL_MEASUREMENT_VERSION if visual else INTERACTIVE_MEASUREMENT_VERSION if interactive else None
    return {
        "schema_version": schema,
        "protocol_version": config.PROTOCOL_VERSION,
        **({"measurement_version": m_ver} if m_ver else {}),
        "is_pilot": is_pilot,
        "data_origin": "synthetic" if config.SYNTHETIC_CONTENT else "recorded",
        "build": {
            **{field: build[field] for field in ("commit", "checkout_dirty", "frontend", "scoring_sha256")},
            "scoring_implementation": MCQ_SCORER_VERSION,
        },
        "content": content,
        "objective_keys": keys,
        "runtime": {
            "time_scale": time_scale,
            "base_time_limits_s": dict(MCQ_TIME_LIMITS),
            "effective_time_limits_s": {step["type"]: step["time_limit_s"] for step in plan},
            "integrity_away_limit_s": config.INTEGRITY_AWAY_LIMIT_S,
            "manipulation_check": True,
            "hint_cooldown": None,
            "training_extensions": False,
        },
        "plan_sha256": canonical_hash(plan),
    }
