"""Exercise the complete adjudication workflow on 18 invented sessions and 162 records."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import analyze, release, simulate  # noqa: E402
from analysis.adjudicate import RATING_FIELDS, RESOLUTION_FIELDS, prepare, resolve, write_json, write_table  # noqa: E402
from backend.content import load_problems  # noqa: E402
from backend.scoring import SCORER_VERSION, score_answers  # noqa: E402


def demo_source(manifest):
    participants, blocks = simulate.simulate(18, seed=64)
    dump = simulate.snapshot(participants, blocks, manifest)
    problems = load_problems()
    alternate = {
        "sw_pre": ("sum(steps[:k])", "range(1, len(steps) - k + 1)", "total - steps[i-1] + steps[i+k-1]", ""),
        "tp_post2": (*problems["tp_post2"].reference_blanks[:2],
                     "numbers.__getitem__(left) != numbers.__getitem__(right)", problems["tp_post2"].reference_blanks[3]),
    }
    automatic = {key: score_answers(problems[key], answers) for key, answers in alternate.items()}
    rows = {(b["session_key"], b["block_index"]): b for b in blocks}
    labels = {}
    for attempt in dump["attempts"]:
        if attempt["role"] not in ("pre", "post"):
            continue
        label = list(attempt["step_results"])
        block = rows[attempt["session_key"], attempt["block_index"]]
        key = attempt["problem_id"]
        if key in alternate and block["number"] % 3 == 0:
            result = automatic[key]
            label = [True, True, True, key != "sw_pre"]
            attempt.update(answers=alternate[key], score=result.score, step_results=result.step_results,
                           full_program_passed=result.full_program_passed, needs_review=result.needs_review)
            if attempt["role"] == "pre":
                block["pre_score"] = result.score
                block["pre_review_count"] = int(result.needs_review)
            else:
                block["post2_score"] = result.score
                block["post_review_count"] = int(result.needs_review)
            block["needs_review"] = bool(block["pre_review_count"] or block["post_review_count"])
            block["post_score"] = (block["post1_score"] + block["post2_score"]) / 2
            block["post_solved"] = int(block["post1_score"] == 100) + int(block["post2_score"] == 100)
            block["learning_gain"] = block["post_score"] - block["pre_score"]
            block["matched_learning_gain"] = block["post1_score"] - block["pre_score"]
            block["gap"] = block["predicted"] - block["post_score"]
            block["absolute_gap"] = abs(block["gap"])
        labels[attempt["id"]] = label
    return dump, labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = release.load_manifest(args.release)
    if manifest["experiment"]["build"]["scoring_implementation"] != SCORER_VERSION:
        parser.error(f"The release must match the running scorer ({SCORER_VERSION}).")
    args.out.mkdir(mode=0o700)
    dump = args.out / "dump.json"
    data, labels = demo_source(manifest)
    write_json(dump, data)
    bundle = args.out / "packet"
    key = prepare(dump, bundle, "synthetic", manifest=manifest)
    paths = [args.out / "reviewer_a.csv", args.out / "reviewer_b.csv"]
    disputed = []
    inject_disagreement = set(sorted(labels)[6::7])
    for index, path in enumerate(paths):
        rows = []
        for review_id, record in key["entries"].items():
            answer = labels[record["attempt_id"]].copy()
            note = ""
            if index == 1 and record["attempt_id"] in inject_disagreement:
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
    for mode in ("automatic", "adjudicated"):
        code = analyze.main(["--data", str(args.out), "--out", str(args.out / mode), "--cohort", "synthetic",
                             "--release", str(args.release),
                             "--score-mode", mode, "--judgments", str(args.out / "completed_review/results_PRIVATE.json")])
        if code:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
