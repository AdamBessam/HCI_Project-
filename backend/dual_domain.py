"""Load the two domain banks and adapt them to the shared quiz format."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import config
from backend.content import Problem, QuizQuestion
from backend.counterbalance import DOMAINS

OptionId = Literal["A", "B", "C", "D"]
MAX_QUESTIONS = 100
Text = Annotated[str, Field(min_length=1, pattern=r"\S")]


class Material(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Option(Material):
    id: OptionId
    text: Text


class Item(Material):
    id: Text
    prompt: Text
    options: list[Option]
    correctOptionId: OptionId

    def quiz_question(self):
        option_ids = [option.id for option in self.options]
        if sorted(option_ids) != list("ABCD"):
            raise ValueError(f"{self.id}: options must have IDs A, B, C and D exactly once")
        return QuizQuestion(id=self.id, prompt=self.prompt, options=[option.text for option in self.options],
                            option_ids=option_ids, answer=option_ids.index(self.correctOptionId))


class Hint(Material):
    level: Literal[1, 2, 3, 4]
    title: Text
    text: Text


class Exercise(Material):
    id: Text
    title: Text
    prompt: Text
    questions: Annotated[list[Item], Field(min_length=1, max_length=MAX_QUESTIONS)]
    hints: list[Hint]

    @model_validator(mode="after")
    def four_hint_levels(self):
        if sorted(hint.level for hint in self.hints) != [1, 2, 3, 4]:
            raise ValueError(f"{self.id}: hint levels must be 1 through 4 exactly once")
        return self


class Section(Material):
    title: Text
    body: Text


class Reference(Material):
    title: Text
    sections: Annotated[list[Section], Field(min_length=1)]


class Domain(Material):
    schemaVersion: Literal[1]
    id: Literal["genetics", "transmissions"]
    title: Text
    reference: Reference
    forms: dict[Literal["X", "Y"], Annotated[list[Item], Field(min_length=8, max_length=8)]]
    training: Annotated[list[Exercise], Field(min_length=2, max_length=2)]

    @model_validator(mode="after")
    def unique_ids(self):
        if set(self.forms) != {"X", "Y"}:
            raise ValueError(f"{self.id}: both assessment forms X and Y are required")
        identifiers = [item.id for form in self.forms.values() for item in form]
        identifiers.extend(item.id for exercise in self.training for item in exercise.questions)
        identifiers.extend(exercise.id for exercise in self.training)
        if len(set(identifiers)) != len(identifiers):
            raise ValueError(f"{self.id}: exercise and item IDs must be unique within the domain")
        return self


def load_banks(directory: Path):
    banks = {}
    for domain_id in DOMAINS:
        path = directory / f"{domain_id}.json"
        try:
            bank = Domain.model_validate_json(path.read_text(encoding="utf-8"))
            if bank.id != domain_id:
                raise ValueError(f"expected id {domain_id}")
        except (OSError, ValueError) as error:
            raise ValueError(f"Cannot load study content {path.name}: {error}") from error
        banks[domain_id] = bank
    return banks


def make_problems(banks):
    problems = {}

    def add(problem_id, bank, role, title, prompt, items, hints=None):
        questions = [item.quiz_question() for item in items]
        problems[problem_id] = Problem(
            id=problem_id, subtopic=bank.id, role=role, kind="quiz", title=title, statement=prompt,
            questions=questions, hints=hints, reference_blanks=[q.allowed_answers[q.answer] for q in questions],
            review_status="draft",
        )

    for bank in banks.values():
        for form, items in bank.forms.items():
            for page in (1, 2):
                start = (page - 1) * 4
                for role in ("pre", "post"):
                    add(f"{bank.id}_{role}_{form}_page{page}", bank, role, bank.title, "", items[start:start + 4])
        for number, exercise in enumerate(bank.training, start=1):
            add(f"{bank.id}_train{number}", bank, "train", exercise.title, exercise.prompt, exercise.questions,
                {str(hint.level): hint.text for hint in exercise.hints})
    return problems


@lru_cache(maxsize=1)
def study_banks():
    return load_banks(config.STUDY_CONTENT_DIR)


@lru_cache(maxsize=1)
def study_problems():
    return make_problems(study_banks())


def participant_texts(legacy_path, overlay_path):
    from backend.content import load_texts

    texts = load_texts(legacy_path)
    for section, overrides in load_texts(overlay_path).items():
        texts[section].update(overrides)
    for section, reserved in (("questionnaire", {"manip_check", *(item["id"] for item in texts["questionnaire"]["items"])}),
                              ("debrief", {"comment"})):
        for prompt in texts[section].get("explanatory", []):
            key, text = prompt.get("id"), prompt.get("text")
            if (not isinstance(key, str) or re.fullmatch(r"[a-z][a-z0-9_]*", key) is None
                    or key in reserved or not isinstance(text, str) or not text.strip()):
                raise ValueError(f"{section}: invalid or duplicate explanatory prompt {key!r}")
            reserved.add(key)
    return texts


@lru_cache(maxsize=1)
def study_copy():
    from backend.content import TEXTS_PATH

    return participant_texts(TEXTS_PATH, config.CONTENT_DIR / "dual-domain-texts.json")
