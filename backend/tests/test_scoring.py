import pytest

from backend import scoring
from backend.content import fill_skeleton
from backend.scoring import ScoreResult, find_failures, score_answers, values_match

SW_REFERENCE = ["sum(steps[:k])", "range(k, len(steps))", "total + steps[i] - steps[i - k]", "max(best, total)"]


# --- comparing values ---------------------------------------------------------------


def test_lists_and_tuples_are_equal():
    assert values_match([5, 8], (5, 8))
    assert values_match((5, 8), [5, 8])
    assert values_match([[0, 2], [1, 3]], [(0, 2), (1, 3)])
    assert not values_match([1, 2], [1, 2, 3])
    assert not values_match([5, 8], [8, 5])


def test_none_strings_and_ints_need_exact_equality():
    assert values_match(None, None)
    assert not values_match(None, 0)
    assert not values_match([], None)
    assert values_match("B", "B")
    assert not values_match("B", "b")
    assert values_match(13, 13)
    assert not values_match(13, 14)


def test_floats_use_a_tolerance():
    assert values_match(0.1 + 0.2, 0.3)
    assert values_match(13.0, 13)
    assert not values_match(4.333, 4.33)


def test_floats_are_rounded_when_the_problem_asks():
    assert values_match(13 / 3, 4.33, round_decimals=2)
    assert values_match([13.5, 14.0], [13.5, 14], round_decimals=2)
    assert not values_match(4.35, 4.33, round_decimals=2)


def test_booleans_only_match_booleans():
    assert values_match(True, True)
    assert values_match(False, False)
    assert not values_match(True, 1)
    assert not values_match(0, False)


# --- blank-substitution scoring -----------------------------------------------------


def test_reference_answers_score_100(problems):
    for problem in problems.values():
        result = score_answers(problem, problem.reference_blanks)
        assert result == ScoreResult([True, True, True, True], 100, True, False)


def test_empty_answers_score_0_without_running_anything(problems, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("nothing should be run for empty blanks")

    monkeypatch.setattr(scoring, "run_function", fail)
    for problem in problems.values():
        result = score_answers(problem, ["", " ", "\n", ""])
        assert result == ScoreResult([False, False, False, False], 0, False, False)


def test_surrounding_whitespace_is_ignored(problems):
    answers = ["  sum(steps[:k])", "range(k, len(steps))  ", " total + steps[i] - steps[i - k] ", "max( best , total )"]
    assert score_answers(problems["sw_pre"], answers).score == 100


def test_equivalent_answer_is_correct(problems):
    answers = SW_REFERENCE[:2] + ["total - steps[i - k] + steps[i]"] + SW_REFERENCE[3:]
    assert score_answers(problems["sw_pre"], answers).score == 100


@pytest.mark.parametrize(
    "blank, wrong_answer",
    [(0, "0"), (1, "range(len(steps))"), (2, "total + steps[i]"), (3, "total")],
)
def test_each_wrong_blank_costs_25(problems, blank, wrong_answer):
    answers = list(SW_REFERENCE)
    answers[blank] = wrong_answer
    result = score_answers(problems["sw_pre"], answers)
    expected_steps = [i != blank for i in range(4)]
    assert result == ScoreResult(expected_steps, 75, False, False)


def test_score_counts_correct_steps(problems):
    answers = [SW_REFERENCE[0], "", "total + steps[i]", SW_REFERENCE[3]]
    result = score_answers(problems["sw_pre"], answers)
    assert result.step_results == [True, False, False, True]
    assert result.score == 50
    assert not result.full_program_passed


def test_syntax_error_in_a_blank_is_only_that_step(problems):
    answers = SW_REFERENCE[:3] + ["max(best, total"]
    result = score_answers(problems["sw_pre"], answers)
    assert result == ScoreResult([True, True, True, False], 75, False, False)


def test_infinite_loop_in_a_blank_counts_as_wrong(problems):
    # iter(int, 1) never stops. The last blank is empty so the full program is not run (keeps the test at ~2 s).
    answers = [SW_REFERENCE[0], "iter(int, 1)", SW_REFERENCE[2], ""]
    result = score_answers(problems["sw_pre"], answers)
    assert result.step_results == [True, False, True, False]
    assert result.score == 50


def test_different_valid_approach_is_flagged_for_review(problems):
    # Start from an empty window and only count it once it has k values: valid, but not the reference steps.
    answers = [
        "0",
        "range(len(steps))",
        "total + steps[i] - (steps[i - k] if i >= k else 0)",
        "max(best, total) if i >= k - 1 else best",
    ]
    result = score_answers(problems["sw_pre"], answers)
    assert result == ScoreResult([False, False, True, True], 50, True, True)


def test_tutorial_wrong_start_value_fails_on_negative_numbers(problems):
    answers = ["0", "range(1, len(values))", "values[i] > best", "values[i]"]
    assert score_answers(problems["tutorial"], answers).step_results == [False, True, True, True]


def test_answers_must_have_four_items(problems):
    with pytest.raises(ValueError):
        score_answers(problems["sw_pre"], SW_REFERENCE[:3])


def test_find_failures_explains_what_went_wrong(problems):
    problem = problems["sw_pre"]
    code = fill_skeleton(problem.skeleton, SW_REFERENCE[:3] + ["total"])
    failures = find_failures(code, problem)
    assert failures[0] == "args [[3, 8, 2, 9, 4, 1], 2]: expected 13, got 5"
    assert find_failures(fill_skeleton(problem.skeleton, SW_REFERENCE), problem) == []
