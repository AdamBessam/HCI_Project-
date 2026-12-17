"""Write simulated exports to exercise the corrected analysis. All values are invented."""

import argparse
import copy
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import release  # noqa: E402
from backend.content import load_problems  # noqa: E402
from backend.counterbalance import LEGACY_SUBTOPICS, SUBTOPICS, assign  # noqa: E402,F401  (LEGACY_SUBTOPICS: for callers)
from backend.export import PARTICIPANT_COLUMNS, to_csv  # noqa: E402
from backend.metrics import BLOCK_COLUMNS, IMI_ITEMS, IMI_POSITIVE, MEASUREMENT_VERSION, PAPER_PROTOCOL, perceived_control  # noqa: E402
from backend.plan import ALL_PROBLEM_PREFIXES as PROBLEM_PREFIX, build_plan  # noqa: E402

EFFECTS = {
    "answer_first": {"gain": 10, "solution": .72, "bias": 13, "control": 3.2, "check": 2.8},
    "system": {"gain": 24, "solution": .32, "bias": 2, "control": 3.7, "check": 3.2},
    "learner": {"gain": 18, "solution": .48, "bias": 6, "control": 5.2, "check": 5.9},
}
TOPIC_DIFFICULTY = {"loops": 8, "lists": 0, "strings": -8, "two_pointers": 8, "sliding_window": 0, "prefix_sums": -8}


def bounded(value, low, high):
    return int(np.clip(round(value), low, high))


def problem_score(value):
    return 25 * bounded(value / 25, 0, 4)


def levels_shown(version, reached, rng):
    if version == "answer_first":
        return [4] if reached else []
    if version == "system":
        return list(range(1, 5 if reached else int(rng.integers(1, 5))))
    if reached:
        return [4] if rng.random() < .5 else [int(rng.integers(1, 4)), 4]
    return [int(rng.integers(1, 4))] if rng.random() < .6 else []


def help_columns(version, chance, rng):
    problems = [levels_shown(version, rng.random() < chance, rng) for _ in range(2)]
    active = [levels for levels in problems if levels]
    gaps = [rng.uniform(4, 22) for levels in active for _ in levels[1:]]
    return {
        "full_solution_share": sum(4 in levels for levels in problems) / 2,
        "jumped_to_solution_count": sum(levels[0] == 4 for levels in active),
        "highest_level_max": max((max(levels) for levels in active), default=0),
        "help_requests": sum(map(len, active)),
        "time_to_first_help_s": round(float(np.mean(rng.uniform(8, 70, len(active)))), 2) if active else None,
        "mean_time_between_hints_s": round(float(np.mean(gaps)), 2) if gaps else None,
    }


def simulate(n, seed=1, topics=SUBTOPICS):
    rng = np.random.default_rng(seed)
    participants, blocks = [], []
    for number in range(1, n + 1):
        order_letter, rotation, assignment = assign(number, topics)
        code = f"SIM{number:03d}"
        skill = rng.normal()
        session = {"session_key": f"synthetic-{seed}-{number}", "participant_code": code, "number": number,
                   "protocol_version": PAPER_PROTOCOL, "is_pilot": False, "data_origin": "synthetic",
                   "order_letter": order_letter, "rotation": rotation}
        participant = {**session, "status": "completed", "time_scale": 1.0, "created_at_ms": 0,
                       "started_at_ms": 1000, "completed_at_ms": 3_000_000,
                       "python_level": bounded(3 + skill, 1, 5), "debrief_comment": "Simulated session"}
        for block_index, (version, subtopic) in enumerate(assignment, start=1):
            participant[f"block{block_index}_version"] = version
            participant[f"block{block_index}_subtopic"] = subtopic
            effect = EFFECTS[version]
            prior = 42 + 14 * skill + TOPIC_DIFFICULTY[subtopic] + rng.normal(0, 11)
            pre = problem_score(prior + rng.normal(0, 13))
            # Lower prior ability raises help use. Exposure carries no causal term in this generator.
            help_data = help_columns(version, np.clip(effect["solution"] - .007 * (prior - 42), .05, .95), rng)
            post1 = problem_score(prior + effect["gain"] + rng.normal(2, 13))  # one post-test since 16 Dec 2026
            post2, post = None, post1
            train = [problem_score(prior + 12 + 19 * help_data["full_solution_share"] + rng.normal(0, 16)) for _ in range(2)]
            predicted = bounded(prior + effect["gain"] + effect["bias"] + rng.normal(0, 12), 0, 100)
            control = effect["control"] + rng.normal(0, .7)
            raw_imi = {}
            for item in IMI_ITEMS:
                value = bounded(control + rng.normal(0, .8), 1, 7)
                raw_imi[item] = value if item in IMI_POSITIVE else 8 - value
            phase_data = {}
            for role, scores, cap in (("pre", [pre], 120), ("train", train, 180), ("post", [post1], 120)):
                durations = [round(float(np.clip(rng.normal(110 - .65 * score, 28), 5, cap)), 2) for score in scores]
                phase_data.update({f"{role}_expected": len(scores), f"{role}_submitted": len(scores),
                                   f"{role}_complete": True, f"{role}_score": sum(scores) / len(scores),
                                   f"time_{role}_s": round(sum(durations), 2), f"{role}_timeout_count": durations.count(cap),
                                   f"{role}_review_count": 0})
            blocks.append({
                **session, **phase_data, **help_data, **raw_imi, "block_index": block_index, "version": version,
                "subtopic": subtopic, "measurement_version": MEASUREMENT_VERSION, "session_status": "completed",
                "session_complete": True, "block_complete": True, "sequence_valid": True, "help_log_valid": True, "admin_skip_count": 0, "session_admin_skip_count": 0,
                "post1_problem_id": f"{PROBLEM_PREFIX[subtopic]}_post1", "post1_score": post1, "post2_score": post2,
                "post_solved": int(post1 == 100), "learning_gain": post - pre,
                "matched_learning_gain": post1 - pre, "predicted": predicted, "gap": predicted - post,
                "absolute_gap": abs(predicted - post), "perceived_control": perceived_control(raw_imi),
                "manip_check": bounded(effect["check"] + rng.normal(0, 1), 1, 7),
                "integrity_flag": False, "needs_review": False,
            })
        participants.append(participant)
    return participants, blocks


def snapshot(participants, blocks, manifest=None):
    """Construct an invented dump in the same shape as the runtime export."""
    manifest = manifest or release.load_manifest()
    stamped, attempts = [], []
    problems = load_problems()
    if any(person[f"block{i}_subtopic"] in LEGACY_SUBTOPICS for person in participants for i in (1, 2, 3)):
        # Sessions with the earlier topics answer the problems of the historical release.
        problems = load_problems(Path(__file__).parent / "grading_fixtures" / "semantic-context-v1-problems.json")
    block_rows = {(row["session_key"], row["block_index"]): row for row in blocks}
    for person in participants:
        plan = build_plan([(person[f"block{i}_version"], person[f"block{i}_subtopic"]) for i in (1, 2, 3)],
                          person["time_scale"])
        provenance = copy.deepcopy(manifest["experiment"])
        # Use the timers frozen in the release, not the app's current ones.
        base_limits = provenance["runtime"]["base_time_limits_s"]
        for step in plan:
            if step["type"] in base_limits:
                step["time_limit_s"] = base_limits[step["type"]] * person["time_scale"]
        provenance.pop("measurement_version")
        provenance.update(is_pilot=person["is_pilot"], plan_sha256=release.canonical_hash(plan))
        stamped.append({**person, "plan": plan, "provenance": provenance, "provenance_status": provenance["schema_version"]})
        for step in plan:
            role = release.ROLE_BY_STEP.get(step["type"])
            if role in (None, "tutorial"):
                continue
            row = block_rows.get((person["session_key"], step["block_index"]))
            if row is None:
                continue
            item = 0 if role == "pre" else int(step["problem_id"][-1]) - 1
            if item >= row[f"{role}_submitted"]:
                continue
            if role == "post":
                value = row[f"post{item + 1}_score"]
            else:
                value = row[f"{role}_score"]
                if value is not None and role == "train":
                    # A mean on the 12.5-point grid can be split into two item scores on the 25-point grid.
                    first = 25 * int(value // 25)
                    value = first if item == 0 else 2 * value - first
            score = int(value or 0)
            earned = [i < score // 25 for i in range(4)]
            problem = problems[step["problem_id"]]
            attempts.append({"id": len(attempts) + 1, "session_key": person["session_key"], "block_index": step["block_index"],
                             "step_index": step["index"], "role": role, "problem_id": problem.id,
                             "protocol_version": person["protocol_version"], "answers": [b if good else "" for b, good in zip(problem.reference_blanks, earned)],
                             "step_results": earned, "score": score, "full_program_passed": all(earned), "needs_review": False,
                             "scorer_version": provenance["build"]["scoring_implementation"]})
    return {"fixture": "Invented sessions modelled on the specified release", "measurement_version": MEASUREMENT_VERSION,
            "participants": stamped, "blocks": blocks, "attempts": attempts}


def write(out_dir, participants, blocks):
    out_dir.mkdir(parents=True, exist_ok=True)
    dump = snapshot(participants, blocks)
    (out_dir / "dump.json").write_text(json.dumps(dump, indent=2) + "\n", encoding="utf-8")
    participant_csv = [{**row, "session_provenance": json.dumps(row["provenance"])} for row in dump["participants"]]
    for filename, columns, rows in (("participants.csv", PARTICIPANT_COLUMNS, participant_csv), ("blocks.csv", BLOCK_COLUMNS, blocks)):
        (out_dir / filename).write_text(to_csv(columns, rows), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=18)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=ROOT / "analysis" / "simulated")
    args = parser.parse_args(argv)
    if args.n < 1:
        parser.error("--n must be at least one")
    write(args.out, *simulate(args.n, args.seed))
    print(f"Wrote {args.n} simulated sessions to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
