"""SchemaVersion 3 scene models and bank validation for visual-mcq-v3 (image-processing and topography).

Enforces the rendering contract (Draft 3):
- Closed Pydantic models (extra="forbid") for both new scene kinds (`image`, `terrain`) plus historical kinds.
- Situation-mode anti-leakage: assessment items, option pictures, and exercise stems must never carry
  multi-frame solution strips (`frames`) or forced terrain relief tints/hillshade (`tint`/`shade`).
- Strict filename rules for read-only bitmap assets (no path traversal, <= 1.5 MB).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.content import QuizQuestion

MAX_ASSET_BYTES = int(1.5 * 1024 * 1024)
ASSET_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(?:png|jpg|jpeg|webp)$")
LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")

OptionId = Literal["A", "B", "C", "D"]
Accent = Literal["teal", "amber", "violet", "rose"]
Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")]
AssetName = Annotated[str, Field(pattern=ASSET_NAME_RE.pattern)]


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- image scene kind -------------------------------------------------------------------------------


class ImageDust(ClosedModel):
    seed: int = 341
    rate: Annotated[float, Field(ge=0.0, le=1.0)] = 0.06


class ImageRegion(ClosedModel):
    id: Text
    label: str | None = None
    x: Annotated[float, Field(ge=0.0, le=1.0)]
    y: Annotated[float, Field(ge=0.0, le=1.0)]
    w: Annotated[float, Field(gt=0.0, le=1.0)]
    h: Annotated[float, Field(gt=0.0, le=1.0)]

    @model_validator(mode="after")
    def inside_unit_box(self):
        if self.x + self.w > 1.0 + 1e-6 or self.y + self.h > 1.0 + 1e-6:
            raise ValueError(f"region {self.id!r} extends outside [0, 1] image bounds")
        return self


class MagnifyRect(ClosedModel):
    x: Annotated[float, Field(ge=0.0, le=1.0)]
    y: Annotated[float, Field(ge=0.0, le=1.0)]
    w: Annotated[float, Field(gt=0.0, le=1.0)]
    h: Annotated[float, Field(gt=0.0, le=1.0)]
    label: str | None = None

    @model_validator(mode="after")
    def inside_unit_box(self):
        if self.x + self.w > 1.0 + 1e-6 or self.y + self.h > 1.0 + 1e-6:
            raise ValueError("magnify region extends outside [0, 1] image bounds")
        return self


class ImageScene(ClosedModel):
    kind: Literal["image"]
    values: list[Annotated[int, Field(ge=0, le=255)]] | None = None
    width: Annotated[int, Field(ge=1, le=32)] | None = None
    other: list[Annotated[int, Field(ge=0, le=255)]] | None = None
    marks: list[Annotated[int, Field(ge=0)]] | None = None
    change: Annotated[int, Field(ge=0, le=255)] | None = None
    stages: list[Literal["mean", "median"]] | None = None
    asset: AssetName | None = None
    crop: tuple[int, int, int, int] | None = None
    size: tuple[Annotated[int, Field(ge=16, le=2048)], Annotated[int, Field(ge=16, le=2048)]] | None = None
    dust: ImageDust | None = None
    frames: list[AssetName] | None = None
    regions: list[ImageRegion] | None = None
    magnify: bool | list[MagnifyRect] | None = None
    alt: str | None = None

    @model_validator(mode="after")
    def valid_image(self):
        if self.values is not None:
            w = self.width or 3
            if len(self.values) == 0 or len(self.values) % w != 0:
                raise ValueError("image.values length must be a non-zero multiple of width")
            if self.other is not None and len(self.other) != len(self.values):
                raise ValueError("image.other must have the same length as image.values")
            if self.marks is not None and any(m >= len(self.values) for m in self.marks):
                raise ValueError("image.marks offsets must be inside image.values")
        if self.frames is not None and len(self.frames) == 0:
            raise ValueError("image.frames must not be empty when set")
        if self.values is None and self.asset is None and self.frames is None and self.alt is None:
            # Allow minimal method-diagram placeholder scene when play="strategy"
            pass
        return self

    def referenced_assets(self) -> set[str]:
        names = set()
        if self.asset:
            names.add(self.asset)
        if self.frames:
            names.update(self.frames)
        return names


# --- terrain scene kind -----------------------------------------------------------------------------


Point2D = tuple[float, float]


class PlaneFeature(ClosedModel):
    type: Literal["plane", "tilt"]
    z: float | None = None
    base: float | None = None
    gx: float = 0.0
    gy: float = 0.0


class HillOrBasinFeature(ClosedModel):
    type: Literal["hill", "basin"]
    id: str | None = None
    at: Point2D
    h: float
    r: float | tuple[float, float, float, float]
    rot: float | None = None
    p: float | None = None


class RidgeOrValleyFeature(ClosedModel):
    type: Literal["ridge", "valley"]
    id: str | None = None
    path: Annotated[list[Point2D], Field(min_length=2)]
    h: float | list[float]
    w: Annotated[float, Field(gt=0)]


class NoiseFeature(ClosedModel):
    type: Literal["noise"]
    amp: float
    scale: Annotated[float, Field(gt=0)]
    seed: int
    oct: Annotated[int, Field(ge=1, le=8)] | None = None


TerrainFeature = Annotated[
    Union[PlaneFeature, HillOrBasinFeature, RidgeOrValleyFeature, NoiseFeature],
    Field(discriminator="type"),
]


class TerrainReliefWrapper(ClosedModel):
    base: float | None = None
    tilt: Point2D | None = None
    gx: float | None = None
    gy: float | None = None
    features: list[TerrainFeature]


class TerrainLake(ClosedModel):
    id: Text
    name: str | None = None
    level: float | None = None
    depth: float | None = None
    at: Point2D
    label: bool | None = None


class TerrainPoint(ClosedModel):
    id: Text
    x: float
    y: float
    kind: Literal["start", "drop", "spot"] | None = None
    spot: bool | None = None
    label: str | None = None
    dir: Point2D | None = None


class TerrainSegment(ClosedModel):
    id: Text
    from_: Point2D | str = Field(alias="from")
    to: Point2D | str
    side: float | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class TerrainRoute(ClosedModel):
    id: Text
    via: Annotated[list[Point2D], Field(min_length=2)]
    style: Literal[1, 2, 3, 4] | None = None
    labelAt: float | None = None


class TerrainMarks(ClosedModel):
    points: list[TerrainPoint] | None = None
    segments: list[TerrainSegment] | None = None
    routes: list[TerrainRoute] | None = None
    section: tuple[Point2D, Point2D] | None = None
    valley: list[Point2D] | None = None
    ridge: list[Point2D] | None = None


class TerrainProfileBump(ClosedModel):
    at: float
    dz: float
    w: Annotated[float, Field(gt=0)]


class TerrainProfileSpec(ClosedModel):
    via: Annotated[list[Point2D], Field(min_length=2)] | None = None
    samples: list[Point2D] | None = None
    mode: Literal["true", "reverse", "raise", "path"] | None = None
    bump: TerrainProfileBump | None = None
    ymin: float | None = None
    ymax: float | None = None
    startLabel: str | None = None
    endLabel: str | None = None
    xNorm: bool | None = None
    limit: float | None = None
    limitLabel: str | None = None


class TerrainReconCamera(ClosedModel):
    az: float | None = None
    tilt: float | None = None
    exag: float | None = None


class TerrainReconSpec(ClosedModel):
    flip: Annotated[int, Field(ge=0)] | None = None
    to: Literal["ridge", "valley"] | None = None
    clay: bool | None = None
    camera: TerrainReconCamera | None = None
    model: TerrainScene | None = None


class TerrainLessonMarks(ClosedModel):
    section: tuple[Point2D, Point2D] | None = None
    walk: list[Point2D] | None = None
    drop: Point2D | None = None
    east: Point2D | None = None
    west: Point2D | None = None
    westLabel: Point2D | None = None
    valley: list[Point2D] | None = None
    ridge: list[Point2D] | None = None


class TerrainScene(ClosedModel):
    kind: Literal["terrain"]
    size: tuple[Annotated[float, Field(gt=0)], Annotated[float, Field(gt=0)]] = (4000, 3000)
    interval: Annotated[int, Field(ge=5, le=500)] = 50
    features: list[TerrainFeature] | None = None
    relief: TerrainReliefWrapper | None = None
    lakes: list[TerrainLake] | None = None
    marks: TerrainMarks | None = None
    view: Literal[
        "map", "relief", "flatten", "split", "section", "map+profile", "relief+map", "profile", "recon",
        "method", "method-climb", "method-flow",
    ] = "map"
    method: Literal["method-climb", "method-flow"] | None = None
    tint: bool | None = None
    shade: bool | None = None
    labels: bool | None = None
    legend: bool | None = None
    profile: TerrainProfileSpec | None = None
    recon: TerrainReconSpec | None = None
    lessonMarks: TerrainLessonMarks | None = None
    start: Point2D | None = None
    limit: float | None = None
    alt: str | None = None

    @model_validator(mode="after")
    def has_relief_unless_method(self):
        needs_relief = self.view not in ("method", "method-climb", "method-flow", "profile")
        if self.view == "profile" and not (self.profile and self.profile.samples):
            needs_relief = True
        if needs_relief and not self.features and not self.relief:
            raise ValueError("terrain scene requires features or relief")
        return self

    def referenced_assets(self) -> set[str]:
        return set()


TerrainReconSpec.model_rebuild()


Scene3 = Annotated[Union[ImageScene, TerrainScene], Field(discriminator="kind")]

PLAYS_V3: dict[str, set[str]] = {
    "image": {"zoom", "pool", "sort", "slide", "wipe", "spot", "strategy", "rank", "compare", "sequence", "pipeline"},
    "terrain": {"turn", "rise", "flatten", "section", "trace", "sync", "flow", "flowsolve", "routes", "method-climb", "method-flow"},
}

AllPlay3 = Literal[
    "zoom", "pool", "sort", "slide", "wipe", "spot", "strategy", "rank", "compare", "sequence", "pipeline",
    "turn", "rise", "flatten", "section", "trace", "sync", "flow", "flowsolve", "routes", "method-climb", "method-flow",
]


def link_targets_v3(scene: ImageScene | TerrainScene | None) -> set[str]:
    if scene is None:
        return set()
    targets: set[str] = set()
    if scene.kind == "image":
        if scene.values:
            w = scene.width or 3
            rows = len(scene.values) // w
            for r in range(1, rows + 1):
                targets.add(f"r:{r}")
                for c in range(1, w + 1):
                    targets.add(f"p:{r},{c}")
            for c in range(1, w + 1):
                targets.add(f"col:{c}")
        if scene.other:
            targets.update({"patch:A", "patch:B"})
        if scene.regions:
            for reg in scene.regions:
                targets.add(f"region:{reg.id}")
                if reg.id in {"A", "B", "C"}:
                    targets.add(f"patch:{reg.id}")
        if scene.asset and not scene.values and not scene.regions:
            targets.update({"patch:A", "patch:B", "patch:C"})
            for r in range(1, 4):
                targets.add(f"r:{r}")
                for c in range(1, 4):
                    targets.add(f"p:{r},{c}")
            for c in range(1, 4):
                targets.add(f"col:{c}")
        return targets

    if scene.kind == "terrain":
        for p in (scene.marks.points if scene.marks and scene.marks.points else []):
            targets.add(f"pt:{p.id}")
        for s in (scene.marks.segments if scene.marks and scene.marks.segments else []):
            targets.add(f"seg:{s.id}")
        for r in (scene.marks.routes if scene.marks and scene.marks.routes else []):
            targets.add(f"route:{r.id}")
        for lk in (scene.lakes or []):
            targets.add(f"lake:{lk.id}")
        for lv in range(0, 1550, scene.interval):
            targets.add(f"line:{lv}")
        feats = scene.features or (scene.relief.features if scene.relief else [])
        for f in feats:
            fid = getattr(f, "id", None)
            if fid:
                targets.add(f"feature:{fid}")
            if f.type in ("valley", "ridge"):
                targets.add(f"feature:{f.type}")
        lm = scene.lessonMarks
        if lm or scene.view in ("relief", "section", "split"):
            targets.update({"pt:summit", "feature:east", "feature:west"})
        if lm:
            if lm.valley:
                targets.add("feature:valley")
            if lm.ridge:
                targets.add("feature:ridge")
            if lm.section:
                targets.add("path:section")
            if lm.walk:
                targets.add("route:walk")
        if scene.marks:
            if scene.marks.valley:
                targets.add("feature:valley")
            if scene.marks.ridge:
                targets.add("feature:ridge")
            if scene.marks.section:
                targets.add("path:section")
        return targets

    return set()


def check_situation_scene(scene: ImageScene | TerrainScene | None, context: str) -> None:
    """Situation scenes (checks, option pictures, practice stems) must never preload solution frames or relief shading."""
    if scene is None:
        return
    if scene.kind == "image":
        if scene.frames is not None:
            raise ValueError(f"{context}: situation scene must not carry solution 'frames'")
    elif scene.kind == "terrain":
        if scene.tint or scene.shade:
            raise ValueError(f"{context}: situation terrain map must not enable tint or hillshade")
        if scene.view in ("method-climb", "method-flow"):
            raise ValueError(f"{context}: situation scene cannot be a method diagram")


# --- SchemaVersion 3 bank models --------------------------------------------------------------------


class OptionObject3(ClosedModel):
    id: OptionId | None = None
    text: str = ""
    visual: Scene3 | None = None

    @model_validator(mode="after")
    def has_text_or_visual(self):
        if not self.text.strip() and self.visual is None:
            raise ValueError("an option must have text or a visual scene")
        check_situation_scene(self.visual, "option.visual")
        return self


class Item3(ClosedModel):
    id: Text
    prompt: Text
    options: Annotated[list[Union[Text, OptionObject3]], Field(min_length=4, max_length=4)]
    answer: OptionId | None = None
    correctOptionId: OptionId | None = None
    visual: Scene3 | None = None

    @model_validator(mode="after")
    def valid_item(self):
        if (self.answer is None) == (self.correctOptionId is None):
            raise ValueError(f"{self.id}: specify exactly one of 'answer' or 'correctOptionId'")
        check_situation_scene(self.visual, f"item {self.id}")
        return self

    def quiz_question(self) -> QuizQuestion:
        option_ids: list[str] = []
        texts: list[str] = []
        visuals: list[dict | None] = []
        for idx, opt in enumerate(self.options):
            default_id = "ABCD"[idx]
            if isinstance(opt, str):
                option_ids.append(default_id)
                texts.append(opt)
                visuals.append(None)
            else:
                option_ids.append(opt.id or default_id)
                texts.append(opt.text)
                visuals.append(opt.visual.model_dump(mode="json", exclude_none=True, by_alias=True) if opt.visual else None)
        if sorted(option_ids) != list("ABCD"):
            raise ValueError(f"{self.id}: options must have IDs A, B, C and D exactly once")
        key = self.answer or self.correctOptionId
        has_visuals = any(v is not None for v in visuals)
        return QuizQuestion(
            id=self.id,
            prompt=self.prompt,
            options=texts,
            option_ids=option_ids,
            answer=option_ids.index(key),
            visual=self.visual.model_dump(mode="json", exclude_none=True, by_alias=True) if self.visual else None,
            option_visuals=visuals if has_visuals else None,
        )


def _validate_sequence_options(
    options: dict[str, Any] | None,
    visual: ImageScene | TerrainScene | None,
    play: str | None,
    context: str,
) -> None:
    if not options:
        return
    frames = visual.frames if isinstance(visual, ImageScene) and visual.frames else None

    if "captions" in options:
        captions = options["captions"]
        if not isinstance(captions, list) or not captions or not all(isinstance(c, str) and c.strip() for c in captions):
            raise ValueError(f"{context}: options.captions must be a non-empty list of non-empty strings")
        if play == "sequence":
            if not frames:
                raise ValueError(f"{context}: options.captions on sequence play requires visual.frames")
            if len(captions) != len(frames):
                raise ValueError(
                    f"{context}: options.captions length ({len(captions)}) must match visual.frames length ({len(frames)})"
                )
        targets = link_targets_v3(visual)
        for cap in captions:
            unknown = {m.group(1).strip() for m in LINK_RE.finditer(cap)} - targets
            if unknown:
                raise ValueError(f"{context}: options.captions links to {sorted(unknown)}, which its picture does not have")

    if "magnify" in options:
        per_frame = options["magnify"]
        if play != "sequence" or not frames:
            raise ValueError(f"{context}: options.magnify requires play='sequence' with visual.frames")
        if not isinstance(per_frame, list) or len(per_frame) != len(frames):
            raise ValueError(f"{context}: options.magnify must be a list matching visual.frames length ({len(frames)})")
        for idx, entry in enumerate(per_frame):
            if isinstance(entry, bool):
                continue
            if not isinstance(entry, list):
                raise ValueError(f"{context}: options.magnify[{idx}] must be a boolean or list of magnify rects")
            for rect in entry:
                MagnifyRect.model_validate(rect)

    if "frameRegions" in options:
        frame_regions = options["frameRegions"]
        if play != "sequence" or not frames:
            raise ValueError(f"{context}: options.frameRegions requires play='sequence' with visual.frames")
        if not isinstance(frame_regions, list) or len(frame_regions) != len(frames):
            raise ValueError(f"{context}: options.frameRegions must be a list matching visual.frames length ({len(frames)})")
        valid_ids = {r.id for r in (visual.regions or [])} if isinstance(visual, ImageScene) else set()
        for idx, ids in enumerate(frame_regions):
            if not isinstance(ids, list) or not all(isinstance(rid, str) for rid in ids):
                raise ValueError(f"{context}: options.frameRegions[{idx}] must be a list of region IDs")
            missing = set(ids) - valid_ids
            if missing:
                raise ValueError(f"{context}: options.frameRegions[{idx}] references unknown regions {sorted(missing)}")


class Hint3(ClosedModel):
    level: Literal[1, 2, 3, 4] | None = None
    title: str | None = None
    text: Text
    focus: list[Union[Annotated[int, Field(ge=1)], Text]] | None = None
    visual: Scene3 | None = None
    play: AllPlay3 | None = None
    options: dict[str, Any] | None = None

    @model_validator(mode="after")
    def valid_hint_play(self):
        if self.visual is not None and self.play is not None and self.play not in PLAYS_V3[self.visual.kind]:
            raise ValueError(f"hint play '{self.play}' is invalid for {self.visual.kind} scene")
        _validate_sequence_options(self.options, self.visual, self.play, f"hint {self.level or ''}".strip())
        return self


class Exercise3(ClosedModel):
    id: Text
    title: Text
    statement: Text | None = None
    prompt: Text | None = None
    visual: Scene3 | None = None
    questions: Annotated[list[Item3], Field(min_length=1, max_length=100)]
    hints: Union[list[Hint3], dict[Literal["1", "2", "3", "4"], Hint3]]

    @model_validator(mode="after")
    def valid_exercise(self):
        if not self.statement and not self.prompt:
            raise ValueError(f"{self.id}: exercise needs 'statement' or 'prompt'")
        check_situation_scene(self.visual, f"exercise {self.id}")
        normalized = self.normalized_hints()
        if [h.level for h in normalized] != [1, 2, 3, 4]:
            raise ValueError(f"{self.id}: hints must have levels 1 through 4 exactly once")
        for h in normalized:
            if h.play is not None and h.visual is None and self.visual is not None:
                if h.play not in PLAYS_V3[self.visual.kind]:
                    raise ValueError(f"{self.id}: hint {h.level} play '{h.play}' is invalid for {self.visual.kind}")
        return self

    @property
    def body_text(self) -> str:
        return self.statement or self.prompt or ""

    def normalized_hints(self) -> list[Hint3]:
        if isinstance(self.hints, dict):
            return [h.model_copy(update={"level": int(k)}) for k, h in sorted(self.hints.items(), key=lambda kv: int(kv[0]))]
        return sorted(self.hints, key=lambda h: h.level or 0)


class LessonStep3(ClosedModel):
    id: Slug
    title: Text
    text: Text
    visual: Scene3 | None = None
    play: AllPlay3 | None = None
    options: dict[str, Any] | None = None
    action: str | None = None

    @model_validator(mode="after")
    def playable_and_linked(self):
        if self.play is not None:
            if self.visual is None or self.play not in PLAYS_V3[self.visual.kind]:
                kind = self.visual.kind if self.visual else None
                raise ValueError(f"lesson step {self.id}: '{self.play}' cannot play a {kind} scene")
        unknown = {m.group(1).strip() for m in LINK_RE.finditer(self.text)} - link_targets_v3(self.visual)
        if unknown:
            raise ValueError(f"lesson step {self.id}: links to {sorted(unknown)}, which its picture does not have")
        _validate_sequence_options(self.options, self.visual, self.play, f"lesson step {self.id}")
        return self


class ReferenceSection3(ClosedModel):
    title: Text
    body: Text


class Reference3(ClosedModel):
    title: Text
    sections: Annotated[list[ReferenceSection3], Field(min_length=1)]


class Domain3(ClosedModel):
    schemaVersion: Literal[3]
    id: Literal["image-processing", "topography"]
    title: Text
    accent: Accent = "teal"
    reference: Reference3
    lesson: Annotated[list[LessonStep3], Field(min_length=1, max_length=12)]
    forms: dict[Literal["X", "Y"], Annotated[list[Item3], Field(min_length=8, max_length=8)]]
    training: Annotated[list[Exercise3], Field(min_length=2, max_length=2)]

    @model_validator(mode="after")
    def unique_ids(self):
        if set(self.forms) != {"X", "Y"}:
            raise ValueError(f"{self.id}: both assessment forms X and Y are required")
        lesson_ids = [step.id for step in self.lesson]
        if len(set(lesson_ids)) != len(lesson_ids):
            raise ValueError(f"{self.id}: lesson step IDs must be unique")
        identifiers = [item.id for form in self.forms.values() for item in form]
        identifiers.extend(item.id for exercise in self.training for item in exercise.questions)
        identifiers.extend(exercise.id for exercise in self.training)
        if len(set(identifiers)) != len(identifiers):
            raise ValueError(f"{self.id}: exercise and item IDs must be unique within the domain")
        return self

    def public_lesson(self) -> list[dict]:
        return [step.model_dump(mode="json", exclude={"action"}, exclude_none=True, by_alias=True) for step in self.lesson]

    def animated_steps(self) -> list[str]:
        return [step.id for step in self.lesson if step.play is not None]

    def referenced_assets(self) -> set[str]:
        names: set[str] = set()
        for step in self.lesson:
            if step.visual:
                names.update(step.visual.referenced_assets())
        for form in self.forms.values():
            for item in form:
                if item.visual:
                    names.update(item.visual.referenced_assets())
                for opt in item.options:
                    if isinstance(opt, OptionObject3) and opt.visual:
                        names.update(opt.visual.referenced_assets())
        for ex in self.training:
            if ex.visual:
                names.update(ex.visual.referenced_assets())
            for item in ex.questions:
                if item.visual:
                    names.update(item.visual.referenced_assets())
                for opt in item.options:
                    if isinstance(opt, OptionObject3) and opt.visual:
                        names.update(opt.visual.referenced_assets())
            for hint in ex.normalized_hints():
                if hint.visual:
                    names.update(hint.visual.referenced_assets())
        return names


def check_bank_assets(bank: Domain3, content_dir: Path) -> list[str]:
    """Verify every asset named by `bank` exists in `assets/<bank.id>/` and is <= 1.5 MB."""
    errors: list[str] = []
    asset_dir = (content_dir / "assets" / bank.id).resolve()
    for name in sorted(bank.referenced_assets()):
        if not ASSET_NAME_RE.fullmatch(name):
            errors.append(f"{bank.id}: invalid asset filename {name!r}")
            continue
        path = (asset_dir / name).resolve()
        if not path.is_relative_to(asset_dir) or not path.is_file():
            errors.append(f"{bank.id}: missing asset assets/{bank.id}/{name}")
            continue
        size = path.stat().st_size
        if size > MAX_ASSET_BYTES:
            errors.append(f"{bank.id}: asset {name} is {size} bytes (max {MAX_ASSET_BYTES})")
    return errors
