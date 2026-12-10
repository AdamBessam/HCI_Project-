"""Run the frozen, labelled grading benchmark using disposable runner processes."""

import argparse
import csv
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.content import Example, load_problems  # noqa: E402
from backend.scoring import score_answers, score_reference_substitution  # noqa: E402

FIXTURES = Path(__file__).resolve().with_name("grading_fixtures")


def cases(problems):
    labelled = [case for name in ("benchmark.json", "independent_cases.json")
                for case in json.loads((FIXTURES / name).read_text(encoding="utf-8"))]
    references = [{"id": f"reference-{key}", "set": "reference", "problem": key, "kind": "reference",
                   "labels": [True] * 4, "rationale": "Canonical four-step solution."} for key in problems]
    for case in references + labelled:
        answers = case.get("answers", list(problems[case["problem"]].reference_blanks))
        for index, value in case.get("changes", {}).items():
            answers[int(index) - 1] = value
        yield {**case, "answers": answers}


def measured(grader, problem, answers):
    start = time.perf_counter()
    result = grader(problem, answers)
    return result, 1000 * (time.perf_counter() - start)


def benchmark():
    problems = load_problems()
    old_tests = json.loads((FIXTURES / "pinned_hidden_tests.json").read_text(encoding="utf-8"))
    rows = []
    for case in cases(problems):
        current = problems[case["problem"]]
        pinned = current.model_copy(update={"tests": [Example.model_validate(x) for x in old_tests[current.id]]})
        for name, grader, problem in (("pinned", score_reference_substitution, pinned),
                                      ("substitution-expanded", score_reference_substitution, current),
                                      ("semantic", score_answers, current)):
            score, elapsed = measured(grader, problem, case["answers"])
            comparisons = Counter((label, actual) for label, actual in zip(case["labels"], score.step_results) if label is not None)
            rows.append({"case": case["id"], "set": case["set"], "problem": problem.id, "kind": case["kind"],
                         "grader": name, "rubric_steps": json.dumps(case["labels"]),
                         "awarded_steps": json.dumps(score.step_results), "score": score.score,
                         "full_program_passed": score.full_program_passed, "needs_review": score.needs_review,
                         "review_reasons": " | ".join(score.review_reasons),
                         "true_positive": comparisons[True, True], "true_negative": comparisons[False, False],
                         "false_positive": comparisons[False, True], "false_negative": comparisons[True, False],
                         "unlabelled_steps": case["labels"].count(None), "elapsed_ms": round(elapsed, 2)})
    return rows


def summarize(rows):
    summary = []
    for grader in ("pinned", "substitution-expanded", "semantic"):
        for subset in ("all", "holdout", "independent"):
            group = [r for r in rows if r["grader"] == grader and (subset == "all" or r["set"] == subset)]
            counts = {key: sum(r[key] for r in group) for key in (
                "true_positive", "true_negative", "false_positive", "false_negative", "unlabelled_steps", "needs_review",
            )}
            correct = counts["true_positive"] + counts["true_negative"]
            n = correct + counts["false_positive"] + counts["false_negative"]
            latencies = [r["elapsed_ms"] for r in group]
            summary.append({"grader": grader, "set": subset, "attempts": len(group), "agreement": round(correct / n, 4),
                            "known_steps": n, **counts, "median_ms": round(statistics.median(latencies), 2),
                            "p95_ms": round(statistics.quantiles(latencies, n=20, method="inclusive")[-1], 2)})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "analysis" / "output" / "grading_benchmark")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = benchmark()
    summary = summarize(rows)
    for name, data in (("cases.csv", rows), ("summary.csv", summary)):
        with (args.out / name).open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
