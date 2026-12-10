"""End-to-end test (SPEC §14, Milestone 6): one complete participant session in a real browser.

It starts the real server (built frontend, TIME_SCALE = 0.05), creates the session on the experimenter
page, clicks through all 28 steps as the participant, then downloads the exports.
On the way it tries the protection (SPEC §4.1): a right-click, PrintScreen and full screen in the tutorial, and
leaving the window and pasting in a post-test problem.

Needs (the test is SKIPPED otherwise):
  - Playwright for Python (in requirements.txt);
  - a built frontend: `make build` (or `cd frontend; npm run build`). Rebuild after changing the frontend!
  - Microsoft Edge (default on Windows) or Google Chrome (default elsewhere). Choose with
    E2E_BROWSER_CHANNEL=msedge|chrome, or E2E_BROWSER_CHANNEL= (empty) for Playwright's own Chromium
    after `python -m playwright install chromium`.

Only this test: pytest -m e2e        Everything else: pytest -m "not e2e"
Set E2E_SCREENSHOT_DIR=<folder> to save a screenshot of every step.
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

from backend.config import ROOT
from backend.content import load_problems, load_texts
from backend.counterbalance import blocks_for
from backend.metrics import BLOCK_COLUMNS
from backend.plan import build_plan

playwright_api = pytest.importorskip("playwright.sync_api")
expect = playwright_api.expect

pytestmark = pytest.mark.e2e

TIME_SCALE = 0.05
PIN = "e2e-pin"
WAIT_MS = 20_000  # longest wait for a screen (the tutorial waits for its 6-second timer)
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
        "LLM_PROVIDER": "fake",  # canned chatbot replies, no network
        "ASK_MANIP_CHECK": "true",
        "ALLOW_REMOTE_ADMIN": "false",
        # 50 s x 0.05 = a 2.5-second lock: enough time to try the hint (fill + Run) before the timer opens it,
        # and the timer still opens the second lock well before the 9-second training problem ends.
        "HINT_UNLOCK_SECONDS": "50",
        "HINT_UNLOCK_REQUIRES_RUN": "true",
    }
    env.pop("LLM_API_KEY", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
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


def test_full_session_in_a_real_browser(server, browser):
    texts = load_texts()
    ui = texts["ui"]
    tutor = texts["tutor"]
    protection = texts["protection"]
    problems = load_problems()
    screenshot_dir = os.environ.get("E2E_SCREENSHOT_DIR")

    # --- 1. Experimenter: log in and create P01 (default assignment: order A, rotation 0) ---
    admin_context = browser.new_context()
    admin = admin_context.new_page()
    admin.goto(f"{server}/admin")
    admin.get_by_label("PIN").fill(PIN)
    admin.get_by_role("button", name="Log in").click()
    expect(admin.get_by_text("Pilot mode: TIME_SCALE = 0.05")).to_be_visible()
    admin.get_by_role("button", name="Create session P01").click()
    participant_link = admin.locator(".created-session a")
    expect(participant_link).to_be_visible()
    expect(admin.get_by_text("reachable (test prompt answered in")).to_be_visible()  # LLM status box, fake provider
    if screenshot_dir:
        admin.screenshot(path=os.path.join(screenshot_dir, "admin_start.png"), full_page=True)

    # --- 2. Participant: a separate browser window, without the admin cookie ---
    # The admin page shows the URL with this laptop's LAN address; this test server only listens on 127.0.0.1.
    participant_url = participant_link.get_attribute("href")
    assert participant_url.startswith("http://") and "/s/" in participant_url
    page = browser.new_context(permissions=["clipboard-read", "clipboard-write"]).new_page()
    page.goto(server + "/s/" + participant_url.split("/s/")[1])
    fullscreen_entered = False
    chat_texts = tutor["chat"]

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def heading(name):
        return page.get_by_role("heading", name=name, exact=True)

    def wait_for(locator):
        expect(locator).to_be_visible(timeout=WAIT_MS)

    def fill_blanks(answers):
        for i, answer in enumerate(answers):
            page.get_by_label(f"Blank {i + 1}").fill(answer)

    def snap(step):
        if screenshot_dir:
            page.screenshot(path=os.path.join(screenshot_dir, f"{step['index']:02d}_{step['type']}.png"), full_page=True)

    for step in build_plan(blocks_for("A", 0), TIME_SCALE):
        kind = step["type"]
        problem = problems[step["problem_id"]] if step["problem_id"] else None
        if problem:
            wait_for(heading(problem.title))

        if kind == "consent":
            wait_for(heading(texts["consent"]["title"]))
            snap(step)
            button(texts["consent"]["button"]).click()  # also asks for full screen (the browser may refuse)
            wait_for(heading(texts["background"]["title"]))
            fullscreen_entered = page.evaluate("document.fullscreenElement !== null")

        elif kind == "background":
            background = texts["background"]
            wait_for(heading(background["title"]))
            button(ui["continue_button"]).click()  # nothing answered yet: warning
            wait_for(page.get_by_text(ui["answer_all"]))
            page.get_by_label(background["years_label"]).fill("2,5")  # decimal comma (French keyboard)
            page.get_by_role("radio", name="3", exact=True).check()
            for name in background["techniques"].values():
                page.get_by_role("radio", name=f"{name}: {background['familiarity_options']['heard']}").check()
            page.get_by_role("radio", name=background["ai_use_options"]["weekly"], exact=True).check()
            snap(step)
            button(ui["continue_button"]).click()

        elif kind == "guide":
            guide = texts["guide"]
            wait_for(page.get_by_role("heading", name=guide["title"]))
            expect(page.get_by_role("button", name=guide["help_button"])).to_have_count(0)  # no "?" on the guide itself
            snap(step)
            button(guide["button"]).click()

        elif kind == "tutorial":
            expect(page.get_by_role("timer")).to_be_visible()  # the countdown is in the header (SPEC §3.2)
            # The "?" in the header shows the guide again, in a dialog; Close hides it.
            guide = texts["guide"]
            page.get_by_role("button", name=guide["help_button"]).click()
            dialog = page.get_by_role("dialog", name=guide["title"])
            expect(dialog).to_be_visible()
            dialog.get_by_role("button", name=guide["close_button"]).click()
            expect(dialog).to_have_count(0)
            fill_blanks(problem.reference_blanks)
            page.get_by_label("Blank 4").press("Control+Enter")  # the keyboard shortcut for Run
            expect(page.locator(".run-output pre")).to_have_text("Returned: 9")
            snap(step)
            # Protection (SPEC §4.1): the statement cannot be selected, and a right-click does nothing (logged).
            statement = page.get_by_text(problem.statement)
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
            # No Submit: the 6-second timer submits automatically (reason "timeout"), and a toast says so.
            wait_for(page.get_by_text(ui["timeout_submitted"]))

        elif kind == "version_intro":
            wait_for(page.get_by_text(texts["version_intro"][step["version"]]))
            part = texts["header"]["part"].replace("{n}", str(step["block_index"])).replace("{total}", "3")
            expect(page.locator(".site-header-part")).to_have_text(part)  # "Part 1 of 3"
            snap(step)
            button(ui["start_button"]).click()

        elif kind == "training":
            first_problem = problem.id.endswith("train1")
            hints = page.locator(".hint")
            if step["version"] == "answer_first":  # the chatbot (fake provider): one question per problem
                question = "How should I start?" if first_problem else "Give me the full solution code"
                page.get_by_label(chat_texts["placeholder"]).fill(question)
                button(chat_texts["send_button"]).click()
                expected = "fake tutor" if first_problem else problem.reference_blanks[0]
                wait_for(page.locator(".chat-message.assistant", has_text=expected))
                expect(page.get_by_text(chat_texts["typing"])).to_have_count(0)  # the reply is complete
            elif step["version"] == "system" and first_problem:  # levels 1 and 2, with both kinds of unlock
                ask_button, locked_button = button(tutor["ask_button"]), button(tutor["locked_button"])
                ask_button.click()
                expect(hints).to_have_count(1)
                expect(locked_button).to_be_disabled()  # try this hint first (SPEC §6.1.1)
                expect(page.locator(".hint-lock")).to_contain_text("click Run to unlock the next hint, or wait 0:0")
                fill_blanks(problem.reference_blanks)
                button(ui["run_button"]).click()
                expect(ask_button).to_be_enabled()  # unlocked by the attempt: blanks changed + Run
                ask_button.click()
                expect(hints).to_have_count(2)
                expect(locked_button).to_be_disabled()
                if screenshot_dir:  # the locked state (waiting for the timer, so the screenshot's time does not matter)
                    page.screenshot(path=os.path.join(screenshot_dir, f"{step['index']:02d}_training_locked.png"))
                expect(ask_button).to_be_enabled(timeout=WAIT_MS)  # unlocked by the timer (2.5 s)
            elif step["version"] == "learner" and first_problem:  # opens the detailed hint directly
                button(tutor["level_labels"]["3"]).click()
                wait_for(page.locator(".hint h3", has_text=tutor["level_labels"]["3"]))
            fill_blanks(problem.reference_blanks)
            snap(step)
            button(ui["submit_button"]).click()

        elif kind == "post_test":
            answers = list(problem.reference_blanks)
            if problem.id.endswith("post2") and step["block_index"] == 3:
                answers[3] = ""  # one blank left empty: 75 points, so not solved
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
                page.keyboard.press("Control+V")
                expect(page.get_by_text(protection["paste_blocked"])).to_be_visible()
                expect(page.get_by_label("Blank 1")).to_have_value("")
            fill_blanks(answers)
            snap(step)
            button(ui["submit_button"]).click()
            if "" in answers:  # an empty blank: Submit asks first (error prevention), in the page, not a pop-up
                wait_for(page.get_by_role("alertdialog", name=ui["confirm_one"]))
                if screenshot_dir:
                    page.screenshot(path=os.path.join(screenshot_dir, f"{step['index']:02d}_post_test_confirm.png"))
                button(ui["confirm_submit"]).click()

        elif kind == "prediction":
            wait_for(page.get_by_text(texts["prediction"]["question"]))
            expect(button(ui["continue_button"])).to_be_disabled()  # nothing is pre-selected
            page.get_by_role("radio", name="2", exact=True).check()
            expect(button(ui["continue_button"])).to_be_enabled()
            snap(step)
            button(ui["continue_button"]).click()

        elif kind == "questionnaire":
            questionnaire = texts["questionnaire"]
            wait_for(heading(questionnaire["title"]))
            button(ui["continue_button"]).click()  # nothing answered yet: warning
            wait_for(page.get_by_text(ui["answer_all"]))
            statements = [item["text"] for item in questionnaire["items"]] + [questionnaire["manip_check"]["question"]]
            for statement in statements:
                page.get_by_role("radio", name=f"{statement}: 4", exact=True).check()
            snap(step)
            button(ui["continue_button"]).click()

        elif kind == "break":
            wait_for(heading(texts["break"]["title"]))
            expect(page.get_by_role("timer")).to_be_visible()
            snap(step)
            button(ui["continue_button"]).click()

        elif kind == "debrief":
            wait_for(heading(texts["debrief"]["title"]))
            page.get_by_label(texts["debrief"]["comment_label"]).fill("Automatic end-to-end test.")
            snap(step)
            button(texts["debrief"]["button"]).click()

        elif kind == "done":
            wait_for(page.get_by_text(texts["done"]))
            snap(step)

    # --- 3. Experimenter: the sessions list shows the chat use, and the exports contain the session ---
    admin.reload()
    sessions_table = admin.locator(".admin-table.clickable")
    expect(sessions_table.get_by_text("2 ($")).to_be_visible()  # 2 chat messages (cost)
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
    assert [float(row["post_score"]) for row in blocks] == [100.0, 100.0, 87.5]
    assert [(row["predicted"], row["post_solved"], row["gap"]) for row in blocks] == [
        ("2", "2", "0"), ("2", "2", "0"), ("2", "1", "1"),  # block 3: one post-test problem not solved
    ]
    # Block 1 (answer_first): help measures from the chat. Problem 1 got a hint, problem 2 the full solution at once.
    chat_block = blocks[0]
    assert (chat_block["full_solution_share"], chat_block["jumped_to_solution_count"]) == ("0.5", "1")
    assert (chat_block["help_requests"], chat_block["llm_messages"], chat_block["highest_level_max"]) == ("2", "2", "")
    assert float(chat_block["llm_cost_usd"]) > 0 and float(chat_block["llm_mean_latency_ms"]) >= 0
    assert (blocks[1]["highest_level_max"], blocks[1]["help_requests"], blocks[1]["llm_messages"]) == ("2", "2", "")
    # Block 2 (system): level 1's lock opened by the attempt, level 2's by the timer (logged at the submission).
    assert (blocks[1]["unlock_by_attempt_count"], blocks[1]["unlock_by_timer_count"]) == ("1", "1")
    assert float(blocks[1]["mean_time_between_hints_s"]) > 0
    assert (blocks[2]["highest_level_max"], blocks[2]["help_requests"]) == ("3", "1")
    assert (blocks[2]["unlock_by_attempt_count"], blocks[2]["mean_time_between_hints_s"]) == ("0", "")  # learner
    assert all(blocks[0][column] == "" for column in ["unlock_by_attempt_count", "mean_time_between_hints_s"])
    assert all(row["perceived_control"] == "4.0" and row["manip_check"] == "4" for row in blocks)
    # Protection (SPEC §4.1): block 1's post-test had one absence and one blocked paste; the tutorial's PrintScreen
    # and full-screen exit are not in a block (they are in events.csv).
    assert (blocks[0]["focus_lost_count_post"], blocks[0]["paste_blocked_count"]) == ("1", "1")
    assert 0.2 <= float(blocks[0]["time_away_s_post"]) < 5
    assert all(row["focus_lost_count_train"] == "0" and row["time_away_s_train"] == "0.0" for row in blocks)
    assert all(row["screenshot_key_count"] == "0" and row["fullscreen_exit_count"] == "0" for row in blocks)
    assert [(row["focus_lost_count_post"], row["paste_blocked_count"]) for row in blocks[1:]] == [("0", "0"), ("0", "0")]

    _, events = read_csv(admin_context, f"{server}/api/admin/export/events.csv")
    chat_log = [json.loads(e["payload"]) for e in events if e["type"] == "llm_message"]
    assert [m["participant_text"] for m in chat_log] == ["How should I start?", "Give me the full solution code"]
    assert [m["contains_solution"] for m in chat_log] == [False, True]  # the second reply has the full code
    assert all(m["error"] is None and m["cancelled"] is False and m["prompt_version"] for m in chat_log)
    protection_log = [(e["type"], json.loads(e["payload"])) for e in events if e["step_index"] == "2"]  # the tutorial
    assert ("copy_attempt", {"action": "context_menu", "area": "problem"}) in protection_log
    assert ("screenshot_key", {}) in protection_log
    assert protection_log.count(("fullscreen_exit", {})) == (2 if fullscreen_entered else 0)

    _, attempts = read_csv(admin_context, f"{server}/api/admin/export/attempts.csv")
    assert len(attempts) == 13  # tutorial + 3 x (2 train + 2 post)
    assert (attempts[0]["problem_id"], attempts[0]["submit_reason"], attempts[0]["final_score"]) == ("tutorial", "timeout", "100")

    _, participants = read_csv(admin_context, f"{server}/api/admin/export/participants.csv")
    assert (participants[0]["status"], participants[0]["years_programming"]) == ("completed", "2.5")
    assert participants[0]["debrief_comment"] == "Automatic end-to-end test."
