"""Check content/problems.json (SPEC §7.3), content/texts.json, content/llm_prompts.json.

Usage, from the repo root:
    python scripts/validate_content.py
    python scripts/validate_content.py --file other/problems.json --texts other/texts.json --prompts other/llm_prompts.json

Exit code 0 when there is no error, 1 otherwise. Warnings (e.g. "still in draft") never fail.
"""

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pydantic import ValidationError  # noqa: E402

from backend.dual_domain import load_banks, make_problems, study_copy  # noqa: E402
from backend.content import (  # noqa: E402
    BLANK_PATTERN,
    EXPECTED_PROBLEM_IDS,
    NUM_BLANKS,
    PROBLEMS_PATH,
    PROMPT_PLACEHOLDERS,
    PROMPTS_PATH,
    TEXTS_PATH,
    Problem,
    expected_subtopic_and_role,
    fill_skeleton,
    load_prompts,
    load_raw_problems,
    load_texts,
)
from backend.counterbalance import VERSIONS  # noqa: E402
from backend.questionnaires import AI_USE_VALUES, FAMILIARITY_VALUES, TECHNIQUES  # noqa: E402
from backend.runner import RunnerUnavailable  # noqa: E402
from backend.scoring import find_failures, score_answers, values_match  # noqa: E402

REQUIRED_TEXT_SECTIONS = [
    "ui", "header", "protection", "consent", "background", "guide", "version_intro", "tutor", "prediction", "questionnaire",
    "break", "debrief", "done",
]
ITEM_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")  # e.g. imi_pc_1: the key under which the answer is stored
CHAT_TEXT_KEYS = ["placeholder", "send_button", "you", "typing", "unavailable", "limit_reached"]  # tutor.chat
PROTECTION_TEXT_KEYS = ["paste_blocked", "window_inactive", "screenshot", "fullscreen_banner", "fullscreen_button"]
# The v3 interface (SPEC §3.2): texts that must exist and not be empty, per section ("a.b" = key b inside a).
UI_TEXT_KEYS = {
    "ui": [
        "no_help", "timer_warning", "timer_danger", "timer_one_minute", "timer_ten_seconds", "blank_placeholder",
        "run_shortcut", "run_error_title", "confirm_one", "confirm_many", "confirm_submit", "confirm_cancel",
        "submitted", "timeout_submitted", "required_note", "missing_answer",
    ],
    "prediction": ["question", "unit_instruction", "input_label"],
    "header": ["part", "start", "end", "progress", "progress_value"],
    "guide": ["title", "intro", "next", "button"],
    "tutor": ["level", "shown", "all_shown", "solution_shown", "illustration", "empty.answer_first", "empty.system", "empty.learner"],
}
STEP_TYPES = [
    "consent", "background", "tutorial", "pre_test", "version_intro", "training", "prediction", "post_test", "questionnaire",
    "break", "debrief", "done",
]
# Placeholders the app fills in: they must stay in the text.
PLACEHOLDERS = {
    "ui.confirm_many": ["{n}"], "header.part": ["{n}", "{total}"], "header.progress_value": ["{n}", "{total}"],
    "tutor.level": ["{n}"],
}


def check_example_display(problem: Problem) -> list[str]:
    """The displayed example must mean the same values as `example` (e.g. "(5, 8)" for [5, 8])."""
    display = problem.example_display
    try:
        call = ast.parse(display.call, mode="eval").body
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and not call.keywords):
            return ["example_display.call must look like function_name(arg1, arg2, ...)"]
        if call.func.id != problem.function_name:
            return [f"example_display.call must call {problem.function_name}"]
        shown_args = [ast.literal_eval(arg) for arg in call.args]
        shown_result = ast.literal_eval(display.result)
    except (SyntaxError, ValueError) as exc:
        return [f"example_display is not valid Python values: {exc}"]
    errors = []
    if not values_match(shown_args, problem.example.args):
        errors.append(f"example_display.call shows {shown_args}, but example.args is {problem.example.args}")
    if not values_match(shown_result, problem.example.expected):
        errors.append(f"example_display.result shows {shown_result!r}, but example.expected is {problem.example.expected!r}")
    return errors


def check_quiz(problem: Problem) -> list[str]:
    """A quiz (the schema already checked 4 questions with 4 options): ids, scoring and no repeated question."""
    errors = []
    if problem.id in EXPECTED_PROBLEM_IDS:
        subtopic, role = expected_subtopic_and_role(problem.id)
        if (problem.subtopic, problem.role) != (subtopic, role):
            errors.append(f"id '{problem.id}' needs subtopic={subtopic!r} and role={role!r}")
    if len({question.prompt for question in problem.questions}) != NUM_BLANKS:
        errors.append("quiz questions must all be different")
    if score_answers(problem, problem.reference_blanks).score != 100:
        errors.append("scoring the answer key does not give 100")
    if score_answers(problem, [""] * NUM_BLANKS).score != 0:
        errors.append("scoring 4 empty answers does not give 0")
    return errors


def check_problem(problem: Problem) -> list[str]:
    """All errors for one problem that already matches the schema."""
    if problem.is_quiz:
        return check_quiz(problem)
    errors = []

    # 1. Exactly 4 blanks.
    placeholders = sorted(BLANK_PATTERN.findall(problem.skeleton))
    if placeholders != [str(i) for i in range(NUM_BLANKS)]:
        errors.append(f"skeleton must contain {{{{0}}}}..{{{{3}}}} exactly once each (found {placeholders})")
    if len(problem.reference_blanks) != NUM_BLANKS or any(b.strip() == "" for b in problem.reference_blanks):
        errors.append("reference_blanks must be exactly 4 non-empty strings")
    if errors:
        return errors  # nothing can be run without valid blanks

    # 2. Consistency of the other fields.
    if problem.id in EXPECTED_PROBLEM_IDS:
        subtopic, role = expected_subtopic_and_role(problem.id)
        if (problem.subtopic, problem.role) != (subtopic, role):
            errors.append(f"id '{problem.id}' needs subtopic={subtopic!r} and role={role!r}")
    if f"def {problem.function_name}(" not in problem.skeleton:
        errors.append(f"skeleton does not define function '{problem.function_name}'")
    if not 8 <= len(problem.tests) <= 16:
        errors.append(f"needs 8 to 16 tests (has {len(problem.tests)})")
    if any(test.args == problem.example.args for test in problem.tests):
        errors.append("hidden tests must use inputs different from the public example")
    test_inputs = [json.dumps(test.args, sort_keys=True) for test in problem.tests]
    if len(test_inputs) != len(set(test_inputs)):
        errors.append("hidden tests contain duplicate inputs")
    if problem.example_display is not None:
        errors += check_example_display(problem)

    # 3. The reference solution passes the example and all tests.
    reference_code = fill_skeleton(problem.skeleton, problem.reference_blanks)
    try:
        for failure in find_failures(reference_code, problem, [problem.example]):
            errors.append(f"reference solution fails the example: {failure}")
        for failure in find_failures(reference_code, problem):
            errors.append(f"reference solution fails a test: {failure}")

        # 4. Scoring: reference = 100, empty = 0.
        reference_score = score_answers(problem, problem.reference_blanks).score
        if reference_score != 100:
            errors.append(f"scoring the reference blanks gives {reference_score}, expected 100")
        empty_score = score_answers(problem, [""] * NUM_BLANKS).score
        if empty_score != 0:
            errors.append(f"scoring 4 empty blanks gives {empty_score}, expected 0")
    except RunnerUnavailable as exc:
        errors.append(f"could not validate reference execution: {exc}")

    # 5. Hints: only for train problems; level 4 is the completed reference code.
    if problem.role == "train":
        hints = problem.hints or {}
        if sorted(hints) != ["1", "2", "3", "4"] or any(text.strip() == "" for text in hints.values()):
            errors.append('train problems need 4 non-empty hints with keys "1", "2", "3", "4"')
        elif hints["4"].strip() != reference_code.strip():
            errors.append("hint level 4 must be exactly the completed reference code")
    elif problem.hints is not None:
        errors.append("hints must be null for non-train problems")

    return errors


def check_control_items(items) -> list[str]:
    """The perceived-control statements: [{"id": "imi_pc_1", "text": "...", "reversed": false}, ...] (SPEC §9)."""
    if not isinstance(items, list) or not items:
        return ["questionnaire.items must be a non-empty list of statements"]
    errors = []
    seen = set()
    for number, item in enumerate(items, start=1):
        name = f"questionnaire.items #{number}"
        if not isinstance(item, dict) or set(item) != {"id", "text", "reversed"}:
            errors.append(f'{name} must have exactly the keys "id", "text" and "reversed"')
            continue
        item_id = item["id"]
        if not isinstance(item_id, str) or not ITEM_ID_PATTERN.match(item_id) or item_id == "manip_check":
            errors.append(f"{name}: id {item_id!r} must be lowercase letters, digits or _ (and not manip_check)")
        elif item_id in seen:
            errors.append(f"{name}: id {item_id!r} is used twice")
        if isinstance(item_id, str):
            seen.add(item_id)
        if not isinstance(item["text"], str) or not item["text"].strip():
            errors.append(f"{name}: text must not be empty")
        if item_id != f"imi_pc_{number}":
            errors.append(f"{name}: expected id imi_pc_{number}")
        if item["reversed"] is not (number in {2, 3, 4, 5, 7}):
            errors.append(f"{name}: reversed must be {str(number in {2, 3, 4, 5, 7}).lower()}")
    if len(items) != 7:
        errors.append("questionnaire.items must contain all seven Perceived Choice statements")
    return errors


def check_texts(texts: dict) -> tuple[list[str], list[str]]:
    """Errors and warnings for texts.json. The option keys must match the values the server accepts."""
    missing = [section for section in REQUIRED_TEXT_SECTIONS if section not in texts]
    if missing:
        return [f"missing sections: {', '.join(missing)}"], []

    errors = []
    background = texts["background"]
    expected_keys = [
        ("version_intro", texts["version_intro"], VERSIONS),
        ("tutor.level_labels", texts["tutor"].get("level_labels", {}), ["1", "2", "3", "4"]),
        ("background.techniques", background.get("techniques", {}), TECHNIQUES),
        ("background.familiarity_options", background.get("familiarity_options", {}), FAMILIARITY_VALUES),
        ("background.ai_use_options", background.get("ai_use_options", {}), AI_USE_VALUES),
    ]
    for name, section, keys in expected_keys:
        if list(section) != keys:
            errors.append(f"{name} must have exactly the keys {keys}, in this order (found {list(section)})")
    errors += check_control_items(texts["questionnaire"].get("items"))
    chat_texts = texts["tutor"].get("chat", {})
    missing_chat = [key for key in CHAT_TEXT_KEYS if not str(chat_texts.get(key, "")).strip()]
    if missing_chat:
        errors.append(f"tutor.chat needs a non-empty text for: {', '.join(missing_chat)}")
    protection = texts["protection"]
    missing_protection = [key for key in PROTECTION_TEXT_KEYS if not str(protection.get(key, "")).strip()]
    if missing_protection:
        errors.append(f"protection needs a non-empty text for: {', '.join(missing_protection)}")
    errors += check_ui_texts(texts)
    errors += check_guide_sections(texts["guide"].get("sections"))
    errors += check_contacts(texts["consent"])

    warnings = [
        f"texts.json {name}: {section['_review']}"
        for name, section in texts.items()
        if isinstance(section, dict) and "_review" in section
    ]
    return errors, warnings


def check_contacts(consent: dict) -> list[str]:
    """consent.contacts: the study team shown on the consent and debrief screens, each with a name and an email."""
    errors = [f"consent needs a non-empty text for: {key}" for key in ("contacts_heading", "contacts_hint")
              if not str(consent.get(key, "")).strip()]
    contacts = consent.get("contacts")
    if not isinstance(contacts, list) or not contacts:
        return errors + ["consent.contacts needs at least one {name, email}"]
    for number, contact in enumerate(contacts, start=1):
        if not isinstance(contact, dict) or not str(contact.get("name", "")).strip():
            errors.append(f"consent.contacts #{number} needs a name")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(contact.get("email", ""))):
            errors.append(f"consent.contacts #{number} ({contact['name']}) needs a valid email")
    return errors


def check_guide_sections(sections) -> list[str]:
    """guide.sections: each one a heading and at least one list of texts (paragraphs, steps or items)."""
    if not isinstance(sections, list) or not sections:
        return ["guide.sections must be a non-empty list"]
    errors = []
    for number, section in enumerate(sections, start=1):
        if not isinstance(section, dict) or not str(section.get("heading", "")).strip():
            errors.append(f"guide.sections #{number} needs a non-empty heading")
            continue
        lists = [section[key] for key in ("paragraphs", "steps", "items") if key in section]
        valid = [
            isinstance(texts, list) and texts and all(isinstance(text, str) and text.strip() for text in texts)
            for texts in lists
        ]
        if not lists or not all(valid):
            errors.append(f"guide.sections #{number} needs non-empty texts in 'paragraphs', 'steps' or 'items'")
    return errors


def text_at(texts: dict, path: str) -> str:
    """texts["tutor"]["empty"]["system"] for "tutor.empty.system"; "" when missing."""
    value = texts
    for key in path.split("."):
        value = value.get(key, {}) if isinstance(value, dict) else {}
    return value if isinstance(value, str) else ""


def check_ui_texts(texts: dict) -> list[str]:
    """The texts of the v3 interface (SPEC §3.2): present, not empty, with their placeholders."""
    errors = []
    for section, keys in UI_TEXT_KEYS.items():
        missing = [key for key in keys if not text_at(texts, f"{section}.{key}").strip()]
        if missing:
            errors.append(f"{section} needs a non-empty text for: {', '.join(missing)}")
    steps = texts["header"].get("steps", {})
    if list(steps) != STEP_TYPES or not all(str(name).strip() for name in steps.values()):
        errors.append(f"header.steps must have a non-empty name for exactly these steps, in this order: {STEP_TYPES}")
    for path, placeholders in PLACEHOLDERS.items():
        text = text_at(texts, path)
        for placeholder in placeholders:
            if text and placeholder not in text:
                errors.append(f"{path} must contain {placeholder}")
    return errors


def check_prompts(prompts: dict) -> list[str]:
    """The version 1 chatbot's prompt (SPEC §6.2.3): a version and a system prompt with the 3 placeholders."""
    errors = []
    if not isinstance(prompts.get("version"), str) or not prompts["version"].strip():
        errors.append('"version" must be a non-empty text (it is recorded with every chat message)')
    system_prompt = prompts.get("system_prompt")
    if not isinstance(system_prompt, str) or not system_prompt.strip():
        errors.append('"system_prompt" must be a non-empty text')
    else:
        missing = [placeholder for placeholder in PROMPT_PLACEHOLDERS if placeholder not in system_prompt]
        if missing:
            errors.append(f"system_prompt must contain {', '.join(missing)}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate content/problems.json, texts.json and llm_prompts.json")
    parser.add_argument("--file", default=str(PROBLEMS_PATH), help="problems file to check")
    parser.add_argument("--texts", default=str(TEXTS_PATH), help="texts file to check")
    parser.add_argument("--prompts", default=str(PROMPTS_PATH), help="LLM prompts file to check")
    parser.add_argument("--dual-domain", type=Path, help="directory with genetics.json and transmissions.json")
    parser.add_argument("--interactive", type=Path, help="schemaVersion 3 topic bank JSON or directory of banks")
    parser.add_argument("--domain-verifier", action="append", default=[], type=Path,
                        help="optional external domain mathematical verifier script (e.g. topo verify.cjs or luma audit.mjs)")
    args = parser.parse_args()

    if args.interactive is not None:
        from backend.scenes import Domain3, check_bank_assets

        target = args.interactive
        paths = [target] if target.is_file() else sorted(target.glob("*.json"))
        if not paths:
            print(f"ERROR    no JSON bank found at {target}")
            return 1
        errors = 0
        for path in paths:
            try:
                bank = Domain3.model_validate_json(path.read_text(encoding="utf-8"))
                make_problems({bank.id: bank})
            except (OSError, ValueError) as exc:
                print(f"ERROR    {path.name}: {exc}")
                errors += 1
                continue
            bank_errors = check_bank_assets(bank, path.parent)
            # Check for unreferenced assets and valid PNG/JPEG signatures when assets exist
            referenced = bank.referenced_assets()
            asset_dir = path.parent / "assets" / bank.id
            if asset_dir.is_dir():
                on_disk = {f.name for f in asset_dir.iterdir() if f.is_file()}
                extras = sorted(on_disk - referenced)
                if extras:
                    bank_errors.append(f"{bank.id}: unreferenced asset(s) in {asset_dir}: {', '.join(extras[:5])}")
                for name in sorted(referenced & on_disk):
                    head = (asset_dir / name).read_bytes()[:12]
                    if not (head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff") or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")):
                        bank_errors.append(f"{bank.id}: asset {name} does not have a valid PNG/JPEG/WebP header")
            # Check balanced A/B/C/D answer distribution on 8-item assessment forms and terrain profile bounds
            for form_name, items in bank.forms.items():
                if len(items) == 8:
                    counts = Counter(item.answer for item in items)
                    if any(counts.get(letter, 0) != 2 for letter in ("A", "B", "C", "D")):
                        bank_errors.append(f"{bank.id}: form {form_name} answer distribution is unbalanced: {dict(counts)}")
                for item in items:
                    for opt in item.options:
                        vis = getattr(opt, "visual", None)
                        if vis and getattr(vis, "kind", None) == "terrain" and getattr(vis, "view", None) == "profile":
                            prof = vis.profile
                            if prof and prof.samples:
                                ts = [pt[0] for pt in prof.samples]
                                if any(ts[i] > ts[i + 1] for i in range(len(ts) - 1)):
                                    bank_errors.append(f"{bank.id}: {item.id} profile samples are not monotonic in t")
            for err in bank_errors:
                print(f"ERROR    {err}")
                errors += 1
            if not bank_errors:
                sizes = ", ".join(str(len(ex.questions)) for ex in bank.training)
                print(f"OK       {bank.id} (schema 3): {len(bank.lesson)} lesson steps, 8+8 items, training counts {sizes}, {len(referenced)} asset(s)")
        for verifier in args.domain_verifier:
            if not verifier.exists():
                print(f"ERROR    domain verifier not found: {verifier}")
                errors += 1
                continue
            cmd = ["node", str(verifier)] if verifier.suffix in (".js", ".cjs", ".mjs") else [sys.executable, str(verifier)]
            proc = subprocess.run(cmd, cwd=verifier.parent.parent if verifier.parent.name in ("verify", "research") else verifier.parent,
                                  capture_output=True, text=True)
            if proc.returncode != 0:
                print(f"ERROR    domain verifier {verifier.name} failed:\n{proc.stdout}\n{proc.stderr}")
                errors += 1
            else:
                summary = (proc.stdout.strip().splitlines() or ["ok"])[-1]
                print(f"OK       verifier {verifier.name}: {summary}")
        return 1 if errors else 0

    if args.dual_domain is not None:
        try:
            banks = load_banks(args.dual_domain)
            make_problems(banks)
            study_copy()
        except (OSError, ValueError) as exc:
            print(f"ERROR    {exc}")
            return 1
        for domain, bank in banks.items():
            sizes = ", ".join(str(len(exercise.questions)) for exercise in bank.training)
            print(f"OK       {domain}: 8 questions per assessment form, training counts {sizes}")
        return 0

    try:
        raw_items = load_raw_problems(args.file)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR    cannot read {args.file}: {exc}")
        return 1

    error_count = 0
    warning_count = 0
    seen_ids = []

    for index, item in enumerate(raw_items):
        label = item.get("id", f"problem #{index}") if isinstance(item, dict) else f"problem #{index}"
        try:
            problem = Problem.model_validate(item)
        except ValidationError as exc:
            for err in exc.errors():
                location = ".".join(str(part) for part in err["loc"])
                print(f"ERROR    {label}: schema: {location}: {err['msg']}")
                error_count += 1
            continue

        errors = check_problem(problem)
        if problem.id in seen_ids:
            errors.append("duplicate id")
        seen_ids.append(problem.id)

        for error in errors:
            print(f"ERROR    {label}: {error}")
        error_count += len(errors)
        if not errors:
            print(f"OK       {label}")

        if problem.review_status == "draft":
            print(f"WARNING  {label}: still in draft (needs team review)")
            warning_count += 1
        if problem.id not in EXPECTED_PROBLEM_IDS:
            print(f"WARNING  {label}: id is not used by the study plan")
            warning_count += 1

    missing = [problem_id for problem_id in EXPECTED_PROBLEM_IDS if problem_id not in seen_ids]
    if missing:
        print(f"ERROR    {len(missing)} study problem(s) missing: {', '.join(missing)}")
        error_count += 1

    try:
        text_errors, text_warnings = check_texts(load_texts(args.texts))
    except (OSError, json.JSONDecodeError) as exc:
        text_errors, text_warnings = [f"cannot read {args.texts}: {exc}"], []
    for error in text_errors:
        print(f"ERROR    texts.json: {error}")
    if not text_errors:
        print("OK       texts.json")
    for warning in text_warnings:
        print(f"WARNING  {warning}")
    error_count += len(text_errors)
    warning_count += len(text_warnings)

    try:
        prompt_errors = check_prompts(load_prompts(args.prompts))
    except (OSError, json.JSONDecodeError) as exc:
        prompt_errors = [f"cannot read {args.prompts}: {exc}"]
    for error in prompt_errors:
        print(f"ERROR    llm_prompts.json: {error}")
    if not prompt_errors:
        print("OK       llm_prompts.json")
    error_count += len(prompt_errors)

    print(
        f"\n{len(raw_items)} problem(s), texts and prompts checked: "
        f"{error_count} error(s), {warning_count} warning(s)."
    )
    return 1 if error_count else 0


if __name__ == "__main__":
    sys.exit(main())
