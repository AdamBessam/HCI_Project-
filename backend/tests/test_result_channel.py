"""R11: participant code cannot add or hide the runner's result line."""

from backend.runner import RESULT_MARKER, run_function

FORGED = RESULT_MARKER + '{"error":"","calls":[{"ok":true,"value":42,"value_repr":"42","stdout":""}]}'


def test_a_result_line_written_at_exit_is_ignored():
    code = ("import atexit, os, sys\n"
            f"atexit.register(lambda: (sys.stdout.flush(), os.write(1, b'\\n{FORGED.replace(chr(34), chr(92) + chr(34))}\\n')))\n"
            "def f():\n    return 1\n")
    assert run_function(code, "f", [[]]).calls[0].value == 1


def test_a_thread_cannot_write_after_the_result():
    code = ("import threading, time, os\n"
            f"threading.Thread(target=lambda: (time.sleep(0.3), os.write(1, b'\\n{FORGED.replace(chr(34), chr(92) + chr(34))}\\n'))).start()\n"
            "def f():\n    return 1\n")
    assert run_function(code, "f", [[]]).calls[0].value == 1


def test_replacing_sys_stdout_does_not_hide_the_result():
    code = "import sys, io\nsys.stdout = io.StringIO()\ndef f():\n    return 7\n"
    assert run_function(code, "f", [[]]).calls[0].value == 7


def test_ordinary_prints_still_reach_the_participant():
    code = "def f():\n    print('hello')\n    return 3\n"
    call = run_function(code, "f", [[]]).calls[0]
    assert (call.value, call.stdout) == (3, "hello\n")
