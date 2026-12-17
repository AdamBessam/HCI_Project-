import json
from pathlib import Path

import pytest

from backend import scoring
from backend.content import load_problems, Example, fill_skeleton
from backend.grading_profiles import PREFIX, WINDOWS
from backend.scoring import ScoreResult, find_failures, score_answers, score_reference_substitution, values_match


# The semantic grader is tested on the skeletons it was written for: the content before the pilot amendment of
# 16 Dec 2026 (the current problems use simpler skeletons and are scored by reference substitution or as quizzes).
SEMANTIC_CONTENT = Path(__file__).parent / "fixtures" / "problems-before-16dec.json"


@pytest.fixture(scope="module")
def problems():
    return load_problems(SEMANTIC_CONTENT)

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
    assert not values_match(10 ** 400, 0.1)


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
        # replacement post-tests are always sent to blind review (R17)
        assert result == ScoreResult([True, True, True, True], 100, True, False)  # reference-equivalent: no review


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
    assert result.step_results == expected_steps
    assert result.score == 75 and not result.full_program_passed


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


PINNED = Path(__file__).resolve().parents[2] / "analysis/grading_fixtures/pinned_hidden_tests.json"


@pytest.mark.parametrize("problem_id,old_score,answers", [
    ("sw_pre", 50, ["0", "range(len(steps))", "total + steps[i] - (steps[i-k] if i >= k else 0)",
                    "max(best, total) if i >= k - 1 else best"]),
    ("tp_train2", 75, ["left, right = 0, -1", "left < len(word) // 2", "word[left] != word[right]",
                       "left, right = left + 1, right - 1"]),
    ("ps_pre", 25, ["[0] * (len(sales) + 1)", "range(-1, len(sales) - 1)", "prefix[day] + sales[day + 1]",
                    "prefix[j] - (prefix[i - 1] if i else 0)"]),
])
def test_coordinated_solutions_earn_credit_in_their_own_context(problems, problem_id, old_score, answers):
    problem = problems[problem_id]
    assert score_reference_substitution(problem, answers).score == old_score
    assert score_answers(problem, answers) == ScoreResult([True] * 4, 100, True, False)


def test_old_sliding_window_coverage_loophole_is_closed(problems):
    problem = problems["sw_pre"]
    old_tests = [Example.model_validate(row) for row in json.loads(PINNED.read_text())[problem.id]]
    old_problem = problem.model_copy(update={"tests": old_tests})
    answers = ["sum(steps[:k]) if k <= 3 else 0", *SW_REFERENCE[1:]]
    assert score_reference_substitution(old_problem, answers) == ScoreResult([True] * 4, 100, True, False)
    current = score_answers(problem, answers)
    assert current.step_results == [False, True, True, True]
    assert current.score == 75 and not current.full_program_passed


@pytest.mark.parametrize("problem_id", WINDOWS)
def test_one_based_outgoing_loop_and_incomplete_finish(problems, problem_id):
    problem = problems[problem_id]
    data, register, _, _ = WINDOWS[problem_id]
    seed, loop, _, finish = problem.reference_blanks
    alternate = [seed, f"range(1, len({data}) - k + 1)",
                 f"{register} - {data}[i-1] + {data}[i+k-1]", finish]
    assert score_answers(problem, alternate) == ScoreResult([True] * 4, 100, True, False)
    assert score_answers(problem, [*alternate[:3], ""]) == ScoreResult([True, True, True, False], 75, False, False)
    wrong = [seed, loop, f"{register} + {data}[i]", ""]
    assert score_answers(problem, wrong) == ScoreResult([True, True, False, False], 50, False, False)


@pytest.mark.parametrize("problem_id", PREFIX)
def test_prefilled_prefix_table_and_incomplete_query(problems, problem_id):
    problem = problems[problem_id]
    data, *_ = PREFIX[problem_id]
    alternate = [f"[0] + {data}[:1] + [0] * max(0, len({data})-1)", f"range(1, len({data}))",
                 *problem.reference_blanks[2:]]
    assert score_answers(problem, alternate) == ScoreResult([True] * 4, 100, True, False)
    assert score_answers(problem, [*alternate[:3], ""]) == ScoreResult([True, True, True, False], 75, False, False)


@pytest.mark.parametrize("problem_id", ["sw_pre", "sw_train1"])
def test_window_update_cannot_cap_valid_inputs_at_one_hundred(problems, problem_id):
    problem = problems[problem_id]
    data, register, _, _ = WINDOWS[problem_id]
    answers = list(problem.reference_blanks)
    answers[2] = f"{register} + min({data}[i], 100) - {data}[i-k]"
    result = score_answers(problem, answers)
    assert result == ScoreResult([True, True, False, True], 75, False, True)


def test_window_seed_cannot_cap_a_valid_total_at_one_hundred(problems):
    answers = ["min(sum(steps[:k]), 100)", *SW_REFERENCE[1:]]
    assert score_answers(problems["sw_pre"], answers) == ScoreResult([False, True, True, True], 75, False, False)


def test_mirror_comparison_allows_one_element_slices(problems):
    problem = problems["tp_train2"]
    answers = list(problem.reference_blanks)
    answers[2] = "word[left:left+1] != word[right:right+1]"
    assert score_answers(problem, answers) == ScoreResult([True] * 4, 100, True, False)
    answers[2] = "word[left:right+1] != word[left:right+1][::-1]"
    assert score_answers(problem, answers) == ScoreResult([True, True, False, True], 75, True, False)


def test_participant_runtime_error_does_not_invalidate_the_other_observations(problems):
    answers = [*SW_REFERENCE[:3], "best / 0"]
    result = score_answers(problems["sw_pre"], answers)
    assert result == ScoreResult([True, True, True, False], 75, False, True)
    assert result.review_reasons == ("some steps required reference context",)


def test_any_valid_pair_is_accepted_on_ambiguous_inputs(problems):
    from backend.scoring import valid_output

    problem = problems["tp_train1"]
    test = Example(args=[[-3, 0, 2, 5], 2], expected=[-3, 5])
    assert valid_output(problem, test, [0, 2])
    assert not valid_output(problem, test, [2, 0])
    assert not valid_output(problem, test, [-3, -3])
    assert not valid_output(problem, Example(args=[[3], 6], expected=None), [3, 3])


def test_correct_whole_program_can_violate_a_semantic_step(problems):
    problem = problems["sw_pre"]
    answers = list(problem.reference_blanks)
    answers[2] = "sum(steps[i - k + 1:i + 1])"
    result = score_answers(problem, answers)
    assert result == ScoreResult([True, True, False, True], 75, True, False)


def test_unmodelled_method_use_is_flagged(problems):
    problem = problems["tp_train2"]
    answers = list(problem.reference_blanks)
    answers[2] = "word.__getitem__(left) != word.__getitem__(right)"
    result = score_answers(problem, answers)
    assert result.score == 75 and result.full_program_passed and result.needs_review
    assert "unsupported syntax" in result.review_reasons


def test_tutorial_wrong_start_value_fails_on_negative_numbers(problems):
    answers = ["0", "range(1, len(values))", "values[i] > best", "values[i]"]
    assert score_answers(problems["tutorial"], answers).step_results == [False, True, True, True]


@pytest.mark.parametrize("answers,context", [
    (["values[0]", "range(len(values))", "values[i] >= best", "values[i]"], "scan including the first index"),
    (["values[0]", "values", "i > best", "i"], "scan including the first value"),
    (["values[0]", "values[1:]", "best <= i", "max(best, i)"], "scan after the first value"),
    (["float('-inf')", "values", "i > best", "i"], "negative infinity seed with values"),
])
def test_tutorial_scan_contexts_with_negative_tied_and_single_values(problems, answers, context):
    problem = problems["tutorial"]
    cases = [
        Example(args=[[-2.5, -0.75, -3.0, -0.75]], expected=-0.75),
        Example(args=[[-1.5]], expected=-1.5),
    ]
    problem = problem.model_copy(update={"tests": [*problem.tests, *cases]})
    result = score_answers(problem, answers)
    assert result == ScoreResult([True] * 4, 100, True, False)
    assert result.context == context and not result.review_reasons


@pytest.mark.parametrize("blank,answer,steps,whole_program_passed", [
    (0, "0", [False, True, True, True], False),
    (0, "max(values)", [False, True, True, True], True),
    (1, "", [True, False, True, True], False),
    (2, "i < best", [True, True, False, True], False),
    (3, "best", [True, True, True, False], False),
])
def test_tutorial_scores_each_value_based_blank(problems, blank, answer, steps, whole_program_passed):
    answers = ["values[0]", "values", "i > best", "i"]
    answers[blank] = answer
    result = score_answers(problems["tutorial"], answers)
    assert result.step_results == steps
    assert result.score == 75 and result.full_program_passed == whole_program_passed


def test_tutorial_non_numeric_loop_entries_are_wrong_without_invalidating_the_trace(problems):
    answers = ["values[0]", "['bad']", "True", "i"]
    result = score_answers(problems["tutorial"], answers)
    assert result.step_results == [True, False, False, True]
    assert not result.full_program_passed


def test_answers_must_have_four_items(problems):
    with pytest.raises(ValueError):
        score_answers(problems["sw_pre"], SW_REFERENCE[:3])


def test_find_failures_explains_what_went_wrong(problems):
    problem = problems["sw_pre"]
    code = fill_skeleton(problem.skeleton, SW_REFERENCE[:3] + ["total"])
    failures = find_failures(code, problem, [problem.example])
    assert failures[0] == "args [[3, 8, 2, 9, 4, 1], 2]: expected 13, got 5"
    assert find_failures(fill_skeleton(problem.skeleton, SW_REFERENCE), problem) == []
