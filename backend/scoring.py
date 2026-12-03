"""Automatic scoring by blank substitution (SPEC §8.2).

For each blank i: take the REFERENCE solution, replace only blank i with the participant's
answer, and run all hidden tests. Step i is correct if every test passes.
score = 25 x number of correct steps.
"""

import math
from dataclasses import dataclass

from backend.content import NUM_BLANKS, Example, Problem, clean_answer, fill_skeleton
from backend.runner import run_function

FLOAT_TOLERANCE = 1e-6


@dataclass
class ScoreResult:
    step_results: list[bool]  # one per blank
    score: int  # 0, 25, 50, 75 or 100
    full_program_passed: bool  # the participant's own complete program passes all tests
    needs_review: bool  # full program passes but score < 100 (maybe a different valid approach)


def values_match(actual, expected, round_decimals=None) -> bool:
    """Compare a returned value with the expected one.

    - tuples and lists are the same thing (JSON has no tuples);
    - if a float is involved: compare with abs_tol=1e-6, after rounding `actual`
      to `round_decimals` decimals when the problem asks for rounding;
    - booleans only match booleans (True is not 1);
    - everything else: exact equality.
    """
    if isinstance(actual, bool) or isinstance(expected, bool):
        return isinstance(actual, bool) and isinstance(expected, bool) and actual == expected

    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if isinstance(actual, float) or isinstance(expected, float):
            if round_decimals is not None:
                actual = round(actual, round_decimals)
            return math.isclose(actual, expected, rel_tol=0, abs_tol=FLOAT_TOLERANCE)
        return actual == expected

    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(
            values_match(a, e, round_decimals) for a, e in zip(actual, expected)
        )

    if isinstance(actual, dict) and isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            values_match(actual[key], expected[key], round_decimals) for key in actual
        )

    return actual == expected


def find_failures(code: str, problem: Problem, tests: list[Example] | None = None) -> list[str]:
    """Run `code` on the problem's hidden tests (or on `tests`).

    Returns one message per failed test; an empty list means everything passed.
    """
    if tests is None:
        tests = problem.tests
    result = run_function(code, problem.function_name, [test.args for test in tests])
    if result.error:
        return [result.error]

    failures = []
    for test, call in zip(tests, result.calls):
        if not call.ok:
            failures.append(f"args {test.args}: {call.error}")
        elif not values_match(call.value, test.expected, problem.round_decimals):
            failures.append(f"args {test.args}: expected {test.expected!r}, got {call.value_repr}")
    return failures


def passes_all_tests(code: str, problem: Problem) -> bool:
    return not find_failures(code, problem)


def score_answers(problem: Problem, answers: list[str]) -> ScoreResult:
    """Score the 4 blank answers of one submitted problem."""
    if len(answers) != NUM_BLANKS:
        raise ValueError(f"expected {NUM_BLANKS} answers, got {len(answers)}")

    step_results = []
    for i in range(NUM_BLANKS):
        if clean_answer(answers[i]) == "":
            step_results.append(False)  # empty blank: incorrect, nothing to run
            continue
        blanks = list(problem.reference_blanks)
        blanks[i] = answers[i]
        step_results.append(passes_all_tests(fill_skeleton(problem.skeleton, blanks), problem))

    score = 25 * sum(step_results)

    all_filled = all(clean_answer(answer) != "" for answer in answers)
    full_program_passed = all_filled and passes_all_tests(fill_skeleton(problem.skeleton, answers), problem)

    return ScoreResult(
        step_results=step_results,
        score=score,
        full_program_passed=full_program_passed,
        needs_review=full_program_passed and score < 100,
    )
