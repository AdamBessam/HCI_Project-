"""Runs exercise code in a restricted container or a trusted local subprocess."""

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend import config
from backend.content import Problem, clean_answer, fill_skeleton

HARNESS_PATH = Path(__file__).with_name("harness.py")
HARNESS_SOURCE = HARNESS_PATH.read_text(encoding="utf-8")
RESULT_MARKER = "@@RESULT@@"  # keep in sync with harness.py
TIMEOUT_S = 2
DOCKER_TIMEOUT_S = 10
DOCKER_LIMITS = {
    "network": "none",
    "read-only": True,
    "cap-drop": "ALL",
    "security-opt": "no-new-privileges",
    "user": "65534:65534",
    "pids-limit": 16,
    "memory": "128m",
    "memory-swap": "128m",
    "cpus": 1,
    "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=1m,mode=1777",
    "log-driver": "none",
}
DOCKER_ULIMITS = ("cpu=3:3", "fsize=131072:131072")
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


class RunnerUnavailable(RuntimeError):
    """The runner did not produce trustworthy execution evidence."""


def child_environment() -> dict:
    # Windows Python needs SystemRoot. Exercise code needs no environment from the web app.
    return {"SystemRoot": os.environ["SystemRoot"]} if os.name == "nt" else {}


def run_local(request: str) -> subprocess.CompletedProcess:
    command = [sys.executable, "-I", "-X", "utf8", "-c", HARNESS_SOURCE, "--local-limits"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        return subprocess.run(command, input=request, capture_output=True, encoding="utf-8", errors="replace",
                              cwd=temp_dir, env=child_environment(), timeout=TIMEOUT_S)


def run_container(request: str) -> subprocess.CompletedProcess:
    name = f"hci-run-{uuid4().hex}"
    command = [
        "docker", "run", "--rm", "--pull=never", "-i", "--name", name,
        *(f"--{key}" if value is True else f"--{key}={value}" for key, value in DOCKER_LIMITS.items()),
        *(f"--ulimit={limit}" for limit in DOCKER_ULIMITS), "--workdir=/tmp",
        config.CODE_RUNNER_IMAGE, "sh", "-c",
        f'timeout {TIMEOUT_S}s python -I -X utf8 -c "$1" > /tmp/result 2>&1; code=$?; cat /tmp/result; exit "$code"',
        "hci-runner", HARNESS_SOURCE,
    ]
    try:
        process = subprocess.run(command, input=request, capture_output=True, encoding="utf-8", errors="replace",
                                 timeout=DOCKER_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        # Killing the Docker CLI does not necessarily stop the container.
        try:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        raise RunnerUnavailable("The container runner did not respond in time.") from exc
    except OSError as exc:
        raise RunnerUnavailable("The Docker runner could not start.") from exc

    if process.returncode in (125, 126, 127):
        raise RunnerUnavailable("The Docker runner could not start. Check the service and local runner image.")
    return process


def run_function(code: str, function_name: str, args_list: list[list]) -> RunResult:
    """Define the code in a fresh process, then call function_name(*args) for each example."""
    request = json.dumps({"code": code, "function_name": function_name, "args_list": args_list})
    try:
        process = run_container(request) if config.CODE_RUNNER == "docker" else run_local(request)
    except subprocess.TimeoutExpired:
        return RunResult(error=f"Time limit exceeded ({TIMEOUT_S} s). Is there an infinite loop?", timed_out=True)
    except OSError as exc:
        raise RunnerUnavailable("The code runner could not start.") from exc
    if process.returncode == 124:
        return RunResult(error=f"Time limit exceeded ({TIMEOUT_S} s). Is there an infinite loop?", timed_out=True)

    if process.returncode == 0:
        lines = process.stdout.splitlines()
        if lines and lines[-1].startswith(RESULT_MARKER):
            try:
                data = json.loads(lines[-1][len(RESULT_MARKER):])
                rows = data["calls"]
                error = data["error"]
                if (type(data) is dict and set(data) == {"calls", "error"}
                        and isinstance(error, str) and isinstance(rows, list)
                        and len(rows) == (0 if error else len(args_list))
                        and all(valid_call_result(row) for row in rows)):
                    return RunResult(calls=[CallResult(**row) for row in rows], error=error)
            except (ValueError, KeyError, TypeError):
                pass

    # Crashes, interrupted output and malformed envelopes have no usable judgment.
    raise RunnerUnavailable("The code runner did not return a complete result.")


def valid_call_result(row) -> bool:
    if not isinstance(row, dict) or not isinstance(row.get("stdout"), str):
        return False
    if row.get("ok") is True:
        return set(row) == {"ok", "value", "value_repr", "stdout"} and isinstance(row["value_repr"], str)
    return row.get("ok") is False and set(row) == {"ok", "error", "stdout"} and bool(
        isinstance(row["error"], str) and row["error"]
    )


def truncate(text: str, limit: int = MAX_DISPLAY_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def run_example(problem: Problem, answers: list[str]) -> dict:
    """What the Run button shows: the participant's code run on the visible example only.

    Returns {"output": str, "error": str | None}. Never says whether the result is correct.
    """
    if problem.is_quiz:
        return {"output": "", "error": "Quiz questions have nothing to run."}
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
