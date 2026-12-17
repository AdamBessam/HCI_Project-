"""Load the two domain banks and adapt them to the shared quiz format."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import config
from backend.content import Problem, QuizQuestion
from backend.counterbalance import study_domains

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


# --- interactive-mcq-v2 (schemaVersion 2): lessons and scenes ---------------------------------------------------
#
# A scene describes a situation, never its solution. Items and training stems render scenes statically, showing only
# what the question gives. Animation and derived values (runs, speeds, directions) appear only in lesson steps and in
# revealed hints, so no field here can ask an assessment scene to play.

MAX_SCENE_CELLS = 64
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")]


class PixelScene(Material):
    """Black (1) and white (0) squares read left to right from the top. `scan` is the reading path a lesson shows."""
    kind: Literal["pixels"]
    rows: Annotated[list[Annotated[str, Field(pattern=r"^[01]{1,16}$")]], Field(min_length=1, max_length=8)]
    scan: Literal["rows", "columns", "compare"] = "rows"

    @model_validator(mode="after")
    def rectangular(self):
        if len({len(row) for row in self.rows}) != 1 or len(self.rows) * len(self.rows[0]) > MAX_SCENE_CELLS:
            raise ValueError("pixel rows must have equal lengths and at most 64 squares in all")
        return self

    @property
    def size(self):
        return len(self.rows) * len(self.rows[0])


Run = tuple[Annotated[int, Field(ge=1, le=64)], Literal["black", "white"]]


class RunsScene(Material):
    """A message only: lines of [count, colour] entries, without the decoded squares."""
    kind: Literal["runs"]
    lines: Annotated[list[Annotated[list[Run], Field(min_length=1, max_length=16)]], Field(min_length=1, max_length=8)]

    @property
    def size(self):
        return sum(len(line) for line in self.lines)


class GearScene(Material):
    """Wheels in a row: links[i] joins wheels i and i+1 by touching teeth or a shared rod (axle)."""
    kind: Literal["gears"]
    teeth: Annotated[list[Annotated[int, Field(ge=6, le=72)]], Field(min_length=1, max_length=6)]
    links: list[Literal["touch", "axle"]]
    direction: Literal["clockwise", "counterclockwise"]
    turns: Annotated[int, Field(ge=1, le=99)] | None = None  # the input's given number of turns
    labels: list[Annotated[str, Field(min_length=1, max_length=16)]] | None = None

    @model_validator(mode="after")
    def chain(self):
        if len(self.links) != len(self.teeth) - 1:
            raise ValueError("a gear scene needs one link between each pair of neighbouring wheels")
        if any(a == b == "axle" for a, b in zip(self.links, self.links[1:])):
            raise ValueError("a rod joins exactly two wheels")
        if self.labels is not None and len(self.labels) != len(self.teeth):
            raise ValueError("gear labels must name every wheel")
        return self

    @property
    def size(self):
        return len(self.teeth)


Scene = Annotated[Union[PixelScene, RunsScene, GearScene], Field(discriminator="kind")]
PLAYS = {"pixels": {"encode", "decode", "flip", "compare"}, "gears": {"turn"}, "runs": {"decode"}}


class Variant(Material):
    teeth: Annotated[list[Annotated[int, Field(ge=6, le=72)]], Field(min_length=1, max_length=6)]


LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def link_targets(scene) -> set[str]:
    """Targets a lesson link may name in a scene (rendering contract: [[target|words]])."""
    if scene is None:
        return set()
    if scene.kind == "gears":
        return {f"w:{n}" for n in range(1, len(scene.teeth) + 1)}
    if scene.kind == "pixels":
        rows, columns = len(scene.rows), len(scene.rows[0])
        return ({f"c:{n}" for n in range(1, rows * columns + 1)} | {f"r:{n}" for n in range(1, rows + 1)}
                | {f"col:{n}" for n in range(1, columns + 1)})
    return set()


class LessonStep(Material):
    id: Slug
    title: Text
    text: Text
    visual: Scene | None = None
    play: Literal["encode", "decode", "flip", "compare", "turn"] | None = None
    flip: list[Annotated[int, Field(ge=1)]] | None = None  # one-based squares a "flip" step changes
    variant: Variant | None = None  # gears: an alternative set of tooth counts to compare
    inset: Literal["axle"] | None = None  # gears: a side view of the rod
    action: str | None = None  # the authors' description of the sequence; never sent to participants

    @model_validator(mode="after")
    def playable(self):
        kind = self.visual.kind if self.visual else None
        if self.play is not None and (kind is None or self.play not in PLAYS[kind]):
            raise ValueError(f"lesson step {self.id}: '{self.play}' cannot play a {kind} scene")
        if (self.play == "flip") != (self.flip is not None):
            raise ValueError(f"lesson step {self.id}: a flip step names the squares it flips")
        if self.flip and any(n > self.visual.size for n in self.flip):
            raise ValueError(f"lesson step {self.id}: flipped squares must exist")
        if self.variant and (kind != "gears" or len(self.variant.teeth) != len(self.visual.teeth)):
            raise ValueError(f"lesson step {self.id}: a variant gives every wheel a tooth count")
        if self.inset and (kind != "gears" or "axle" not in self.visual.links):
            raise ValueError(f"lesson step {self.id}: an axle inset needs a rod")
        unknown = {m.group(1).strip() for m in LINK.finditer(self.text)} - link_targets(self.visual)
        if unknown:
            raise ValueError(f"lesson step {self.id}: links to {sorted(unknown)}, which its picture does not have")
        return self


class Item2(Item):
    visual: Scene | None = None


class Hint2(Hint):
    focus: list[Annotated[int, Field(ge=1)]] | None = None  # one-based parts of the exercise scene
    visual: Scene | None = None  # a separate example scene

    @model_validator(mode="after")
    def one_medium(self):
        if self.focus is not None and self.visual is not None:
            raise ValueError(f"hint level {self.level}: use focus or an example scene, not both")
        return self


class Exercise2(Exercise):
    questions: Annotated[list[Item2], Field(min_length=1, max_length=MAX_QUESTIONS)]
    hints: list[Hint2]
    visual: Scene | None = None

    @model_validator(mode="after")
    def focus_in_scene(self):
        for hint in self.hints:
            if hint.focus and (self.visual is None or max(hint.focus) > self.visual.size):
                raise ValueError(f"{self.id}: hint {hint.level} focuses on parts outside the exercise scene")
        return self


class Domain2(Domain):
    schemaVersion: Literal[2]
    id: Literal["compression", "transmissions"]
    title: Text
    reference: Reference
    lesson: Annotated[list[LessonStep], Field(min_length=1, max_length=12)]
    forms: dict[Literal["X", "Y"], Annotated[list[Item2], Field(min_length=8, max_length=8)]]
    training: Annotated[list[Exercise2], Field(min_length=2, max_length=2)]

    @model_validator(mode="after")
    def unique_lesson_steps(self):
        ids = [step.id for step in self.lesson]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{self.id}: lesson step IDs must be unique")
        return self

    def public_lesson(self):
        """Lesson steps as the browser sees them: without the authors' notes."""
        return [step.model_dump(mode="json", exclude={"action"}, exclude_none=True) for step in self.lesson]

    def animated_steps(self):
        return [step.id for step in self.lesson if step.play is not None]


def scene(value):
    return value.model_dump(mode="json", exclude_none=True, by_alias=True) if value is not None else None


def load_banks(directory: Path, *, interactive=None, protocol=None):
    """Both domain banks of a multiple-choice protocol. None follows the running protocol."""
    from backend.scenes import Domain3

    if protocol is None and interactive is None:
        protocol = config.PROTOCOL_VERSION
    if protocol == config.VISUAL_PROTOCOL:
        model = Domain3
        domains = study_domains(protocol=protocol)
    else:
        if interactive is None:
            interactive = protocol == config.INTERACTIVE_PROTOCOL if protocol is not None else config.INTERACTIVE
        model = Domain2 if interactive else Domain
        domains = study_domains(interactive)
    banks = {}
    for domain_id in domains:
        path = directory / f"{domain_id}.json"
        try:
            bank = model.model_validate_json(path.read_text(encoding="utf-8"))
            if bank.id != domain_id:
                raise ValueError(f"expected id {domain_id}")
        except (OSError, ValueError) as error:
            raise ValueError(f"Cannot load study content {path.name}: {error}") from error
        banks[domain_id] = bank
    return banks


def make_problems(banks):
    problems = {}

    def add(problem_id, bank, role, title, prompt, items, hints=None, visual=None, hint_media=None):
        questions = [item.quiz_question() for item in items]
        for question, item in zip(questions, items):
            if question.visual is None and getattr(item, "visual", None) is not None:
                question.visual = scene(getattr(item, "visual", None))
        problems[problem_id] = Problem(
            id=problem_id, subtopic=bank.id, role=role, kind="quiz", title=title, statement=prompt,
            questions=questions, hints=hints, reference_blanks=[q.allowed_answers[q.answer] for q in questions],
            review_status="draft", visual=visual, hint_media=hint_media or None,
        )

    for bank in banks.values():
        for form, items in bank.forms.items():
            for page in (1, 2):
                start = (page - 1) * 4
                for role in ("pre", "post"):
                    add(f"{bank.id}_{role}_{form}_page{page}", bank, role, bank.title, "", items[start:start + 4])
        for number, exercise in enumerate(bank.training, start=1):
            hint_list = exercise.normalized_hints() if hasattr(exercise, "normalized_hints") else exercise.hints
            media = {}
            for hint in hint_list:
                entry = {}
                if getattr(hint, "focus", None):
                    entry["focus"] = list(hint.focus)
                if getattr(hint, "visual", None):
                    entry["visual"] = scene(hint.visual)
                if getattr(hint, "play", None):
                    entry["play"] = hint.play
                if getattr(hint, "options", None):
                    entry["options"] = hint.options
                if entry:
                    media[str(hint.level)] = entry
            body = exercise.body_text if hasattr(exercise, "body_text") else exercise.prompt
            add(f"{bank.id}_train{number}", bank, "train", exercise.title, body, exercise.questions,
                {str(hint.level): hint.text for hint in hint_list}, scene(getattr(exercise, "visual", None)),
                media)
    return problems


@lru_cache(maxsize=1)
def study_banks():
    return load_banks(config.STUDY_CONTENT_DIR)


@lru_cache(maxsize=1)
def study_problems():
    return make_problems(study_banks())


CHOICE_CODE = re.compile(r"[a-z][a-z0-9_]*")


def check_choice_prompts(prompts):
    """interactive-mcq-v2 explanations: single choices with stable codes, then one optional comment."""
    for key in ("hint_reason", "no_hint_reason", "interface_preference"):
        prompt = prompts.get(key)
        options = prompt.get("options") if isinstance(prompt, dict) else None
        if (not isinstance(prompt.get("text") if options else None, str) or not isinstance(options, list) or not options
                or any(not isinstance(o, dict) or not isinstance(o.get("label"), str)
                       or not CHOICE_CODE.fullmatch(str(o.get("code"))) for o in options)
                or len({o["code"] for o in options}) != len(options)):
            raise ValueError(f"explanations.{key}: needs text and options with unique codes and labels")
    comment = prompts.get("comment")
    if not isinstance(comment, dict) or not isinstance(comment.get("text"), str) or comment.get("max_length") != 500:
        raise ValueError("explanations.comment: needs text and max_length 500")


def participant_texts(legacy_path, overlay_path, *, interactive=None):
    from backend.content import load_texts

    if interactive is None:
        interactive = config.INTERACTIVE
    texts = load_texts(legacy_path)
    for section, overrides in load_texts(overlay_path).items():
        texts.setdefault(section, {}).update(overrides)
    if interactive:
        texts["header"]["steps"].update(reference_intro="Lesson", explanations="A few quick choices")
        check_choice_prompts(texts["explanations"])
        return texts
    texts["header"]["steps"].update(reference_intro="Topic reference", explanations="Optional questions")
    for group in ("per_part", "overall"):
        seen = set()
        for prompt in texts["explanations"][group]:
            key, text = prompt.get("id"), prompt.get("text")
            if (not isinstance(key, str) or re.fullmatch(r"[a-z][a-z0-9_]*", key) is None
                    or key in seen or not isinstance(text, str) or not text.strip()):
                raise ValueError(f"{group}: invalid or duplicate explanatory prompt {key!r}")
            seen.add(key)
    return texts


@lru_cache(maxsize=1)
def study_copy():
    from backend.content import TEXTS_PATH

    return participant_texts(TEXTS_PATH, config.STUDY_TEXTS_PATH)
