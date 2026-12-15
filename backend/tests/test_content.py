import json
import os
import subprocess
import sys

from backend.config import ROOT
from backend.content import EXPECTED_PROBLEM_IDS, fill_skeleton, load_texts

VALIDATOR = ROOT / "scripts" / "validate_content.py"


def run_validator(*args, env=None):
    return subprocess.run(
        [sys.executable, str(VALIDATOR), *args], capture_output=True, text=True, cwd=ROOT, timeout=120,
        env=None if env is None else {**os.environ, **env},
    )


def test_every_study_problem_is_written(problems):
    assert sorted(problems) == sorted(EXPECTED_PROBLEM_IDS)
    train = [p for p in problems.values() if p.role == "train"]
    assert len(train) == 6
    assert sum(len(p.hints) for p in train) == 24


def test_titles_are_unique(problems):
    titles = [p.title for p in problems.values()]
    assert len(titles) == len(set(titles))


def test_expected_problem_ids():
    assert len(EXPECTED_PROBLEM_IDS) == 16  # 15 study problems + tutorial
    assert "ps_post2" in EXPECTED_PROBLEM_IDS


def test_fill_skeleton(problems):
    problem = problems["sw_pre"]
    code = fill_skeleton(problem.skeleton, problem.reference_blanks)
    assert "{{" not in code
    assert "    total = sum(steps[:k])\n" in code
    assert "        total = total + steps[i] - steps[i - k]\n" in code


def test_fill_skeleton_cleans_answers_and_keeps_braces():
    assert fill_skeleton("x = {{0}}\n", ["  1 +\n 2  "]) == "x = 1 +  2\n"
    assert fill_skeleton("x = {{0}}\n", ["{'a': 1}"]) == "x = {'a': 1}\n"


def test_texts_file():
    texts = load_texts()
    assert set(texts["version_intro"]) == {"answer_first", "system", "learner"}
    items = texts["questionnaire"]["items"]  # the paper's perceived-control statements (SPEC §9)
    assert [(item["id"], item["reversed"]) for item in items] == [
        (f"imi_pc_{i}", i in {2, 3, 4, 5, 7}) for i in range(1, 8)
    ]
    assert [item["text"] for item in items] == [
        "I believe I had some choice about using the tutor’s help.",
        "I felt like it was not my own choice to use the tutor this way.",
        "I didn’t really have a choice about how I used the tutor.",
        "I felt like I had to use the tutor this way.",
        "I used the tutor this way because I had no choice.",
        "I used the tutor this way because I wanted to.",
        "I used the tutor this way because I had to.",
    ]
    assert texts["tutor"]["title"] == "Tutor"
    assert texts["consent"]["button"] == "I agree and continue"
    assert texts["guide"]["button"] == "Start timed tutorial"
    assert texts["done"] == "Please tell the experimenter you’ve finished. Thank you for taking part."


def test_validator_checks_the_texts(tmp_path):
    real = run_validator()
    assert "OK       texts.json" in real.stdout
    assert "texts.json consent: Data handling filled in" in real.stdout  # consent and debrief await the instructor


    texts = load_texts()
    del texts["break"]
    path = tmp_path / "texts.json"
    path.write_text(json.dumps(texts), encoding="utf-8")
    assert "missing sections: break" in run_validator("--texts", str(path)).stdout

    texts = load_texts()
    texts["consent"]["contacts"][0]["email"] = "not an email"
    path.write_text(json.dumps(texts), encoding="utf-8")
    assert "consent.contacts #1 (Heba Sleiman) needs a valid email" in run_validator("--texts", str(path)).stdout

    texts = load_texts()
    texts["background"]["ai_use_options"] = {"never": "Never", "sometimes": "Sometimes"}
    items = texts["questionnaire"]["items"]
    items[1]["id"] = "imi_pc_1"  # used twice
    items[2]["reversed"] = "yes"
    items.append({"id": "Bad id", "text": " ", "reversed": False})
    items.append({"text": "no id"})
    path.write_text(json.dumps(texts), encoding="utf-8")
    result = run_validator("--texts", str(path))
    assert result.returncode == 1
    assert "background.ai_use_options must have exactly the keys" in result.stdout
    assert "questionnaire.items #2: id 'imi_pc_1' is used twice" in result.stdout
    assert "questionnaire.items #3: reversed must be true" in result.stdout
    assert "questionnaire.items #8: id 'Bad id' must be lowercase letters" in result.stdout
    assert "questionnaire.items #8: text must not be empty" in result.stdout
    assert 'questionnaire.items #9 must have exactly the keys "id", "text" and "reversed"' in result.stdout

    texts["questionnaire"]["items"] = []
    path.write_text(json.dumps(texts), encoding="utf-8")
    assert "questionnaire.items must be a non-empty list" in run_validator("--texts", str(path)).stdout


def test_validator_requires_seven_items_and_a_percentage_label(tmp_path):
    texts = load_texts()
    texts["questionnaire"]["items"].pop()
    del texts["prediction"]["input_label"]
    path = tmp_path / "texts.json"
    path.write_text(json.dumps(texts), encoding="utf-8")
    out = run_validator("--texts", str(path)).stdout
    assert "questionnaire.items must contain all seven Perceived Choice statements" in out
    assert "prediction needs a non-empty text for: input_label" in out


def test_validator_checks_the_protection_texts(tmp_path):
    texts = load_texts()
    texts["protection"]["paste_blocked"] = " "
    del texts["protection"]["fullscreen_button"]
    path = tmp_path / "texts.json"
    path.write_text(json.dumps(texts), encoding="utf-8")
    out = run_validator("--texts", str(path)).stdout
    assert "protection needs a non-empty text for: paste_blocked, fullscreen_button" in out

    del texts["protection"]
    path.write_text(json.dumps(texts), encoding="utf-8")
    assert "missing sections: protection" in run_validator("--texts", str(path)).stdout


def test_validator_checks_the_interface_texts(tmp_path):
    texts = load_texts()
    texts["ui"]["confirm_submit"] = ""
    del texts["tutor"]["empty"]["learner"]
    texts["ui"]["confirm_many"] = "Some blanks are empty. Submit anyway?"  # no {n}
    texts["header"]["part"] = "Part {n}"  # no {total}
    del texts["header"]["steps"]["break"]
    path = tmp_path / "texts.json"
    path.write_text(json.dumps(texts), encoding="utf-8")
    result = run_validator("--texts", str(path))
    assert result.returncode == 1
    assert "ui needs a non-empty text for: confirm_submit" in result.stdout
    assert "tutor needs a non-empty text for: empty.learner" in result.stdout
    assert "ui.confirm_many must contain {n}" in result.stdout
    assert "header.part must contain {total}" in result.stdout
    assert "header.steps must have a non-empty name for exactly these steps" in result.stdout

    del texts["header"]
    path.write_text(json.dumps(texts), encoding="utf-8")
    assert "missing sections: header" in run_validator("--texts", str(path)).stdout


def test_validator_passes_on_the_real_content():
    result = run_validator()
    assert result.returncode == 0, result.stdout + result.stderr
    assert " 0 error(s)" in result.stdout
    assert "OK       sw_pre" in result.stdout
    assert "OK       tutorial" in result.stdout
    assert "still in draft" in result.stdout


def test_validator_catches_broken_problems(tmp_path, problems):
    wrong_reference = problems["sw_pre"].model_dump()
    wrong_reference["reference_blanks"][3] = "total"

    three_blanks = problems["tutorial"].model_dump()
    three_blanks["skeleton"] = three_blanks["skeleton"].replace("{{3}}", "values[i]")

    train_without_hints = problems["sw_pre"].model_dump()
    train_without_hints["id"] = "sw_train1"
    train_without_hints["role"] = "train"

    wrong_role = problems["sw_pre"].model_dump()
    wrong_role["id"] = "sw_post1"  # role is still "pre"

    typo_in_field = problems["tutorial"].model_dump()
    typo_in_field["statment"] = typo_in_field.pop("statement")

    path = tmp_path / "problems.json"
    path.write_text(
        json.dumps([wrong_reference, three_blanks, train_without_hints, wrong_role, typo_in_field]), encoding="utf-8"
    )
    result = run_validator("--file", str(path))

    assert result.returncode == 1
    out = result.stdout
    assert "sw_pre: reference solution fails a test" in out
    # The incorrect aggregation leaves three observable steps.
    assert "sw_pre: scoring the reference blanks gives 75, expected 100" in out
    assert "tutorial: skeleton must contain {{0}}..{{3}} exactly once each" in out
    assert "sw_train1: could not validate reference execution" in out
    assert 'sw_train1: train problems need 4 non-empty hints' in out
    assert "sw_post1: id 'sw_post1' needs subtopic='sliding_window' and role='post'" in out
    assert "schema: statment" in out


def test_validator_requires_every_study_problem(tmp_path, problems):
    path = tmp_path / "problems.json"
    path.write_text(json.dumps([problems["tutorial"].model_dump()]), encoding="utf-8")
    result = run_validator("--file", str(path))
    assert result.returncode == 1
    assert "15 study problem(s) missing" in result.stdout


def test_validator_checks_the_example_display(tmp_path, problems):
    wrong_result = problems["tp_pre"].model_dump()
    wrong_result["example_display"]["result"] = "(8, 5)"
    wrong_call = problems["ps_pre"].model_dump()
    wrong_call["example_display"]["call"] = "range_sales([4, 2, 6, 1, 3], [(0, 2)])"
    not_python = problems["tp_train1"].model_dump()
    not_python["example_display"]["result"] = "ten and fourteen"

    path = tmp_path / "problems.json"
    path.write_text(json.dumps([wrong_result, wrong_call, not_python]), encoding="utf-8")
    out = run_validator("--file", str(path)).stdout
    assert "tp_pre: example_display.result shows (8, 5), but example.expected is [5, 8]" in out
    assert "ps_pre: example_display.call shows" in out
    assert "tp_train1: example_display is not valid Python values" in out


def test_validator_rejects_repeated_and_public_hidden_inputs(tmp_path, problems):
    items = [problem.model_dump() for problem in problems.values()]
    exercise = next(item for item in items if item["id"] == "sw_pre")
    exercise["tests"][0] = exercise["example"]
    exercise["tests"][1] = exercise["tests"][2]
    path = tmp_path / "problems.json"
    path.write_text(json.dumps(items), encoding="utf-8")
    result = run_validator("--file", str(path))
    assert result.returncode == 1
    assert "sw_pre: hidden tests must use inputs different from the public example" in result.stdout
    assert "sw_pre: hidden tests contain duplicate inputs" in result.stdout
