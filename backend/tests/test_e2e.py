"""End-to-end test (SPEC §14, Milestone 6): one complete participant session in a real browser.

It starts the real server with a built frontend, creates the session on the experimenter
page, clicks through all 30 steps as the participant, then downloads the exports.
On the way it tries the protection (SPEC §4.1): a right-click, PrintScreen and full screen in the tutorial, and
leaving the window and pasting in a post-test problem.

Needs (the test is SKIPPED otherwise):
  - Playwright for Python (in requirements.txt);
  - a built frontend: `make build` (or `cd frontend; npm run build`). Rebuild after changing the frontend!
  - Microsoft Edge (default on Windows) or Google Chrome (default elsewhere). Choose with
    E2E_BROWSER_CHANNEL=msedge|chrome, or E2E_BROWSER_CHANNEL= (empty) for Playwright's own Chromium
    after `python -m playwright install chromium`.

Only this test: pytest -m e2e        Everything else: pytest -m "not e2e"
Set E2E_SCREENSHOT_DIR=<folder> to save screenshots.
Set E2E_FULL_DURATION=1 for a full-duration technical rehearsal, including four natural timeouts.
Set E2E_GRADING_OUTAGE=1 to fail the first pre-test grading call once.
Set E2E_EXPORT_DIR=<folder> to save the six authenticated exports from the disposable session.
"""

import csv
import io
import json
import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

from backend import config
from backend.config import ROOT
from backend.content import load_problems, load_texts
from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS
from backend.plan import build_plan
from backend.scoring import SCORER_VERSION
from backend.tests.api_helpers import VALID_ANSWERS

playwright_api = pytest.importorskip("playwright.sync_api")
expect = playwright_api.expect

pytestmark = pytest.mark.e2e

GRADING_OUTAGE = os.environ.get("E2E_GRADING_OUTAGE") == "1"
FULL_DURATION = os.environ.get("E2E_FULL_DURATION") == "1"
TIME_SCALE = 1.0 if FULL_DURATION else 0.1
PIN = "e2e-pin"
WAIT_MS = 200_000 if FULL_DURATION else 20_000
INDEX_HTML = ROOT / "frontend" / "dist" / "index.html"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def server(tmp_path):
    """The real app in its own process, with a fresh database."""
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run `make build` first")
    port = free_port()
    env = {
        **os.environ,
        "DB_PATH": str(tmp_path / "e2e.db"),
        "TIME_SCALE": str(TIME_SCALE),
        "ADMIN_PIN": PIN,
        "CODE_RUNNER": os.environ.get("E2E_CODE_RUNNER", "local"),
        "ALLOW_REMOTE_ADMIN": "false",
    }
    env.pop("LLM_API_KEY", None)
    command = [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port)]
    if GRADING_OUTAGE:
        command = [sys.executable, "-c", """
import sys
import uvicorn
from backend import sessions
from backend.main import app
from backend.runner import RunnerUnavailable

score = sessions.score_answers
failed = False

def fail_once(problem, answers):
    global failed
    if problem.id == "tp_pre" and not failed:
        failed = True
        raise RunnerUnavailable("Synthetic grading outage")
    return score(problem, answers)

sessions.score_answers = fail_once
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]))
""", str(port)]
    process = subprocess.Popen(command, cwd=ROOT, env=env)
    base_url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                httpx.get(f"{base_url}/api/health")
                break
            except httpx.TransportError:
                time.sleep(0.1)
        yield base_url
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def browser():
    default_channel = "msedge" if sys.platform == "win32" else "chrome"
    channel = os.environ.get("E2E_BROWSER_CHANNEL", default_channel) or None
    with playwright_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel=channel, headless=True)
        except Exception as exc:  # the browser is not installed
            pytest.skip(f"cannot start the browser (channel={channel}): {exc}")
        yield browser
        browser.close()


def read_csv(context, url) -> tuple[str, list[dict]]:
    response = context.request.get(url)
    assert response.ok, response.status
    return response.text(), list(csv.DictReader(io.StringIO(response.text())))


@pytest.fixture
def polish_pilot(server, browser):
    with httpx.Client(base_url=server, timeout=30) as api, browser.new_context(
        viewport={"width": 1280, "height": 720}
    ) as context:
        api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
        page = context.new_page()

        def create_at(step):
            session = api.post("/api/admin/sessions", json={
                "is_pilot": True, "order_letter": "C", "rotation": 1,
            }).raise_for_status().json()
            for index in range(step):
                api.post(f"/api/admin/sessions/{session['code']}/skip",
                         json={"step_index": index}).raise_for_status()
            return f"{server}{session['url']}"

        yield api, page, create_at


def polish_screenshot(page, name):
    directory = os.environ.get("E2E_SCREENSHOT_DIR")
    if directory:
        page.screenshot(path=os.path.join(directory, f"polish_{name}.png"))


def test_polish_run_keeps_the_focused_wrapped_blank_visible(polish_pilot):
    _, page, create_at = polish_pilot
    page.goto(create_at(6))
    expect(page.get_by_role("heading", name="Busy windows", exact=True)).to_be_visible()
    page.get_by_role("button", name=load_texts()["protection"]["fullscreen_button"]).click()
    page.wait_for_function("document.fullscreenElement !== null")
    assert page.evaluate("[innerWidth, innerHeight]") == [1280, 720]
    answers = load_problems()["sw_train2"].reference_blanks
    for i, answer in enumerate(answers[:3], 1):
        page.get_by_role("textbox", name=f"Blank {i}", exact=True).fill(answer)
    last = page.get_by_role("textbox", name="Blank 4", exact=True)
    last.fill("window >= minimum and (window >= minimum or window < minimum) and window == window and minimum == minimum")
    expect(page.get_by_text("Draft saved to server", exact=True)).to_be_visible()
    last.evaluate("""field => {
        const editor = field.closest(".code");
        editor.scrollTop += field.getBoundingClientRect().bottom - editor.getBoundingClientRect().bottom + 7;
    }""")
    assert last.evaluate("field => field.clientHeight > 30 && field.scrollHeight === field.clientHeight")
    before = page.locator(".code").evaluate("frame => frame.clientHeight")
    expect(last).to_be_focused()
    expect(last).to_be_in_viewport(ratio=1)
    polish_screenshot(page, "wrapped_before_run")

    page.keyboard.press("Control+Enter")
    expect(page.locator(".run-output pre")).to_have_text("Returned: 2")
    assert page.locator(".code").evaluate("frame => frame.clientHeight") < before
    expect(last).to_be_focused()
    expect(last).to_be_in_viewport(ratio=1)
    expect(page.locator(".run-output pre")).to_be_in_viewport()
    polish_screenshot(page, "wrapped_after_run")
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_role("textbox", name="Blank 3", exact=True)).to_be_focused()
    page.keyboard.press("Tab")
    expect(last).to_be_focused()


def test_polish_run_marks_earlier_errors_and_outputs_outdated(polish_pilot):
    _, page, create_at = polish_pilot
    page.goto(create_at(2))
    requests = []
    page.on("request", lambda request: requests.append(request.post_data_json) if request.url.endswith("/run") else None)
    for i, answer in enumerate(load_problems()["tutorial"].reference_blanks, 1):
        page.get_by_role("textbox", name=f"Blank {i}", exact=True).fill(answer)
    last = page.get_by_role("textbox", name="Blank 4", exact=True)
    outdated = page.get_by_text("Outdated result", exact=True)
    output = page.locator(".run-output pre")
    last.fill("values[i] / 0")
    last.press("Control+Enter")
    expect(output).to_contain_text("ZeroDivisionError")
    expect(outdated).to_have_count(0)
    last.fill("values[i]")
    expect(outdated).to_be_visible()
    expect(output).to_contain_text("ZeroDivisionError")
    assert len(requests) == 1
    polish_screenshot(page, "outdated_error")

    last.press("Meta+Enter")
    expect(output).to_have_text("Returned: 9")
    expect(outdated).to_have_count(0)
    last.fill("0")
    expect(outdated).to_be_visible()
    expect(output).to_have_text("Returned: 9")
    assert len(requests) == 2
    polish_screenshot(page, "outdated_output")
    last.press("Control+Enter")
    expect(output).to_have_text("Returned: 0")
    expect(outdated).to_have_count(0)
    assert [request["answers"][-1] for request in requests] == ["values[i] / 0", "values[i]", "0"]


def test_polish_keep_working_returns_keyboard_focus_to_submit(polish_pilot):
    api, page, create_at = polish_pilot
    page.goto(create_at(3))
    first = page.get_by_role("textbox", name="Blank 1", exact=True)
    first.fill("window = sum(visits[:k])")
    submit_action = page.get_by_role("button", name="Submit & review tutor instructions", exact=True)
    submit_action.press("Enter")
    prompt = page.get_by_role("alertdialog")
    expect(prompt).to_be_visible()
    keep_working = prompt.get_by_role("button", name=load_texts()["ui"]["confirm_cancel"], exact=True)
    expect(keep_working).to_be_focused()
    page.keyboard.press("Enter")
    expect(prompt).to_have_count(0)
    expect(submit_action).to_be_focused()
    expect(first).to_have_value("window = sum(visits[:k])")
    polish_screenshot(page, "keep_working_focus")
    dump = api.get("/api/admin/export/dump.json").raise_for_status().json()
    assert not dump["attempts"]
    assert not any(event["type"] == "problem_submission_pending" for event in dump["events"])


def test_polish_debrief_draft_survives_refresh_and_clears_after_save(polish_pilot):
    api, page, create_at = polish_pilot
    first, second = create_at(25), create_at(25)  # the debrief (27 steps since 16 Dec 2026)
    page.goto(first)
    comment = page.get_by_label(load_texts()["debrief"]["comment_label"])
    draft = "Optional debrief draft.\nSecond line."
    comment.fill(draft)
    page.reload()
    expect(comment).to_have_value(draft)
    comment.scroll_into_view_if_needed()
    polish_screenshot(page, "debrief_after_refresh")
    page.goto(second)
    expect(comment).to_have_value("")
    page.goto(first)
    expect(comment).to_have_value(draft)
    assert not api.get("/api/admin/export/dump.json").raise_for_status().json()["step_responses"]

    finish = page.get_by_role("button", name="Save & finish session", exact=True)
    with page.expect_response(lambda response: response.url.endswith("/submit") and response.ok):
        finish.click()
    expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
    page.wait_for_function("draft => !Object.values(sessionStorage).some(value => value.includes(draft))", arg=draft.splitlines()[0])
    page.reload()
    expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
    assert [row["data"] for row in api.get("/api/admin/export/dump.json").raise_for_status().json()["step_responses"]] == [
        {"comment": draft},
    ]


def test_browser_back_reload_and_bookmarks_follow_the_server(server, browser):
    texts = load_texts()
    problems = load_problems()
    with httpx.Client(base_url=server, timeout=30) as api:
        assert api.post("/api/admin/login", json={"pin": PIN}).is_success
        created = api.post("/api/admin/sessions", json={"is_pilot": True, "order_letter": "E", "rotation": 0})
        assert created.is_success, created.text
        token = created.json()["participant_url"].split("/")[-1]
        start = f"{server}/s/{token}"
        endpoint = f"/api/session/{token}"
        context = browser.new_context()
        page = context.new_page()

        def state():
            response = api.get(f"{endpoint}/state")
            assert response.is_success, response.text
            return response.json()

        def submit(index, **body):
            return api.post(f"{endpoint}/submit", json={"step_index": index, **body})

        assert submit(0, data=VALID_ANSWERS["consent"]).is_success
        guide_bookmark = f"{start}?view=guide"
        page.goto(guide_bookmark)
        expect(page.get_by_role("heading", name=texts["background"]["title"])).to_be_visible()
        background = texts["background"]
        years = page.get_by_label(background["years_label"])
        years.fill("3")
        page.get_by_role("radio", name="3", exact=True).check()
        for key, name in background["techniques"].items():
            option = VALID_ANSWERS["background"][f"know_{key}"]
            page.get_by_role("radio", name=f"{name}: {background['familiarity_options'][option]}").check()
        weekly = page.get_by_role("radio", name=background["ai_use_options"]["weekly"], exact=True)
        weekly.check()
        page.get_by_role("button", name="Review session guide", exact=True).click()
        expect(page.get_by_role("heading", name=texts["guide"]["title"])).to_be_visible()
        page.reload()
        expect(years).to_have_value("3")
        expect(weekly).to_be_checked()
        assert submit(1, data=VALID_ANSWERS["background"]).is_success
        tutorial_bookmark = f"{start}?step=2"
        page.goto(tutorial_bookmark)
        tutorial = page.get_by_role("heading", name=problems["tutorial"].title, exact=True)
        expect(tutorial).to_be_visible()
        before = state()["remaining_ms"]
        page.go_back()
        expect(tutorial).to_be_visible()
        after = state()["remaining_ms"]
        assert 0 < after < before
        page.reload()
        expect(tutorial).to_be_visible()
        assert 0 < state()["remaining_ms"] <= after

        page.goto("about:blank")
        answers = problems["tutorial"].reference_blanks
        assert submit(2, answers=answers).is_success
        page.go_back()
        expect(page.get_by_role("heading", name=problems["tp_pre"].title, exact=True)).to_be_visible()
        expect(tutorial).to_have_count(0)
        retry = submit(2, answers=["", "", "", ""])
        assert retry.is_success and retry.json()["step"]["index"] == 3

        # Move the disposable pilot to practice, then leave a real help request behind.
        skip = "/api/admin/sessions/P01/skip"
        for index in (3, 4):
            assert api.post(skip, json={"step_index": index}).is_success
        practice_bookmark = f"{start}?step=5"
        page.goto(practice_bookmark)
        another_hint = page.get_by_role("button", name=texts["tutor"]["level_labels"]["1"], exact=True)
        expect(another_hint).to_be_enabled()
        # A request from a second tab makes the first tab's tutor state stale.
        other_context = browser.new_context()
        other_tab = other_context.new_page()
        other_tab.goto(practice_bookmark)
        expect(other_tab.get_by_role("button", name=texts["tutor"]["level_labels"]["4"], exact=True)).to_be_enabled()
        response = other_tab.request.post(f"{server}{endpoint}/help", data={"step_index": 5, "level": 4})
        assert response.ok
        other_context.close()
        another_hint.click()
        if "learner" in config.HINT_COOLDOWN_CONDITIONS:  # equal pacing (decision R01, option b)
            # The other tab's request started the wait: this tab shows that hint and the timer.
            expect(page.locator(".hint")).to_have_count(1)
            expect(page.get_by_role("timer", name="Time until another hint is available")).to_be_visible()
            expect(another_hint).to_be_enabled(timeout=WAIT_MS)
            another_hint.click()
        # The stale tab ends with both levels, the other tab's and its own.
        expect(page.locator(".hint")).to_have_count(2)
        expect(page.get_by_role("timer", name="Time until another hint is available")).to_have_count(0)
        expect(page.locator(".tutor-error")).to_have_count(0)
        expect(page.locator(".tutor pre")).to_be_visible()
        page.goto("about:blank")
        page.go_back()
        expect(page.locator(".tutor pre")).to_be_visible()
        page.reload()
        expect(page.locator(".tutor pre")).to_be_visible()
        assert state()["step"]["index"] == 5
        assert [hint["level"] for hint in state()["tutor"]["revealed"]] == [1, 4]
        expect(page.locator(".tutor pre")).to_be_visible()
        assert api.post(skip, json={"step_index": 5}).is_success
        assert api.post(skip, json={"step_index": 6}).is_success
        page.goto(f"{start}?step=7")
        estimate = page.get_by_role("spinbutton", name=texts["prediction"]["input_label"])
        estimate.fill("37")
        assert submit(7, data={"predicted": 37}).is_success
        page.go_back()
        expect(page.get_by_role("heading", name=problems["tp_post1"].title, exact=True)).to_be_visible()
        expect(page.locator(".tutor")).to_have_count(0)
        expect(estimate).to_have_count(0)
        assert submit(7, data={"predicted": 99}).status_code == 409
        assert api.post(f"{endpoint}/help", json={"step_index": 5, "level": 4}).status_code == 409
        page.goto(practice_bookmark)
        expect(page.get_by_role("heading", name=problems["tp_post1"].title, exact=True)).to_be_visible()

        assert api.post(skip, json={"step_index": 8}).is_success  # the one post-test (16 Dec 2026)
        page.goto(f"{start}?step=9")
        questionnaire = page.get_by_role("heading", name=texts["questionnaire"]["title"])
        expect(questionnaire).to_be_visible()
        page.goto("about:blank")
        assert submit(9, data=VALID_ANSWERS["questionnaire"]).is_success
        page.go_back()
        expect(page.get_by_role("heading", name=problems["sw_pre"].title, exact=True)).to_be_visible()
        expect(questionnaire).to_have_count(0)
        assert submit(9, data=VALID_ANSWERS["questionnaire"]).status_code == 409
        page.reload()
        assert state()["step"]["index"] == 10

        dump = api.get("/api/admin/export/dump.json").json()
        assert [row["problem_id"] for row in dump["attempts"]] == ["tutorial"]
        assert dump["attempts"][0]["answers"] == answers
        assert sum(event["type"] == "help_requested" for event in dump["events"]) == 2  # level 4, then level 1
        responses = {row["step_index"]: row["data"] for row in dump["step_responses"]}
        assert responses == {
            0: VALID_ANSWERS["consent"], 1: VALID_ANSWERS["background"],
            7: {"predicted": 37}, 9: VALID_ANSWERS["questionnaire"],
        }
        context.close()


def test_full_session_in_a_real_browser(server, browser):
    texts = load_texts()
    ui = texts["ui"]
    tutor = texts["tutor"]
    protection = texts["protection"]
    problems = load_problems()
    screenshot_dir = os.environ.get("E2E_SCREENSHOT_DIR")
    rehearsal_start = time.monotonic()

    # --- 1. Experimenter: log in and create P01 (default assignment: order A, rotation 0) ---
    admin_context = browser.new_context()
    admin = admin_context.new_page()
    admin.goto(f"{server}/admin")
    admin.get_by_label("PIN").fill(PIN)
    admin.get_by_role("button", name="Log in").click()
    if FULL_DURATION:
        expect(admin.get_by_role("checkbox", name="Pilot session")).to_be_checked()
        expect(admin.get_by_text("Pilot mode: TIME_SCALE", exact=False)).to_have_count(0)
    else:
        expect(admin.get_by_text("Pilot mode: TIME_SCALE = 0.1")).to_be_visible()
    admin.get_by_role("button", name="Create session P01").click()
    participant_link = admin.locator(".created-session a")
    expect(participant_link).to_be_visible()
    expect(admin.get_by_text("paper-aligned-v1, pilot", exact=False)).to_be_visible()
    if screenshot_dir:
        admin.screenshot(path=os.path.join(screenshot_dir, "admin_start.png"), full_page=True)

    # --- 2. Participant: a separate browser window, without the admin cookie ---
    # The admin page shows the URL with this laptop's LAN address; this test server only listens on 127.0.0.1.
    participant_url = participant_link.get_attribute("href")
    assert participant_url.startswith("http://") and "/s/" in participant_url
    page = browser.new_context(permissions=["clipboard-read", "clipboard-write"]).new_page()
    page.goto(server + "/s/" + participant_url.split("/s/")[1])
    fullscreen_entered = False

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def heading(name):
        return page.get_by_role("heading", name=name, exact=True)

    def wait_for(locator):
        expect(locator).to_be_visible(timeout=WAIT_MS)

    def fill_blanks(answers):
        for i, answer in enumerate(answers):
            page.get_by_label(f"Blank {i + 1}").fill(answer)

    def answer_quiz(problem, answers):
        """Quiz problems (16 Dec 2026): answers are option indexes ("0".."3"); "" leaves a question unanswered."""
        for i, answer in enumerate(answers):
            if answer:
                option = problem.questions[i].options[int(answer)]
                page.locator(".quiz-question").nth(i).get_by_role("radio", name=option, exact=True).check()

    def fill(problem, answers):
        if problem.is_quiz:
            answer_quiz(problem, answers)
        else:
            fill_blanks(answers)

    def snap(step):
        if screenshot_dir:
            page.screenshot(path=os.path.join(screenshot_dir, f"{step['index']:02d}_{step['type']}.png"), full_page=True, animations="disabled")

    for step in build_plan(blocks_for("A", 0), TIME_SCALE):
        kind = step["type"]
        problem = problems[step["problem_id"]] if step["problem_id"] else None
        if problem:
            wait_for(heading(problem.title))

        if kind == "consent":
            wait_for(heading(texts["consent"]["title"]))
            expect(page.get_by_text("Withdrawal reference", exact=False)).to_be_visible()
            snap(step)
            button(texts["consent"]["button"]).click()  # also asks for full screen (the browser may refuse)
            wait_for(heading(texts["background"]["title"]))
            fullscreen_entered = page.evaluate("document.fullscreenElement !== null")

        elif kind == "background":
            background = texts["background"]
            wait_for(heading(background["title"]))
            button("Review session guide").click()  # nothing answered yet: warning
            wait_for(page.get_by_text(ui["answer_all"]))
            page.get_by_label(background["years_label"]).fill("2,5")  # decimal comma (French keyboard)
            page.get_by_role("radio", name="3", exact=True).check()
            for name in background["techniques"].values():
                page.get_by_role("radio", name=f"{name}: {background['familiarity_options']['heard']}").check()
            page.get_by_role("radio", name=background["ai_use_options"]["weekly"], exact=True).check()
            snap(step)
            button("Back to study information").click()
            wait_for(heading(texts["consent"]["title"]))
            expect(button(texts["consent"]["button"])).to_have_count(0)
            button("Back to background").click()
            expect(page.get_by_label(background["years_label"])).to_have_value("2,5")
            button("Review session guide").click()

            wait_for(heading(texts["guide"]["title"]))
            expect(page.get_by_role("timer")).to_have_count(0)
            expect(page.locator(".code")).to_have_count(0)
            if screenshot_dir:
                page.screenshot(path=os.path.join(screenshot_dir, "01_guide.png"), full_page=True)
            button("Back to background").click()
            expect(page.get_by_label(background["years_label"])).to_have_value("2,5")
            button("Review session guide").click()
            wait_for(heading(texts["guide"]["title"]))
            button(texts["guide"]["button"]).click()

        elif kind == "tutorial":
            expect(page.get_by_role("timer")).to_be_visible()  # the countdown is in the header (SPEC §3.2)
            help_control = page.get_by_text("Session help", exact=True)
            expect(help_control).to_have_count(1)
            help_control.click()
            expect(page.get_by_text("The timer keeps running while this is open.")).to_be_visible()
            expect(page.get_by_role("timer")).to_be_visible()
            help_control.click()
            fill_blanks(problem.reference_blanks)
            first = page.get_by_label("Blank 1")
            first.focus()
            first.press("Tab")
            expect(page.get_by_label("Blank 2")).to_be_focused()
            last = page.get_by_label("Blank 4")
            last.fill("values[i] / 0")
            last.press("Control+Enter")
            expect(page.locator(".run-output .error")).to_contain_text("ZeroDivisionError")
            last.fill("0")
            last.press("Control+Enter")
            expect(page.locator(".run-output pre")).to_have_text("Returned: 0")
            long_expression = "values[i]" + " + 0" * 75
            last.fill(long_expression)
            page.set_viewport_size({"width": 683, "height": 384})
            assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
            expect(last).to_have_value(long_expression)
            page.set_viewport_size({"width": 1366, "height": 768})
            fill_blanks(["values[0]", "values", "i > best", "i"])
            last.press("Control+Enter")  # the keyboard shortcut for Run
            expect(page.locator(".run-output pre")).to_have_text("Returned: 9")
            expect(page.locator(".run-output pre")).to_be_in_viewport()
            snap(step)
            # Protection (SPEC §4.1): the statement cannot be selected, and a right-click does nothing (logged).
            statement = page.locator(".statement")
            expect(statement).to_contain_text("Return the largest number in the list.")
            assert statement.evaluate("element => getComputedStyle(element).userSelect") == "none"
            statement.click(button="right")
            assert "P01" in page.locator(".watermark").get_attribute("style")  # the participant code, tiled
            fullscreen_banner = page.get_by_text(protection["fullscreen_banner"])
            if fullscreen_entered:  # leaving full screen shows the banner (and logs fullscreen_exit); its button returns
                expect(fullscreen_banner).to_have_count(0)
                page.evaluate("document.exitFullscreen()")
                expect(fullscreen_banner).to_be_visible()
                button(protection["fullscreen_button"]).click()
                expect(fullscreen_banner).to_have_count(0)
                page.evaluate("document.exitFullscreen()")  # the rest of the session shows the banner: never a blocker
            expect(fullscreen_banner).to_be_visible()
            # PrintScreen hides the screen for 2 seconds (last: the cover would catch the clicks above).
            page.keyboard.press("PrintScreen")
            expect(page.locator(".cover", has_text=protection["screenshot"])).to_be_visible()
            # No Submit: the 12-second timer submits automatically (reason "timeout"), and a toast says so.
            wait_for(page.get_by_text(ui["timeout_submitted"]))

        elif kind == "pre_test":
            expect(page.get_by_text(ui["no_help"])).to_be_visible()
            expect(page.get_by_role("timer")).to_be_visible()
            expect(page.locator(".tutor")).to_have_count(0)
            snap(step)
            pre_answers = problem.reference_blanks
            if problem.is_quiz:  # prefix sums: four multiple-choice questions, no code or Run button
                expect(page.locator(".quiz-question")).to_have_count(4)
                expect(page.locator(".code")).to_have_count(0)
                expect(button(ui["run_button"])).to_have_count(0)
            if FULL_DURATION and step["block_index"] == 1:
                pre_answers = pre_answers[:1] + ["", "", ""]
            fill(problem, pre_answers)
            if step["block_index"] == 1:
                page.reload()
                wait_for(heading(problem.title))
                expect(page.get_by_label("Blank 1")).to_have_value(problem.reference_blanks[0])
            if FULL_DURATION and step["block_index"] == 1:
                wait_for(page.get_by_text(ui["timeout_submitted"]))
            else:
                button("Submit & review tutor instructions").click()
                if GRADING_OUTAGE and problem.id == "tp_pre":
                    expect(page.get_by_role("status").filter(has_text="Grading is temporarily unavailable")).to_be_visible()
                    expect(page.get_by_label("Blank 1")).to_be_disabled()

        elif kind == "version_intro":
            wait_for(page.get_by_text(texts["version_intro"][step["version"]]))
            expect(page.get_by_text("Session help", exact=True)).to_have_count(1)
            part = texts["header"]["part"].replace("{n}", str(step["block_index"])).replace("{total}", "3")
            expect(page.locator(".site-header-part")).to_have_text(part)  # "Part 1 of 3"
            instructions = page.get_by_text("Review workspace instructions", exact=True)
            instructions.click()
            expect(heading(texts["guide"]["sections"][2]["heading"])).to_be_visible()
            expect(page.get_by_role("timer")).to_have_count(0)
            expect(page.locator(".code")).to_have_count(0)
            instructions.click()
            snap(step)
            button("Start timed practice 1").click()

        elif kind == "training":
            first_problem = problem.id.endswith("train1")
            hints = page.locator(".hint")
            expect(page.get_by_role("complementary", name=tutor["title"])).to_be_visible()
            expect(hints).to_have_count(0)
            if step["version"] == "answer_first" and first_problem:
                button("Show full solution").click()
                expect(hints).to_have_count(1)
                expect(hints.locator("pre")).to_contain_text(problem.reference_blanks[0])
                expect(button("Show full solution")).to_be_disabled()
            elif step["version"] == "system" and first_problem:
                next_hint = button("Show next hint")
                cooldown = page.get_by_role("timer", name="Time until another hint is available")
                expect(next_hint).to_be_enabled()
                waits = "system" in config.HINT_COOLDOWN_CONDITIONS  # decision R01
                for level in range(1, 5):
                    next_hint.click()
                    expect(hints).to_have_count(level)
                    if level < 4 and not waits:
                        expect(cooldown).to_have_count(0)
                        expect(next_hint).to_be_enabled()
                    elif level < 4:
                        expect(cooldown).to_be_visible()
                        expect(next_hint).to_be_disabled()
                        expect(page.get_by_label("Blank 1")).to_be_editable()
                        if screenshot_dir and level == 1:
                            page.screenshot(path=os.path.join(screenshot_dir, "system_hint_cooldown.png"))
                        expect(next_hint).to_be_enabled(timeout=WAIT_MS)
                        expect(hints).to_have_count(level)
                expect(next_hint).to_be_disabled()
            elif step["version"] == "learner" and first_problem:
                button(tutor["level_labels"]["3"]).click()
                wait_for(page.locator(".hint h3", has_text=tutor["level_labels"]["3"]))
                expect(hints).to_have_count(1)
                another_hint = button(tutor["level_labels"]["1"])
                learner_timer = page.get_by_role("timer", name="Time until another hint is available")
                if "learner" in config.HINT_COOLDOWN_CONDITIONS:  # equal pacing (decision R01, option b)
                    expect(learner_timer).to_be_visible()
                    expect(another_hint).to_be_disabled()
                    expect(another_hint).to_be_enabled(timeout=WAIT_MS)
                else:
                    expect(another_hint).to_be_enabled()  # any level at any time: no wait in this version
                    expect(learner_timer).to_have_count(0)
                if screenshot_dir:
                    page.screenshot(path=os.path.join(screenshot_dir, "learner_no_wait.png"))
                another_hint.click()
                expect(hints).to_have_count(2)
            expect(page.locator(".extension-offer")).to_have_count(0)  # the extra minute is offered only at the end
            training_answers = problem.reference_blanks
            if problem.id == "tp_train2":
                training_answers = [*training_answers[:1], "word.__getitem__(left) != word.__getitem__(right)",
                                    *training_answers[2:]]
            fill_blanks(training_answers)
            snap(step)
            if FULL_DURATION and problem.id == "sw_train2":
                wait_for(page.get_by_text(ui["timeout_submitted"]))
            else:
                button("Submit & start practice 2" if problem.id.endswith("1") else "Submit & go to prediction").click()

        elif kind == "post_test":
            answers = list(problem.reference_blanks)
            if step["block_index"] == 3:
                answers[3] = ""  # one quiz question left unanswered: 75 points, so not solved
            if problem.id.endswith("post1") and step["block_index"] == 1:  # protection (SPEC §4.1)
                # Leaving the window hides the screen until the participant is back AND clicks.
                cover = page.locator(".cover", has_text=protection["window_inactive"])
                page.evaluate("window.dispatchEvent(new Event('blur'))")
                expect(cover).to_be_visible()
                if screenshot_dir:
                    page.screenshot(path=os.path.join(screenshot_dir, f"{step['index']:02d}_post_test_window_left.png"))
                page.wait_for_timeout(300)
                page.evaluate("window.dispatchEvent(new Event('focus'))")
                expect(cover).to_be_visible()
                button(ui["continue_button"]).click()
                expect(cover).to_have_count(0)
                # Pasting in a blank does nothing: participants type their answers.
                page.evaluate("navigator.clipboard.writeText('copied text')")
                page.get_by_label("Blank 1").focus()
                page.keyboard.press("Meta+V" if sys.platform == "darwin" else "Control+V")
                expect(page.get_by_text(protection["paste_blocked"])).to_be_visible()
                expect(page.get_by_label("Blank 1")).to_have_value("")
            fill(problem, answers)
            snap(step)
            if FULL_DURATION and problem.id == "ps_post1":
                wait_for(page.get_by_text(ui["timeout_submitted"]))
            else:
                button("Submit & open questionnaire").click()
            if "" in answers and not (FULL_DURATION and problem.id == "ps_post1"):
                # An unanswered question: Submit asks first (error prevention), in the page, not a pop-up.
                wait_for(page.get_by_role("alertdialog", name=ui["quiz_confirm_one"] if problem.is_quiz else ui["confirm_one"]))
                if screenshot_dir:
                    page.screenshot(path=os.path.join(screenshot_dir, f"{step['index']:02d}_post_test_confirm.png"))
                button("Submit & open questionnaire").click()

        elif kind == "prediction":
            wait_for(page.get_by_text(texts["prediction"]["question"]))
            expect(button("Review prediction")).to_be_disabled()  # nothing is pre-selected
            estimate = page.get_by_role("spinbutton", name=texts["prediction"]["input_label"])
            expect(estimate).to_have_value("")
            estimate.fill("101")
            expect(button("Review prediction")).to_be_disabled()
            if step["block_index"] == 1:
                estimate.fill("0")
                expect(button("Review prediction")).to_be_enabled()
            estimate.fill("90")
            expect(button("Review prediction")).to_be_enabled()
            snap(step)
            button("Review prediction").click()
            wait_for(heading("Review your prediction"))
            expect(page.get_by_text("90%", exact=True)).to_be_visible()
            button("Back to prediction").click()
            expect(estimate).to_have_value("90")
            if step["block_index"] == 1:
                page.reload()
                expect(estimate).to_have_value("90")
            estimate.fill("89")
            button("Review prediction").click()
            expect(page.get_by_text("89%", exact=True)).to_be_visible()
            button("Back to prediction").click()
            estimate.fill("90")
            button("Review prediction").click()
            button("Save prediction & start post-test").click()

        elif kind == "questionnaire":
            questionnaire = texts["questionnaire"]
            wait_for(heading(questionnaire["title"]))
            button("Review responses").click()  # nothing answered yet: warning
            wait_for(page.get_by_text(ui["answer_all"]))
            statements = [item["text"] for item in questionnaire["items"]] + [questionnaire["manip_check"]["question"]]
            values = [6, 7, 5, 4, 3, 7, 2, 4] if FULL_DURATION else [4] * 8
            for statement, value in zip(statements, values):
                page.get_by_role("radio", name=f"{statement}: {value}", exact=True).check()
            snap(step)
            button("Review responses").click()
            wait_for(heading("Review your questionnaire"))
            button("Back to questionnaire").click()
            if step["block_index"] == 1:
                page.reload()
            for statement, value in zip(statements, values):
                expect(page.get_by_role("radio", name=f"{statement}: {value}", exact=True)).to_be_checked()
            button("Review responses").click()
            button({1: "Continue", 2: "Save & take a break", 3: "Save & open debrief"}[step["block_index"]]).click()
            if step["block_index"] == 1:
                wait_for(heading(texts["part_transition"]["title"]))
                snap(step)
                button(texts["part_transition"]["button"]).click()

        elif kind == "break":
            wait_for(heading(texts["break"]["title"]))
            expect(page.get_by_role("timer")).to_be_visible()
            snap(step)
            button("Start Part 3").click()

        elif kind == "debrief":
            wait_for(heading(texts["debrief"]["title"]))
            page.get_by_label(texts["debrief"]["comment_label"]).fill("Automatic end-to-end test.")
            snap(step)
            button("Save & finish session").click()

        elif kind == "done":
            wait_for(page.get_by_text(texts["done"]))
            record = admin_context.request.get(f"{server}/api/admin/sessions/P01").json()
            code = page.get_by_label("Participant code", exact=True)
            reference = page.get_by_label("Withdrawal reference", exact=True)
            for label, field, value in (("participant code", code, record["code"]),
                                         ("withdrawal reference", reference, record["session_key"])):
                expect(field).to_have_value(value)
                button(f"Copy {label}").click()
                assert page.evaluate("navigator.clipboard.readText()") == value
            page.reload()
            expect(code).to_have_value(record["code"])
            expect(reference).to_have_value(record["session_key"])
            assert PIN not in page.locator("main").inner_text()
            assert participant_url.split("/s/")[1] not in page.locator("main").inner_text()
            snap(step)

    # --- 3. Experimenter: inspect the completed session and raw exports ---
    admin.reload()
    sessions_table = admin.locator(".admin-table.clickable")
    expect(sessions_table.get_by_text("pilot", exact=True)).to_be_visible()
    expect(sessions_table.get_by_text("left the window 1× (")).to_be_visible()  # protection counters
    expect(sessions_table.get_by_text("paste blocked 1×")).to_be_visible()
    if screenshot_dir:
        admin.screenshot(path=os.path.join(screenshot_dir, "admin_end.png"), full_page=True)

    text, blocks = read_csv(admin_context, f"{server}/api/admin/export/blocks.csv")
    assert text.splitlines()[0].split(",") == BLOCK_COLUMNS
    assert [(row["block_index"], row["version"], row["subtopic"]) for row in blocks] == [
        ("1", "answer_first", "two_pointers"),
        ("2", "system", "sliding_window"),
        ("3", "learner", "prefix_sums"),
    ]
    assert [float(row["post_score"]) for row in blocks] == [100.0, 100.0, 75.0]  # one post-test per block
    assert [int(row["predicted"]) for row in blocks] == [90, 90, 90]
    assert [int(row["manip_check"]) for row in blocks] == [4, 4, 4]
    # Protection (SPEC §4.1): block 1's post-test had one absence and one blocked paste; the tutorial's PrintScreen
    # and full-screen exit are not in a block (they are in events.csv).
    assert (blocks[0]["focus_lost_count_post"], blocks[0]["paste_blocked_count"]) == ("1", "1")
    assert 0.2 <= float(blocks[0]["time_away_s_post"]) < 5
    assert all(row["focus_lost_count_train"] == "0" and row["time_away_s_train"] == "0.0" for row in blocks)
    assert all(row["screenshot_key_count"] == "0" and row["fullscreen_exit_count"] == "0" for row in blocks)
    assert [(row["focus_lost_count_post"], row["paste_blocked_count"]) for row in blocks[1:]] == [("0", "0"), ("0", "0")]

    _, events = read_csv(admin_context, f"{server}/api/admin/export/events.csv")
    types = {e["type"] for e in events}
    assert types.isdisjoint({"llm_message", "hint_locked", "hint_unlocked", "help_request_blocked"})
    help_events = [e for e in events if e["type"] == "help_requested"]
    helps = [json.loads(e["payload"]) for e in help_events]
    assert [(h["mode"], h["level_shown"]) for h in helps] == [
        ("answer_first", 4), *[("system", i) for i in range(1, 5)], ("learner", 3), ("learner", 1)
    ]
    assert [int(block["help_requests"]) for block in blocks] == [1, 4, 2]
    for before, after in zip(help_events, help_events[1:]):
        mode = json.loads(before["payload"])["mode"]
        if before["step_index"] == after["step_index"] and mode in config.HINT_COOLDOWN_CONDITIONS:
            assert int(after["ts_server"]) - int(before["ts_server"]) >= round(config.HINT_COOLDOWN_SECONDS * 1000 * TIME_SCALE)
    questionnaires = [json.loads(e["payload"]) for e in events if e["type"] == "questionnaire_submitted"]
    raw_imi = [6, 7, 5, 4, 3, 7, 2] if FULL_DURATION else [4] * 7
    assert questionnaires == [{**{f"imi_pc_{i}": v for i, v in enumerate(raw_imi, 1)}, "manip_check": 4}] * 3
    protection_log = [(e["type"], json.loads(e["payload"])) for e in events if e["step_index"] == "2"]  # the tutorial
    assert ("copy_attempt", {"action": "context_menu", "area": "problem"}) in protection_log
    assert ("screenshot_key", {}) in protection_log
    assert protection_log.count(("fullscreen_exit", {})) == (2 if fullscreen_entered else 0)

    _, attempts = read_csv(admin_context, f"{server}/api/admin/export/attempts.csv")
    assert len(attempts) == 13  # tutorial + 3 x (1 pre + 2 train + 1 post)
    assert [(a["problem_id"], a["score"], a["submit_reason"]) for a in attempts if a["role"] == "pre"] == [
        ("tp_pre", "25", "timeout") if FULL_DURATION else ("tp_pre", "100", "submit"),
        ("sw_pre", "100", "submit"), ("ps_pre", "100", "submit"),
    ]
    assert (attempts[0]["problem_id"], attempts[0]["submit_reason"], attempts[0]["score"]) == ("tutorial", "timeout", "100")
    assert (attempts[0]["grading_context"], attempts[0]["score_provisional"]) == ("scan including the first value", "False")
    assert {attempt["scorer_version"] for attempt in attempts} == {SCORER_VERSION}
    contexts = {attempt["problem_id"]: attempt["grading_context"] for attempt in attempts}
    assert contexts["sw_pre"] == contexts["tp_train2"] == "reference substitution"  # simpler scaffolds (16 Dec 2026)
    assert contexts["ps_pre"] == contexts["ps_post1"] == "quiz"
    equivalent = next(attempt for attempt in attempts if attempt["problem_id"] == "tp_train2")
    assert (equivalent["score"], equivalent["full_program_passed"]) == ("100", "True")
    quiz = next(attempt for attempt in attempts if attempt["problem_id"] == "ps_post1")
    assert (quiz["answer_4"], quiz["score"], quiz["needs_review"]) == ("", "75", "False")

    accepted = {event["step_index"]: event for event in events if event["type"] == "problem_submission_pending"}
    assert sum(event["type"] == "problem_submission_pending" for event in events) == len(accepted) == len(attempts)
    for attempt in attempts:
        event = accepted[attempt["step_index"]]
        assert json.loads(event["payload"]) == {
            "answers": [attempt[f"answer_{i}"] for i in range(1, 5)],
            "reason": attempt["submit_reason"],
            "submitted_at_ms": int(attempt["submitted_at_ms"]),
        }
        assert int(event["ts_server"]) >= int(attempt["submitted_at_ms"])
        if attempt["submit_reason"] == "submit":
            assert event["ts_server"] == attempt["submitted_at_ms"]

    _, participants = read_csv(admin_context, f"{server}/api/admin/export/participants.csv")
    assert (participants[0]["status"], participants[0]["years_programming"]) == ("completed", "2.5")
    assert participants[0]["debrief_comment"] == "Automatic end-to-end test."


    assert participants[0]["is_pilot"] == "True"
    assert float(participants[0]["time_scale"]) == TIME_SCALE
    export_names = ["participants.csv", "blocks.csv", "attempts.csv", "events.csv", "responses.csv", "dump.json"]
    export_dir = os.environ.get("E2E_EXPORT_DIR")
    for filename in export_names:
        link = admin.get_by_role("link", name=filename, exact=True)
        expect(link).to_be_visible()
        endpoint = link.get_attribute("href")
        assert endpoint == f"/api/admin/export/{filename}"
        response = admin_context.request.get(f"{server}{endpoint}")
        assert response.ok and response.headers["cache-control"] == "no-store"
        assert participant_url.split("/s/")[1] not in response.text()
        if export_dir:
            from pathlib import Path

            (Path(export_dir) / filename).write_bytes(response.body())
    if FULL_DURATION:
        durations = {row["problem_id"]: float(row["duration_s"]) for row in attempts if row["submit_reason"] == "timeout"}
        assert durations == {"tutorial": 180, "tp_pre": 180, "sw_train2": 240, "ps_post1": 180}
        assert time.monotonic() - rehearsal_start >= sum(durations.values())
