from pathlib import Path

from backend.config import ROOT
from backend.runner import run_example, run_function

ADD = "def add(a, b):\n    return a + b\n"


def test_returns_one_result_per_call():
    result = run_function(ADD, "add", [[1, 2], [[1], [2]], ["a", "b"]])
    assert result.error == ""
    assert all(call.ok for call in result.calls)
    assert [call.value for call in result.calls] == [3, [1, 2], "ab"]


def test_tuples_come_back_as_lists_but_display_as_tuples():
    call = run_function("def pair(a, b):\n    return (a, b)\n", "pair", [[5, 8]]).calls[0]
    assert call.value == [5, 8]
    assert call.value_repr == "(5, 8)"


def test_json_types_round_trip():
    call = run_function("def f():\n    return [None, True, 2.5, 'A', {'k': 1}]\n", "f", [[]]).calls[0]
    assert call.value == [None, True, 2.5, "A", {"k": 1}]


def test_printed_output_is_captured_per_call():
    code = "def f(x):\n    print('x is', x)\n    return x\n"
    result = run_function(code, "f", [[1], [2]])
    assert [call.stdout for call in result.calls] == ["x is 1\n", "x is 2\n"]


def test_exception_reports_the_line_in_the_participant_code():
    code = "def f(x):\n    y = 1\n    return x / 0\n"
    call = run_function(code, "f", [[1]]).calls[0]
    assert not call.ok
    assert call.error == "Line 3: ZeroDivisionError: division by zero"


def test_one_failing_call_does_not_stop_the_others():
    result = run_function("def f(xs):\n    return xs[0]\n", "f", [[[]], [[4]]])
    assert not result.calls[0].ok and "IndexError" in result.calls[0].error
    assert result.calls[1].ok and result.calls[1].value == 4


def test_syntax_error():
    result = run_function("def f(x):\n    return x +\n", "f", [[1]])
    assert result.calls == []
    assert result.error.startswith("Line 2: SyntaxError")


def test_missing_function():
    result = run_function(ADD, "subtract", [[1, 2]])
    assert result.error == "Function 'subtract' is not defined."


def test_infinite_loop_times_out():
    result = run_function("def f():\n    while True:\n        pass\n", "f", [[]])
    assert result.timed_out
    assert result.calls == []
    assert "Time limit exceeded" in result.error


def test_exit_does_not_kill_the_harness():
    result = run_function("import sys\ndef f():\n    sys.exit(3)\n", "f", [[]])
    assert result.error == ""
    assert not result.calls[0].ok


def test_unserialisable_return_value_is_an_error():
    call = run_function("def f():\n    return {1, 2}\n", "f", [[]]).calls[0]
    assert not call.ok
    assert "cannot be checked" in call.error


def test_code_runs_in_a_temporary_directory_that_is_deleted():
    cwd = run_function("import os\ndef f():\n    return os.getcwd()\n", "f", [[]]).calls[0].value
    assert Path(cwd).resolve() != ROOT.resolve()
    assert not Path(cwd).exists()


def test_run_example_shows_the_returned_value(problems):
    problem = problems["ls_pre"]
    assert run_example(problem, problem.reference_blanks) == {"output": "Returned: [6, 2, 10]", "error": None}


def test_run_example_shows_prints_then_the_value(problems):
    problem = problems["tutorial"]
    answers = ["values[0]", "range(1, len(values))", "values[i] > best", "print(i) or values[i]"]
    # print(i) runs only when a new best is found (i = 2 for [7, 3, 9, 2])
    assert run_example(problem, answers) == {"output": "2\nReturned: 9", "error": None}


def test_run_example_shows_errors_with_the_line_number(problems):
    problem = problems["ls_pre"]
    answers = problem.reference_blanks[:2] + ["n / 0", problem.reference_blanks[3]]
    assert run_example(problem, answers) == {"output": "", "error": "Line 4: ZeroDivisionError: division by zero"}


def test_run_example_needs_all_blanks(problems):
    result = run_example(problems["ls_pre"], ["sum(steps[:k])", "  ", "x", "y"])
    assert result == {"output": "", "error": "Fill in all 4 blanks before running."}


def test_run_example_output_is_truncated_to_500_chars(problems):
    problem = problems["ls_pre"]
    answers = problem.reference_blanks[:3] + ["print('x' * 900) or max(best, total)"]
    output = run_example(problem, answers)["output"]
    assert len(output) == 500
    assert output.endswith("...")
