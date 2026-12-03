"""Runs Python code in a separate process (SPEC §8.1).

The code runs with `python -I` in a fresh temporary directory, with a 2-second timeout.
On Linux/macOS we also cap CPU time and memory. The script executed in the child
process is backend/harness.py.
"""

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.content import Problem, clean_answer, fill_skeleton

HARNESS_PATH = Path(__file__).with_name("harness.py")
RESULT_MARKER = "@@RESULT@@"  # keep in sync with harness.py
TIMEOUT_S = 2
MEMORY_LIMIT_BYTES = 512 * 1024 * 1024
MAX_DISPLAY_CHARS = 500  # what the Run button shows


@dataclass
class CallResult:
    """Result of one function call."""

    ok: bool  # True if the function returned normally
    value: Any = None  # returned value as JSON (tuples become lists)
    value_repr: str = ""  # repr() of the returned value, for display
    error: str = ""  # e.g. "Line 4: ZeroDivisionError: division by zero"
    stdout: str = ""  # what the code printed during this call


@dataclass
class RunResult:
    """Result of running the code on a list of argument tuples."""

    calls: list[CallResult] = field(default_factory=list)  # one per args, empty if `error` is set
    error: str = ""  # syntax error, missing function, timeout or crash: nothing could be called
    timed_out: bool = False


def _limit_resources() -> None:
    """Linux/macOS only: called in the child process just before it starts."""
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (TIMEOUT_S, TIMEOUT_S + 1))
    try:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    except (ValueError, OSError):
        pass  # macOS does not support RLIMIT_AS; the timeout still applies


def child_environment() -> dict:
    """The sandbox's environment: ours without any secret, so participant code cannot print the API key."""
    return {name: value for name, value in os.environ.items() if name != "LLM_API_KEY"}


def run_function(code: str, function_name: str, args_list: list[list]) -> RunResult:
    """Define `code` in a fresh Python process, then call function_name(*args) for each args."""
    request = json.dumps({"code": code, "function_name": function_name, "args_list": args_list})
    command = [sys.executable, "-I", "-X", "utf8", str(HARNESS_PATH)]

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        try:
            process = subprocess.run(
                command,
                input=request,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                cwd=temp_dir,
                env=child_environment(),
                timeout=TIMEOUT_S,
                preexec_fn=_limit_resources if os.name == "posix" else None,
            )
        except subprocess.TimeoutExpired:
            return RunResult(error=f"Time limit exceeded ({TIMEOUT_S} s). Is there an infinite loop?", timed_out=True)

    for line in reversed(process.stdout.splitlines()):
        if line.startswith(RESULT_MARKER):
            data = json.loads(line[len(RESULT_MARKER):])
            return RunResult(calls=[CallResult(**call) for call in data["calls"]], error=data["error"])

    # No result line: the process crashed or was killed (e.g. memory limit, os._exit).
    last_error_line = process.stderr.strip().splitlines()[-1:] or [""]
    return RunResult(error=f"The program stopped unexpectedly. {last_error_line[0]}".strip())


def truncate(text: str, limit: int = MAX_DISPLAY_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def run_example(problem: Problem, answers: list[str]) -> dict:
    """What the Run button shows: the participant's code run on the visible example only.

    Returns {"output": str, "error": str | None}. Never says whether the result is correct.
    """
    if any(clean_answer(answer) == "" for answer in answers):
        return {"output": "", "error": "Fill in all 4 blanks before running."}

    code = fill_skeleton(problem.skeleton, answers)
    result = run_function(code, problem.function_name, [problem.example.args])
    if result.error:
        return {"output": "", "error": truncate(result.error)}

    call = result.calls[0]
    if not call.ok:
        return {"output": truncate(call.stdout), "error": truncate(call.error)}
    return {"output": truncate(call.stdout + f"Returned: {call.value_repr}"), "error": None}
