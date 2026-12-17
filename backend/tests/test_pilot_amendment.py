"""Pilot amendment of 16 Dec 2026: one post-test per block, simpler code problems, prefix-sums tests as quizzes."""

import re

import pytest

from backend.content import EXPECTED_PROBLEM_IDS, NUM_BLANKS, Problem
from backend.counterbalance import assign
from backend.grading_profiles import has_semantic_profile
from backend.plan import build_plan
from backend.runner import run_example
from backend.scoring import score_answers
from backend.sessions import public_problem


def test_one_post_test_per_block():
    plan = build_plan(assign(1)[2])
    for block_index in (1, 2, 3):
        steps = [step for step in plan if step["block_index"] == block_index]
        assert [step["type"] for step in steps].count("post_test") == 1
        assert [step["problem_id"] for step in steps if step["type"] == "post_test"][0].endswith("_post1")


QUIZ = {
    "id": "x_pre", "subtopic": None, "role": "pre", "kind": "quiz", "title": "Example quiz",
    "statement": "Answer the four questions.",
    "questions": [{"prompt": f"Question {i}", "options": ["a", "b", "c", "d"], "answer": i % 4} for i in range(4)],
    "reference_blanks": ["0", "1", "2", "3"], "hints": None, "review_status": "draft",
}


def test_current_content_is_beginner_code_only(problems):
    """Team decision (16 Dec 2026): loops, lists and strings, all as short code blanks, no quiz."""
    assert {p.subtopic for p in problems.values()} == {None, "loops", "lists", "strings"}
    assert not any(p.is_quiz for p in problems.values())


def test_quiz_format_stays_available_and_scores_25_per_answer():
    quiz = Problem.model_validate(QUIZ)
    assert score_answers(quiz, quiz.reference_blanks).score == 100
    assert score_answers(quiz, [""] * NUM_BLANKS).score == 0
    result = score_answers(quiz, ["0", "1", "2", "0"])
    assert (result.score, result.step_results, result.needs_review) == (75, [True, True, True, False], False)
    payload = public_problem(quiz)
    assert payload["kind"] == "quiz" and all(set(q) == {"prompt", "options"} for q in payload["questions"])
    assert run_example(quiz, ["0"] * NUM_BLANKS)["error"]


def test_quiz_needs_four_questions_and_no_code_fields():
    with pytest.raises(ValueError):
        Problem.model_validate({**QUIZ, "questions": QUIZ["questions"][:3], "reference_blanks": ["0", "1", "2"]})
    with pytest.raises(ValueError):
        Problem.model_validate({**QUIZ, "skeleton": "def f():\n    {{0}}\n"})


@pytest.mark.parametrize("problem_id", [pid for pid in EXPECTED_PROBLEM_IDS if pid != "tutorial"])
def test_simpler_code_problems(problems, problem_id):
    problem = problems[problem_id]
    assert not has_semantic_profile(problem)  # new skeletons: reference substitution, then blind review
    assert all(len(blank) <= 30 for blank in problem.reference_blanks)
    # No tuple updates, generator expressions or inline conditionals in the answers.
    assert not any(re.search(r",.*=|\bfor\b.*\bin\b|\bif\b.*\belse\b", blank) for blank in problem.reference_blanks)
    assert score_answers(problem, problem.reference_blanks).score == 100
    wrong = list(problem.reference_blanks)
    wrong[1] = "None"
    result = score_answers(problem, wrong)
    assert result.score == 75 and result.needs_review == (problem.role in ("pre", "post"))


def test_no_post_test_repeats_its_pre_test(problems):
    for prefix in ("lp", "ls", "st"):
        pre, post = problems[f"{prefix}_pre"], problems[f"{prefix}_post1"]
        assert pre.function_name != post.function_name and pre.statement != post.statement
        assert pre.reference_blanks != post.reference_blanks


# --- the optional extra minute on practice problems --------------------------------------------------------------

from backend.models import Event  # noqa: E402
from backend.tests.api_helpers import go_to_step, new_participant, query, state, url  # noqa: E402


@pytest.fixture
def token(engine, clock):
    return new_participant(engine).token


def extend(client, token, step_index):
    return client.post(url(token, "extend"), json={"step_index": step_index})


def test_practice_problem_can_be_extended_once_by_one_minute(client, engine, token, clock):
    current = go_to_step(client, token, "training")
    i = current["step"]["index"]
    assert current["extension"] == {"used": False, "available": True, "seconds": 60}
    clock.advance(200)
    extended = extend(client, token, i)
    assert extended.status_code == 200
    assert extended.json()["remaining_ms"] == 100_000 and extended.json()["extension"]["used"] is True
    assert extend(client, token, i).status_code == 409  # only once
    [event] = query(engine, Event, type="time_extended")
    assert event.step_index == i and event.payload == {"extra_ms": 60_000, "remaining_ms_before": 40_000}
    clock.advance(99)
    assert state(client, token)["step"]["index"] == i  # still open thanks to the extra minute
    clock.advance(2)
    assert state(client, token)["step"]["index"] != i  # then the timer ends as usual


def test_tests_and_expired_problems_cannot_be_extended(client, token, clock):
    current = go_to_step(client, token, "pre_test")
    assert current["extension"] is None
    assert extend(client, token, current["step"]["index"]).status_code == 409
    i = go_to_step(client, token, "training")["step"]["index"]
    assert extend(client, token, i + 1).status_code == 409  # not the current step
