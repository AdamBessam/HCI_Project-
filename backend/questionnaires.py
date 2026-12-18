"""Answers to the non-problem screens (SPEC §9): what each screen sends, and the checks.

The labels shown to participants live in content/texts.json. The allowed VALUES of the background
options are defined here, because the analysis depends on them; scripts/validate_content.py checks
that texts.json offers exactly these values. The perceived-control statements are the exception:
they are defined in texts.json (each with an `id` and a `reversed` flag) so the team can add items.

What each screen sends as `data` (all fields required unless noted):
    consent        {"agreed": true}
    background     {"years_programming": 0-60 (decimals allowed), "python_level": 1-5,
                    "know_loops" / "know_lists" / "know_strings": FAMILIARITY_VALUES,
                    "ai_use": AI_USE_VALUES}
    prediction     {"predicted": integer}   (0–100 percent, inclusive)
    questionnaire  {"<item id>": 1-7 for each perceived-control item (e.g. "imi_pc_1"),
                    "manip_check": 1-7}   (raw values, reverse scoring is in metrics)
    debrief        {"comment": optional text, max 2000 characters}
    version_intro, break: nothing
"""

from backend.content import study_texts
from backend.counterbalance import study_domains
from backend.dual_domain import study_copy

# interactive-mcq-v2 (agreed with the analysis owner on 17 Dec 2026, see docs/interactive/contracts.md).
LESSON_MOTION_VALUES = ("played", "skipped", "static")
BRANCHES = ("opened", "not_opened", "unknown")
MAX_EXPLANATION_COMMENT = 500

TECHNIQUES = ["loops", "lists", "strings"]  # the topics of the three parts (16 Dec 2026)
FAMILIARITY_VALUES = ["never_heard", "heard", "used"]
AI_USE_VALUES = ["never", "monthly", "weekly", "daily"]

MAX_YEARS = 60
MAX_COMMENT_LENGTH = 2000


class InvalidAnswers(ValueError):
    """Answers missing or out of range (the API answers 422)."""


def integer_answer(data: dict, key: str, low: int, high: int) -> int:
    value = data.get(key)
    is_integer = isinstance(value, int) and not isinstance(value, bool)
    if not is_integer or not low <= value <= high:
        raise InvalidAnswers(f"'{key}' must be a whole number from {low} to {high}.")
    return value


def choice_answer(data: dict, key: str, allowed: list[str]) -> str:
    value = data.get(key)
    if value not in allowed:
        raise InvalidAnswers(f"'{key}' must be one of {allowed}.")
    return value


def check_consent(data: dict) -> dict:
    if data.get("agreed") is not True:
        raise InvalidAnswers("Consent must be given ('agreed': true).")
    return {"agreed": True}


def check_background(data: dict) -> dict:
    years = data.get("years_programming")
    if isinstance(years, bool) or not isinstance(years, (int, float)) or not 0 <= years <= MAX_YEARS:
        raise InvalidAnswers(f"'years_programming' must be a number from 0 to {MAX_YEARS}.")
    answers = {"years_programming": years, "python_level": integer_answer(data, "python_level", 1, 5)}
    for technique in TECHNIQUES:
        key = f"know_{technique}"
        answers[key] = choice_answer(data, key, FAMILIARITY_VALUES)
    answers["ai_use"] = choice_answer(data, "ai_use", AI_USE_VALUES)
    return answers


def check_prediction(data: dict) -> dict:
    return {"predicted": integer_answer(data, "predicted", 0, 100)}


def control_items() -> list[dict]:
    """The perceived-control statements, in order: [{"id": "imi_pc_1", "text": "...", "reversed": False}, ...]."""
    return study_texts()["questionnaire"]["items"]


def check_questionnaire(data: dict) -> dict:
    answers = {item["id"]: integer_answer(data, item["id"], 1, 7) for item in control_items()}
    answers["manip_check"] = integer_answer(data, "manip_check", 1, 7)
    return answers


def check_debrief(data: dict) -> dict:
    comment = data.get("comment", "")
    if not isinstance(comment, str) or len(comment) > MAX_COMMENT_LENGTH:
        raise InvalidAnswers(f"'comment' must be a text of at most {MAX_COMMENT_LENGTH} characters.")
    return {"comment": comment.strip()}


def no_answers(data: dict) -> dict:
    return {}


CHECKS = {
    "consent": check_consent,
    "background": check_background,
    "reference_intro": no_answers,
    "explanations": no_answers,
    "version_intro": no_answers,
    "prediction": check_prediction,
    "questionnaire": check_questionnaire,
    "break": no_answers,
    "debrief": check_debrief,
}


def strict_count(data: dict, key: str, high: int) -> int:
    """A whole number typed as a JSON integer: never a boolean, a float such as 7.0, or a string."""
    value = data.get(key)
    if type(value) is not int or not 0 <= value <= high:
        raise InvalidAnswers(f"'{key}' must be a whole number from 0 to {high}.")
    return value


def check_interactive(step_type: str, data: dict, context: dict) -> dict | None:
    """interactive-mcq-v2 screens whose answers differ from v1. None: the v1 rule applies."""
    if step_type == "reference_intro":
        if data.get("ready") is not True:
            raise InvalidAnswers("Confirm you are ready to start the pre-test.")
        motion = data.get("lesson_motion", {})
        animated = set(context.get("animated_steps", ()))
        if (not isinstance(motion, dict) or not set(motion) <= animated
                or any(value not in LESSON_MOTION_VALUES for value in motion.values())):
            raise InvalidAnswers("'lesson_motion' must map lesson steps to played, skipped or static.")
        return {"ready": True, "lesson_motion": dict(motion)}
    if step_type == "prediction":
        return {"predicted_correct": strict_count(data, "predicted_correct", context["post_items"])}
    if step_type == "explanations":
        return check_explanations(data, context["branches"])
    if step_type == "debrief":
        return {}  # the single optional comment belongs to the explanations step
    return None


def check_explanations(data: dict, branches: dict[int, str]) -> dict:
    """One optional choice per part on the branch the server resolved, a preference and a comment.

    Unanswered keys are omitted. A reason for the other branch, or for a part with an unknown branch, is rejected.
    """
    prompts = study_copy()["explanations"]
    codes = {key: [option["code"] for option in prompts[key]["options"]]
             for key in ("hint_reason", "no_hint_reason", "interface_preference")}
    answers = {}
    for part, branch in sorted(branches.items()):
        if branch not in BRANCHES:
            raise ValueError(f"part {part}: unknown branch {branch!r}")
        answers[f"part{part}_branch"] = branch
        expected = {"opened": "hint_reason", "not_opened": "no_hint_reason"}.get(branch)
        for key in ("hint_reason", "no_hint_reason"):
            field = f"part{part}_{key}"
            if data.get(field) is None:
                continue
            if key != expected:
                raise InvalidAnswers(f"'{field}' does not apply to part {part}.")
            answers[field] = choice_answer(data, field, codes[key])
    if data.get("interface_preference") is not None:
        answers["interface_preference"] = choice_answer(data, "interface_preference", codes["interface_preference"])
    comment = data.get("comment")
    if comment is not None:
        if not isinstance(comment, str) or len(comment) > MAX_EXPLANATION_COMMENT:
            raise InvalidAnswers(f"'comment' must be text of at most {MAX_EXPLANATION_COMMENT} characters.")
        if comment.strip():
            answers["comment"] = comment.strip()
    return answers


def check_answers(step_type: str, data: dict, *, mcq=False, interactive=False, context=None, protocol=None) -> dict:
    """The cleaned answers to store for a screen (unknown fields are dropped).

    Raises InvalidAnswers if something is missing or out of range. `context` carries what the server knows about
    the session for the interactive-mcq-v2 / visual-mcq-v3 rules: the lesson's animated steps, the post-test length
    and the hint branches.
    """
    if interactive:
        mcq = True
        checked = check_interactive(step_type, data, context or {})
        if checked is not None:
            return checked
    if mcq and step_type == "background":
        categories = list(study_copy()["background"]["familiarity_options"])
        return {"prior_exposure": choice_answer(data, "prior_exposure", ["yes", "no", "unsure"]),
                **{f"know_{domain}": choice_answer(data, f"know_{domain}", categories)
                   for domain in study_domains(interactive if protocol is None else None, protocol=protocol)}}
    if mcq and step_type == "reference_intro" and data.get("ready") is not True:
        raise InvalidAnswers("Confirm you are ready to start the pre-test.")
    if mcq and step_type == "reference_intro":
        return {"ready": True}
    answers = CHECKS[step_type](data)
    if mcq and step_type == "explanations":
        prompts = study_copy()["explanations"]
        keys = [f"part{part}_{item['id']}" for part in (1, 2) for item in prompts["per_part"]]
        keys.extend(item["id"] for item in prompts["overall"])
        for key in keys:
            answer = data.get(key, "")
            if not isinstance(answer, str) or len(answer) > MAX_COMMENT_LENGTH:
                raise InvalidAnswers(f"'{key}' must be text of at most {MAX_COMMENT_LENGTH} characters.")
            answers[key] = answer.strip()
    return answers
