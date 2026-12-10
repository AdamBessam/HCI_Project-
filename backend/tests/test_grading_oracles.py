import pytest

from analysis.audit_scoring import cross_check
from backend.content import EXPECTED_PROBLEM_IDS, fill_skeleton, load_raw_problems
from backend.grading_oracles import oracle_cases
from backend.grading_profiles import profiles
from backend.scoring import find_failures


def test_frozen_hidden_suite_agrees_with_independent_oracles():
    content = load_raw_problems()
    cross_check(content)
    for row in content:
        assert len(row["tests"]) >= 8
        assert all(test["args"] != row["example"]["args"] for test in row["tests"])


@pytest.mark.parametrize("problem_id", EXPECTED_PROBLEM_IDS)
def test_supported_contexts_on_generated_oracle_cases(problems, problem_id):
    problem = problems[problem_id]
    for context, blanks in profiles(problem):
        failures = find_failures(fill_skeleton(problem.skeleton, blanks), problem, oracle_cases(problem_id, seed=92173))
        assert failures == [], (context, failures)
