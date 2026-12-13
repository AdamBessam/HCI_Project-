"""Problem content: schema of content/problems.json, loading, and filling the skeleton (SPEC §7)."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from backend import config
from backend.plan import PROBLEM_PREFIX

PROBLEMS_PATH = config.CONTENT_DIR / "problems.json"
TEXTS_PATH = config.CONTENT_DIR / "texts.json"
PROMPTS_PATH = config.CONTENT_DIR / "llm_prompts.json"  # the version 1 chatbot's system prompt (SPEC §6.2.3)
PROMPT_PLACEHOLDERS = ["{statement}", "{skeleton}", "{blanks}"]

NUM_BLANKS = 4
BLANK_PATTERN = re.compile(r"\{\{(\d+)\}\}")  # {{0}}, {{1}}, ...

# Every problem the study needs: the tutorial + 5 per subtopic.
EXPECTED_PROBLEM_IDS = ["tutorial"] + [
    f"{prefix}_{suffix}"
    for prefix in PROBLEM_PREFIX.values()
    for suffix in ["pre", "train1", "train2", "post1", "post2"]
]
SUBTOPIC_BY_PREFIX = {prefix: subtopic for subtopic, prefix in PROBLEM_PREFIX.items()}


def expected_subtopic_and_role(problem_id: str):
    """'sw_train1' -> ('sliding_window', 'train');  'tutorial' -> (None, 'tutorial')."""
    if problem_id == "tutorial":
        return None, "tutorial"
    prefix, suffix = problem_id.split("_", 1)
    return SUBTOPIC_BY_PREFIX[prefix], suffix.rstrip("12")


class Example(BaseModel):
    """One call of the function: f(*args) should return `expected`."""

    model_config = ConfigDict(extra="forbid")

    args: list[Any]
    expected: Any


class ExampleDisplay(BaseModel):
    """How the example is shown to participants, when the automatic text is not right.

    JSON has no tuples, so an expected (5, 8) is stored as [5, 8]; this field shows "(5, 8)" instead.
    The validator checks that it means the same values as `example`.
    """

    model_config = ConfigDict(extra="forbid")

    call: str  # e.g. "find_pair([2, 5, 8, 12, 15], 13)"
    result: str  # e.g. "(5, 8)"


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a typo in a field name is an error

    id: str
    subtopic: Literal["two_pointers", "sliding_window", "prefix_sums"] | None  # None for the tutorial
    role: Literal["pre", "train", "post", "tutorial"]
    title: str
    statement: str
    function_name: str
    skeleton: str  # Python code with placeholders {{0}}..{{3}}
    reference_blanks: list[str]
    example: Example  # the visible example (used by the Run button)
    example_display: ExampleDisplay | None = None  # default: written from `example`
    example_note: str | None = None  # shown under the example: how its result is obtained
    tests: list[Example]  # hidden tests (used for scoring)
    hints: dict[str, str] | None  # {"1".."4"} for train problems, None otherwise
    round_decimals: int | None = None  # set when the statement says "round to N decimals"
    review_status: Literal["draft", "reviewed"]


def load_raw_problems(path=PROBLEMS_PATH) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_problems(path=PROBLEMS_PATH) -> dict[str, Problem]:
    """All problems, by id. Raises if the file does not match the schema."""
    problems = [Problem.model_validate(item) for item in load_raw_problems(path)]
    return {problem.id: problem for problem in problems}


@lru_cache(maxsize=1)
def get_problems() -> dict[str, Problem]:
    """Problems used by the running app. Loaded once: restart the server after editing problems.json."""
    problems = load_problems()
    missing = [problem_id for problem_id in EXPECTED_PROBLEM_IDS if problem_id not in problems]
    if missing:
        raise RuntimeError(
            f"content/problems.json is missing {', '.join(missing)}. Run scripts/validate_content.py for details."
        )
    return problems


def load_texts(path=TEXTS_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def study_texts() -> dict:
    """The same text snapshot is shown, validated and recorded for every session in this process."""
    return load_texts()


def load_prompts(path=PROMPTS_PATH) -> dict:
    """{"version": "v1", "system_prompt": "... {statement} ... {skeleton} ... {blanks}"} (read on every chat message)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def clean_answer(answer: str) -> str:
    """Blanks are single-line inputs: remove surrounding spaces and any line break."""
    return answer.replace("\r", " ").replace("\n", " ").strip()


def fill_skeleton(skeleton: str, blanks: list[str]) -> str:
    """Replace {{0}}..{{3}} in the skeleton with the given blank answers."""
    return BLANK_PATTERN.sub(lambda match: clean_answer(blanks[int(match.group(1))]), skeleton)
