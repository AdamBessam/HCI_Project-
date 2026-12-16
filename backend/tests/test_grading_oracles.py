from pathlib import Path
import pytest

from analysis.audit_scoring import cross_check
from backend.content import load_problems, EXPECTED_PROBLEM_IDS, fill_skeleton, load_raw_problems
from backend.grading_oracles import oracle_cases
from backend.grading_profiles import profiles
from backend.scoring import find_failures


# The semantic grader is tested on the skeletons it was written for: the content before the pilot amendment of
# 16 Dec 2026 (the current problems use simpler skeletons and are scored by reference substitution or as quizzes).
SEMANTIC_CONTENT = Path(__file__).parent / "fixtures" / "problems-before-16dec.json"


@pytest.fixture(scope="module")
def problems():
    return load_problems(SEMANTIC_CONTENT)


def test_frozen_hidden_suite_agrees_with_independent_oracles():
    content = load_raw_problems(SEMANTIC_CONTENT)
    cross_check(content)
    for row in content:
        assert len(row["tests"]) >= 8
        assert all(test["args"] != row["example"]["args"] for test in row["tests"])


@pytest.mark.parametrize("problem_id", [row["id"] for row in load_raw_problems(SEMANTIC_CONTENT)])
def test_supported_contexts_on_generated_oracle_cases(problems, problem_id):
    problem = problems[problem_id]
    for context, blanks in profiles(problem):
        failures = find_failures(fill_skeleton(problem.skeleton, blanks), problem, oracle_cases(problem_id, seed=92173))
        assert failures == [], (context, failures)
