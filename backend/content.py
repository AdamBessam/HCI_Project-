"""Problem content: schema of content/problems.json, loading, and filling the skeleton (SPEC §7)."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from backend import config
from backend.plan import PROBLEM_PREFIX

PROBLEMS_PATH = config.CONTENT_DIR / "problems.json"
TEXTS_PATH = config.CONTENT_DIR / "texts.json"
PROMPTS_PATH = config.CONTENT_DIR / "llm_prompts.json"  # the version 1 chatbot's system prompt (SPEC §6.2.3)
PROMPT_PLACEHOLDERS = ["{statement}", "{skeleton}", "{blanks}"]

NUM_BLANKS = 4
BLANK_PATTERN = re.compile(r"\{\{(\d+)\}\}")  # {{0}}, {{1}}, ...

# Every problem the study needs: the tutorial + 4 per subtopic (post-test 2 dropped on 16 Dec 2026).
EXPECTED_PROBLEM_IDS = ["tutorial"] + [
    f"{prefix}_{suffix}"
    for prefix in PROBLEM_PREFIX.values()
    for suffix in ["pre", "train1", "train2", "post1"]
]
SUBTOPIC_BY_PREFIX = {prefix: subtopic for subtopic, prefix in PROBLEM_PREFIX.items()}


def expected_subtopic_and_role(problem_id: str):
    """'ls_train1' -> ('lists', 'train');  'tutorial' -> (None, 'tutorial')."""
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


class QuizQuestion(BaseModel):
    """One multiple-choice question of a quiz problem: four options, one correct (its index 0..3)."""

    model_config = ConfigDict(extra="forbid")

    prompt: str
    options: list[str]
    answer: int
    id: str | None = None
    option_ids: list[str] | None = None
    visual: dict | None = None  # interactive-mcq-v2 / visual-mcq-v3: the situation scene shown with this question
    option_visuals: list[dict | None] | None = None  # visual-mcq-v3: picture options (e.g. elevation profiles)

    @property
    def allowed_answers(self):
        return self.option_ids or ["0", "1", "2", "3"]

    @model_validator(mode="after")
    def four_options(self):
        has_pictures = bool(self.option_visuals and len(self.option_visuals) == 4 and all(self.option_visuals))
        if len(self.options) != 4 or self.answer not in range(4):
            raise ValueError("a quiz question needs 4 options and an answer index from 0 to 3")
        if not has_pictures and len(set(self.options)) != 4:
            raise ValueError("a quiz question needs 4 different options and an answer index from 0 to 3")
        return self


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a typo in a field name is an error

    id: str
    # None for the tutorial; the last five include the MCQ and visual protocol topics.
    subtopic: Literal["loops", "lists", "strings", "two_pointers", "sliding_window", "prefix_sums",
                      "genetics", "transmissions", "compression", "image-processing", "topography"] | None
    role: Literal["pre", "train", "post", "tutorial"]
    # "code": fill 4 blanks in a Python skeleton. "quiz": answer 4 multiple-choice questions (pilot amendment of
    # 16 Dec 2026, used for the prefix-sums pre-test and post-test). Each blank or question is worth 25 points; a
    # quiz answer is stored as the chosen option's index ("0".."3") in the same 4-slot answer list.
    kind: Literal["code", "quiz"] = "code"
    title: str
    statement: str
    function_name: str = ""
    skeleton: str = ""  # Python code with placeholders {{0}}..{{3}} (code problems)
    questions: list[QuizQuestion] | None = None  # quiz problems
    reference_blanks: list[str]
    example: Example | None = None  # the visible example (used by the Run button; code problems)
    example_display: ExampleDisplay | None = None  # default: written from `example`
    example_note: str | None = None  # shown under the example: how its result is obtained
    tests: list[Example] = []  # hidden tests (used for scoring; code problems)
    hints: dict[str, str] | None  # {"1".."4"} for train problems, None otherwise
    # interactive-mcq-v2 only. `visual`: the exercise's situation scene. `hint_media`: per level, the scene parts a
    # hint points at ({"focus": [...]}) or its own example scene ({"visual": {...}}), sent only with that hint.
    visual: dict | None = None
    hint_media: dict[str, dict] | None = None
    round_decimals: int | None = None  # set when the statement says "round to N decimals"
    review_status: Literal["draft", "reviewed"]

    @model_validator(mode="after")
    def matches_its_kind(self):
        if self.kind == "quiz":
            from backend.counterbalance import ALL_MCQ_DOMAINS

            objective = self.subtopic in ALL_MCQ_DOMAINS
            questions = self.questions or []
            training = self.role == "train" and objective
            expected_hints = {"1", "2", "3", "4"} if training else set()
            if (not questions or (not training and len(questions) != NUM_BLANKS)
                    or (not training and self.role not in ("pre", "post"))
                    or self.skeleton or self.function_name or self.example or self.tests
                    or set(self.hints or {}) != expected_hints
                    or any(objective != bool(q.id and q.option_ids) for q in questions)
                    or self.reference_blanks != [q.allowed_answers[q.answer] for q in questions]):
                raise ValueError(f"{self.id}: inconsistent quiz questions, keys, or hints")
        elif self.questions is not None or not self.skeleton or not self.function_name or self.example is None:
            raise ValueError(f"{self.id}: a code problem needs a skeleton, a function name and an example")
        return self

    @property
    def is_quiz(self) -> bool:
        return self.kind == "quiz"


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
