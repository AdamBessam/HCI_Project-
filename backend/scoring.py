"""Grade four semantic solution steps and record whole-program correctness separately."""

import math
from dataclasses import dataclass, field

from backend.content import NUM_BLANKS, Example, Problem, clean_answer, fill_skeleton
from backend.grading_oracles import expected_output, oracle_cases
from backend.grading_profiles import PAIR_SUM, has_semantic_profile
from backend.runner import RunnerUnavailable, run_function
from backend.semantic_grading import assess_steps

FLOAT_TOLERANCE = 1e-6
SCORER_VERSION = "semantic-context-v3"
MCQ_SCORER_VERSION = "objective-mcq-v1"


@dataclass
class ScoreResult:
    step_results: list[bool]  # one per blank
    score: int  # 0, 25, 50, 75 or 100
    full_program_passed: bool  # the participant's own complete program passes all tests
    needs_review: bool  # step evidence is incomplete or conflicting
    context: str | None = field(default=None, compare=False)
    review_reasons: tuple[str, ...] = field(default=(), compare=False)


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
            try:
                return math.isclose(actual, expected, rel_tol=0, abs_tol=FLOAT_TOLERANCE)
            except OverflowError:
                return False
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


def valid_output(problem, test, actual, reference_only=False):
    if reference_only:
        return values_match(actual, test.expected, problem.round_decimals)
    if problem.id in PAIR_SUM:
        pairs = expected_output(problem.id, test.args)
        return any(values_match(actual, pair) for pair in pairs) if pairs else actual is None
    return values_match(actual, test.expected)


def find_failures(code: str, problem: Problem, tests: list[Example] | None = None, *, reference_only=False) -> list[str]:
    """Run `code` on the problem's hidden tests (or on `tests`).

    Returns one message per failed test; an empty list means everything passed.
    """
    if tests is None:
        tests = problem.tests
    result = run_function(code, problem.function_name, [test.args for test in tests])
    if result.error:
        return [result.error]

    if len(result.calls) != len(tests):
        raise RunnerUnavailable("The code runner did not return every test result.")

    failures = []
    for test, call in zip(tests, result.calls):
        if not call.ok:
            failures.append(f"args {test.args}: {call.error}")
        elif not valid_output(problem, test, call.value, reference_only):
            failures.append(f"args {test.args}: expected {test.expected!r}, got {call.value_repr}")
    return failures


def passes_all_tests(code: str, problem: Problem) -> bool:
    return not find_failures(code, problem)


def score_reference_substitution(problem: Problem, answers: list[str]) -> ScoreResult:
    """Reference-relative grader retained for the offline comparison."""
    if len(answers) != NUM_BLANKS:
        raise ValueError(f"expected {NUM_BLANKS} answers, got {len(answers)}")

    step_results = []
    for i in range(NUM_BLANKS):
        if clean_answer(answers[i]) == "":
            step_results.append(False)  # empty blank: incorrect, nothing to run
            continue
        blanks = list(problem.reference_blanks)
        blanks[i] = answers[i]
        step_results.append(not find_failures(fill_skeleton(problem.skeleton, blanks), problem, reference_only=True))

    score = 25 * sum(step_results)

    all_filled = all(clean_answer(answer) != "" for answer in answers)
    full_program_passed = all_filled and not find_failures(
        fill_skeleton(problem.skeleton, answers), problem, reference_only=True,
    )

    return ScoreResult(
        step_results=step_results,
        score=score,
        full_program_passed=full_program_passed,
        needs_review=full_program_passed and score < 100,
    )


GENERIC_REVIEW_REASON = "no semantic profile for this task: blind review required"


def score_quiz(problem: Problem, answers: list[str]) -> ScoreResult:
    steps = [clean_answer(answer) == reference for answer, reference in zip(answers, problem.reference_blanks)]
    return ScoreResult(steps, round(100 * sum(steps) / len(steps)), all(steps), False, "quiz")


def score_answers(problem: Problem, answers: list[str]) -> ScoreResult:
    count = len(problem.questions) if problem.is_quiz else NUM_BLANKS
    if len(answers) != count:
        raise ValueError(f"expected {count} answers, got {len(answers)}")
    if problem.is_quiz:
        return score_quiz(problem, answers)
    if not has_semantic_profile(problem):  # provisional automatic score; attempted pre/post-tests are reviewed
        result = score_reference_substitution(problem, answers)
        complete = result.score == 100 and result.full_program_passed  # reference-equivalent: nothing to review
        review = problem.role in ("pre", "post") and any(clean_answer(answer) for answer in answers) and not complete
        return ScoreResult(result.step_results, result.score, result.full_program_passed, review,
                           "reference substitution", (GENERIC_REVIEW_REASON,) if review else ())
    all_filled = all(clean_answer(answer) for answer in answers)
    tests = problem.tests + oracle_cases(problem.id)
    full_program_passed = bool(all_filled and not find_failures(fill_skeleton(problem.skeleton, answers), problem, tests))
    assessment = assess_steps(problem, answers, tests, full_program_passed)
    return ScoreResult(assessment.steps, 25 * sum(assessment.steps), full_program_passed,
                       bool(assessment.review_reasons), assessment.context, assessment.review_reasons)
