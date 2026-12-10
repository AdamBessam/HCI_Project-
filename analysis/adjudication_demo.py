"""Exercise the complete adjudication workflow on 18 invented sessions and 162 records."""

import argparse
import random
import sys
from itertools import chain
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.adjudicate import (CONTENT, RATING_FIELDS, RESOLUTION_FIELDS, digest, prepare, resolve,
                                 sensitivity, write_json, write_table)  # noqa: E402
from backend.counterbalance import assign  # noqa: E402
from backend.content import load_problems  # noqa: E402
from backend.plan import build_plan  # noqa: E402
from backend.scoring import score_answers  # noqa: E402


def demo_source():
    rng = random.Random(64)
    problems = load_problems()
    participants, attempts, blocks, labels = [], [], [], {}
    grading_cache = {}
    for number in range(1, 19):
        _, _, assignment = assign(number)
        plan = build_plan(assignment)
        if not any(step["type"] == "pre_test" for step in plan):
            plan = list(chain.from_iterable(({
                **step, "type": "pre_test", "problem_id": f"{dict(two_pointers='tp', sliding_window='sw', prefix_sums='ps')[step['subtopic']]}_pre",
            }, step) if step["type"] == "version_intro" else (step,) for step in plan))
            plan = [{**step, "index": index} for index, step in enumerate(plan)]
        keys = {"session_key": f"fixture-key-{number}", "data_origin": "synthetic", "is_pilot": False,
                "protocol_version": "paper-aligned-v1"}
        participants.append({**keys, "code": f"SIM{number:03}", "status": "completed", "plan": plan})
        blocks.extend({**keys, "block_index": i, "session_complete": True} for i in range(1, 4))
        for step in plan:
            if step["type"] not in {"pre_test", "post_test"}:
                continue
            problem = problems[step["problem_id"]]
            intended = [rng.random() < (.55 if problem.role == "pre" else .80) for _ in range(4)]
            actual = [blank if correct else "" for blank, correct in zip(problem.reference_blanks, intended)]
            if problem.id == "tp_post2" and number % 3 == 0:
                actual = [*problem.reference_blanks]
                actual[2] = "numbers.__getitem__(left) != numbers.__getitem__(right)"
                intended = [True] * 4
            cache_key = problem.id, tuple(actual)
            if cache_key not in grading_cache:
                grading_cache[cache_key] = score_answers(problem, actual)
            score = grading_cache[cache_key]
            attempt_id = len(attempts) + 1
            labels[attempt_id] = intended
            attempts.append({**keys, "id": attempt_id, "block_index": step["block_index"], "step_index": step["index"],
                             "problem_id": problem.id, "role": problem.role, "answers": actual,
                             "step_results": score.step_results, "score": score.score,
                             "full_program_passed": score.full_program_passed, "needs_review": score.needs_review})
    return {"sha256": {"content/problems.json": digest(CONTENT)}, "participants": participants, "attempts": attempts, "blocks": blocks}, labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700)
    dump = args.out / "invented_dump.json"
    data, labels = demo_source()
    write_json(dump, data)
    bundle = args.out / "packet"
    key = prepare(dump, bundle, "synthetic")
    paths = [args.out / "reviewer_a.csv", args.out / "reviewer_b.csv"]
    disputed = []
    for index, path in enumerate(paths):
        rows = []
        for review_id, record in key["entries"].items():
            answer = labels[record["attempt_id"]].copy()
            note = ""
            if index == 1 and record["attempt_id"] % 7 == 0:
                answer[0] = not answer[0]
                note = "Intentionally disagreed in this demonstration."
                disputed.append({"review_id": review_id, "step": "step_1", "resolver": "SYNTHETIC-C",
                                  "decision": int(not answer[0]), "reason": "Restore the authored semantic judgment."})
            rows.append({"review_id": review_id, "reviewer": f"SYNTHETIC-{index + 1}", "note": note,
                         **{f"step_{i}": int(value) for i, value in enumerate(answer, 1)}})
        write_table(path, RATING_FIELDS, rows)
    arguments = (bundle / "custody/key.json", bundle / "reviewers/packet.json", *paths)
    print(resolve(*arguments, args.out / "draft_review"))
    resolutions = args.out / "resolutions.csv"
    write_table(resolutions, RESOLUTION_FIELDS, disputed)
    print(resolve(*arguments, args.out / "completed_review", resolutions))
    print(sensitivity(args.out / "completed_review/results_PRIVATE.json", args.out / "sensitivity"))


if __name__ == "__main__":
    main()
