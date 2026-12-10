"""Check the study's task fixtures against direct solutions and reproduce grading examples."""

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.content import Example, fill_skeleton, load_problems  # noqa: E402
from backend.scoring import find_failures, score_answers  # noqa: E402

PAIR_SUM = {"tp_pre", "tp_train1", "tp_post1"}
ALTERNATIVES = {
    "sw_pre": ["0", "range(len(steps))", "total + steps[i] - (steps[i - k] if i >= k else 0)",
               "max(best, total) if i >= k - 1 else best"],
    "tp_train2": ["left, right = 0, -1", "left < len(word) // 2", "word[left] != word[right]",
                  "left, right = left + 1, right - 1"],
    "ps_pre": ["[0] * (len(sales) + 1)", "range(-1, len(sales) - 1)", "prefix[day] + sales[day + 1]",
               "prefix[j] - (prefix[i - 1] if i else 0)"],
}


def expected_output(problem_id, args):
    data = args[0]
    if problem_id == "tutorial":
        return max(data)
    if problem_id in PAIR_SUM:
        return {(left, right) for left, right in itertools.combinations(data, 2) if left + right == args[1]}
    if problem_id in {"tp_train2", "tp_post2"}:
        return data == data[::-1]
    if problem_id.startswith("sw_"):
        size = args[1]
        windows = [sum(data[i:i + size]) for i in range(len(data) - size + 1)]
        if problem_id == "sw_train1":
            return round(max(windows) / size, 2)
        if problem_id == "sw_train2":
            return sum(value >= args[2] for value in windows)
        return min(windows) if problem_id == "sw_post2" else max(windows)
    if problem_id == "ps_post2":
        a, b = [sum(data[i:j + 1]) for i, j in args[1:]]
        return "A" if a > b else "B"
    totals = [sum(data[i:j + 1]) for i, j in args[1]]
    if problem_id == "ps_train2":
        return [round(total / (j - i + 1), 2) for total, (i, j) in zip(totals, args[1])]
    return totals


def cross_check(content):
    for problem in content:
        problem_id = problem["id"]
        for test in [problem["example"], *problem["tests"]]:
            expected = expected_output(problem_id, test["args"])
            observed = test["expected"]
            if problem_id in PAIR_SUM:
                observed = tuple(observed) if observed is not None else None
                if len(expected) > 1:
                    print(f"Multiple valid pairs for {problem_id} on {test['args']} ({sorted(expected)})")
                matches = observed in expected if expected else observed is None
            else:
                matches = observed == expected
            if not matches:
                raise ValueError(f"Expected output conflicts with the direct solution for {problem_id} on {test['args']}")


def main():
    content = json.loads((ROOT / "content/problems.json").read_text(encoding="utf-8"))
    cross_check(content)
    hidden = sum(len(problem["tests"]) for problem in content)
    repeated = sum(problem["tests"].count(problem["example"]) for problem in content)
    print(f"Checked {len(content)} public examples and {hidden} hidden rows ({repeated} public examples repeated).")
    problems = load_problems()
    for problem_id, blanks in ALTERNATIVES.items():
        print(problem_id, score_answers(problems[problem_id], blanks))
    problem = problems["sw_pre"]
    blanks = ["sum(steps[:k]) if k <= 3 else 0", *problem.reference_blanks[1:]]
    print("Limited first-window calculation", score_answers(problem, blanks))
    args = [[1, 2, 3, 4], 4]
    expected = expected_output("sw_pre", args)
    print("Extra valid case", find_failures(fill_skeleton(problem.skeleton, blanks), problem, [Example(args=args, expected=expected)]))


if __name__ == "__main__":
    main()
