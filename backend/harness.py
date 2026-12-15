"""Runs INSIDE the separate Python process started by runner.py. Do not import it from the app.

Input (JSON on stdin):  {"code": "...", "function_name": "...", "args_list": [[...], [...]]}
Output (last stdout line): RESULT_MARKER + JSON {"error": "...", "calls": [ {...}, ... ]}

Each call is {"ok", "value", "value_repr", "error", "stdout"} (see runner.CallResult).
"""

import contextlib
import io
import json
import os
import sys
import traceback

RESULT_MARKER = "@@RESULT@@"  # keep in sync with runner.py
CODE_FILENAME = "<solution>"  # file name shown in tracebacks of the participant code
MAX_TEXT = 2000  # cap on printed output / repr kept per call


def describe_error(exc: BaseException) -> str:
    """Short message like 'Line 4: ZeroDivisionError: division by zero'.

    The line number refers to the participant's code, not to this harness.
    """
    if isinstance(exc, SyntaxError) and exc.filename == CODE_FILENAME:
        return f"Line {exc.lineno}: SyntaxError: {exc.msg}"
    message = "".join(traceback.format_exception_only(type(exc), exc)).strip()
    code_lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == CODE_FILENAME]
    if code_lines:
        return f"Line {code_lines[-1]}: {message}"
    return message


def call_function(func, args) -> dict:
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed):
            value = func(*args)
    except BaseException as exc:  # BaseException also catches exit() / sys.exit()
        return {"ok": False, "error": describe_error(exc), "stdout": printed.getvalue()[:MAX_TEXT]}

    stdout = printed.getvalue()[:MAX_TEXT]
    try:
        json.dumps(value)  # the value travels back as JSON, so it must be serialisable
    except (TypeError, ValueError):
        error = f"The function returned a value that cannot be checked: {repr(value)[:200]}"
        return {"ok": False, "error": error, "stdout": stdout}
    return {"ok": True, "value": value, "value_repr": repr(value)[:MAX_TEXT], "stdout": stdout}


def main() -> None:
    if "--local-limits" in sys.argv and os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
        try:
            memory = 512 * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        except (ValueError, OSError):
            pass  # macOS does not support RLIMIT_AS.
    request = json.loads(sys.stdin.read())
    output = {"error": "", "calls": []}

    namespace = {"__name__": "solution"}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(request["code"], CODE_FILENAME, "exec"), namespace)
        func = namespace.get(request["function_name"])
        if not callable(func):
            output["error"] = f"Function '{request['function_name']}' is not defined."
    except BaseException as exc:
        output["error"] = describe_error(exc)

    if not output["error"]:
        output["calls"] = [call_function(func, args) for args in request["args_list"]]

    # Write the result straight to file descriptor 1, then stop at once (R11): participant code may have
    # replaced sys.stdout, and an exit handler or thread could otherwise print a second result line after it.
    data = ("\n" + RESULT_MARKER + json.dumps(output) + "\n").encode()
    while data:
        data = data[os.write(1, data):]
    os._exit(0)


if __name__ == "__main__":
    main()
