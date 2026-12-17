"""Screenshots of every participant screen, for DESIGN.md and for checking the layout (SPEC §3.2).

It starts the real app (built frontend, real timers, the local code runner, a throw-away database), creates one session
(order A, so every tutor version appears) and clicks through it in a headless browser.
Each screen is saved at three laptop viewport sizes, as a full-page PNG:

    docs/screenshots/paper-aligned-v1/1366x768/NN_name.png
    docs/screenshots/paper-aligned-v1/1440x900/NN_name.png

Usage, from the repo root (after `make build`, and again after any change to the frontend):
    python scripts/take_screenshots.py                 # into docs/screenshots/paper-aligned-v1/
    python scripts/take_screenshots.py --out some/dir  # elsewhere
Browser: Microsoft Edge on Windows, Google Chrome elsewhere; E2E_BROWSER_CHANNEL works as in the e2e test.
Takes about a minute. Nothing is sent outside this computer.
"""

import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from backend.content import load_problems, load_texts  # noqa: E402
from backend.counterbalance import blocks_for  # noqa: E402
from backend.plan import build_plan  # noqa: E402

SIZES = [(1366, 768), (1280, 720), (1440, 900)]  # the study laptop and a common external screen
PIN = "screenshots"
WAIT_MS = 15_000
HIDE_TOASTS = ".toast-region { display: none !important; }"  # a toast from the previous screen is not this screen


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(db_path: Path) -> tuple[subprocess.Popen, str]:
    port = free_port()
    env = {
        **os.environ,
        "DB_PATH": str(db_path),
        "TIME_SCALE": "1",  # real timers, so the clock shows the real times
        "ADMIN_PIN": PIN,
        "CODE_RUNNER": "local",
        "ALLOW_REMOTE_ADMIN": "false",
    }
    env.pop("LLM_API_KEY", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            httpx.get(f"{base_url}/api/health")
            return process, base_url
        except httpx.TransportError:
            time.sleep(0.1)
    process.terminate()
    raise SystemExit("the server did not start")


def remaining_seconds(page) -> int:
    """The header's countdown, e.g. "04:58" -> 298."""
    minutes, seconds = page.locator(".site-header .timer-time").inner_text().split(":")
    return int(minutes) * 60 + int(seconds)


def take(page, out: Path) -> int:
    texts = load_texts()
    ui, tutor, protection = texts["ui"], texts["tutor"], texts["protection"]
    problems = load_problems()
    count = 0

    def shoot(name: str, show_toasts: bool = False):
        nonlocal count
        count += 1
        for width, height in SIZES:
            page.set_viewport_size({"width": width, "height": height})
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(200)  # the new size's layout
            folder = out / f"{width}x{height}"
            folder.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=folder / f"{count:02d}_{name}.png",
                full_page=True,
                animations="disabled",  # finished animations, no half-faded cards
                style=None if show_toasts else HIDE_TOASTS,
            )
        page.set_viewport_size({"width": SIZES[0][0], "height": SIZES[0][1]})
        print(f"  {count:02d}_{name}")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def wait_for(locator):
        expect(locator).to_be_visible(timeout=WAIT_MS)

    def fill_blanks(answers):
        for i, answer in enumerate(answers):
            page.get_by_label(f"Blank {i + 1}").fill(answer)

    for step in build_plan(blocks_for("A", 0), 1.0):
        kind = step["type"]
        problem = problems[step["problem_id"]] if step["problem_id"] else None
        block = step["block_index"]
        if problem:
            wait_for(page.get_by_role("heading", name=problem.title, exact=True))
            page.wait_for_timeout(300)  # the blanks' autofocus

        if kind == "consent":
            wait_for(page.get_by_role("heading", name=texts["consent"]["title"]))
            shoot("consent")
            button(texts["consent"]["button"]).click()  # also enters full screen

        elif kind == "background":
            background = texts["background"]
            wait_for(page.get_by_role("heading", name=background["title"]))
            button("Review session guide").click()  # nothing answered: every question is marked
            wait_for(page.get_by_text(ui["answer_all"]))
            shoot("background_missing_answers")
            page.get_by_label(background["years_label"]).fill("3")
            page.get_by_role("radio", name="3", exact=True).check()
            for name in background["techniques"].values():
                page.get_by_role("radio", name=f"{name}: {background['familiarity_options']['heard']}").check()
            page.get_by_role("radio", name=background["ai_use_options"]["weekly"], exact=True).check()
            shoot("background")
            button("Review session guide").click()
            # The "How this session works" guide, still part of the background step.
            wait_for(page.get_by_role("heading", name=texts["guide"]["title"]))
            shoot("guide")
            button(texts["guide"]["button"]).click()

        elif kind == "tutorial":
            fill_blanks(problem.reference_blanks)
            page.get_by_label("Blank 4").press("Control+Enter")
            wait_for(page.locator(".run-output pre"))
            shoot("tutorial_run_output")
            button("Submit & start Part 1 pre-test").click()

        elif kind == "pre_test":
            if block == 1:
                shoot("pre_test")
            fill_blanks(problem.reference_blanks)
            button("Submit & review tutor instructions").click()

        elif kind == "version_intro":
            wait_for(page.get_by_text(texts["version_intro"][step["version"]]))
            shoot(f"intro_{step['version']}")
            button("Start timed practice 1").click()

        elif kind == "training":
            first = problem.id.endswith("train1")
            version = step["version"]
            if first:
                shoot(f"training_{version}_start")
            if first and version == "answer_first":
                button("Show full solution").click()
                expect(page.locator(".hint")).to_have_count(1)
                shoot("training_answer_first_solution")
            elif first and version == "system":
                button("Show next hint").click()
                expect(page.locator(".hint")).to_have_count(1)
                shoot("training_system_wait")
                expect(button("Show next hint")).to_be_enabled(timeout=34_000)
                button("Show next hint").click()
                expect(page.locator(".hint")).to_have_count(2)
                shoot("training_system_two_hints")
            elif first and version == "learner":
                button(tutor["level_labels"]["3"]).click()
                expect(page.locator(".hint")).to_have_count(1)
                shoot("training_learner_level_three_wait")
            fill_blanks(problem.reference_blanks)
            button("Submit & start practice 2" if problem.id.endswith("1") else "Submit & go to prediction").click()

        elif kind == "post_test":
            if block == 1 and problem.id.endswith("post1"):
                shoot("post_test")
                page.evaluate("window.dispatchEvent(new Event('blur'))")  # the participant leaves the window
                cover = page.locator(".cover", has_text=protection["window_inactive"])
                wait_for(cover)
                shoot("post_test_window_left")
                page.evaluate("window.dispatchEvent(new Event('focus'))")
                button(ui["continue_button"]).click()
                expect(cover).to_have_count(0)
                page.get_by_label("Blank 1").dispatch_event("paste")  # paste is turned off in the blanks
                wait_for(page.get_by_text(protection["paste_blocked"]))
                shoot("post_test_paste_blocked", show_toasts=True)
            if block == 1 and problem.id.endswith("post1"):
                fill_blanks(problem.reference_blanks[:3])  # the last blank stays empty
                button("Submit & start post-test 2" if problem.id.endswith("1") else "Submit & open questionnaire").click()
                wait_for(page.get_by_role("alertdialog"))
                shoot("post_test_submit_confirm")
                button(ui["confirm_cancel"]).click()
                # The last half-minute: the browser's clock jumps ahead (the server is not involved).
                page.clock.fast_forward((remaining_seconds(page) - 25) * 1000)
                wait_for(page.locator(".site-header .timer.warning"))
                shoot("post_test_timer_warning")
                page.clock.fast_forward((remaining_seconds(page) - 8) * 1000)
                wait_for(page.locator(".site-header .timer.danger"))
                shoot("post_test_timer_danger")
            fill_blanks(problem.reference_blanks)
            button("Submit & start post-test 2" if problem.id.endswith("1") else "Submit & open questionnaire").click()

        elif kind == "prediction":
            wait_for(page.get_by_text(texts["prediction"]["question"]))
            if block == 1:
                shoot("prediction")
            page.get_by_role("spinbutton", name=texts["prediction"]["input_label"]).fill("75")
            button("Review prediction").click()
            button("Save prediction & start post-test 1").click()

        elif kind == "questionnaire":
            questionnaire = texts["questionnaire"]
            wait_for(page.get_by_role("heading", name=questionnaire["title"]))
            statements = [item["text"] for item in questionnaire["items"]] + [questionnaire["manip_check"]["question"]]
            for n, statement in enumerate(statements):
                page.get_by_role("radio", name=f"{statement}: {3 + n % 3}", exact=True).check()
            if block == 1:
                shoot("questionnaire")
            button("Review responses").click()
            button({1: "Continue", 2: "Save & take a break", 3: "Save & open debrief"}[step["block_index"]]).click()
            if step["block_index"] == 1:
                wait_for(page.get_by_role("heading", name=texts["part_transition"]["title"]))
                shoot("part_transition")
                button(texts["part_transition"]["button"]).click()

        elif kind == "break":
            wait_for(page.get_by_role("heading", name=texts["break"]["title"]))
            shoot("break")
            button("Start Part 3").click()

        elif kind == "debrief":
            wait_for(page.get_by_role("heading", name=texts["debrief"]["title"]))
            page.get_by_label(texts["debrief"]["comment_label"]).fill("The timer was easy to follow.")
            shoot("debrief")
            button("Save & finish session").click()

        elif kind == "done":
            wait_for(page.get_by_text(texts["done"]))
            shoot("done")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Screenshots of every participant screen")
    parser.add_argument("--out", default=str(ROOT / "docs" / "screenshots" / "paper-aligned-v1"), help="output folder")
    args = parser.parse_args()
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        print("The frontend is not built: run `make build` first.")
        return 1
    out = Path(args.out)
    channel = os.environ.get("E2E_BROWSER_CHANNEL", "msedge" if sys.platform == "win32" else "chrome") or None

    # ignore_cleanup_errors: on Windows the database can still be locked for a moment after the server stops.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        process, base_url = start_server(Path(tmp) / "screenshots.db")
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel=channel, headless=True)
                # The experimenter page creates the session, as in the study.
                admin = browser.new_page()
                admin.goto(f"{base_url}/admin")
                admin.get_by_label("PIN").fill(PIN)
                admin.get_by_role("button", name="Log in").click()
                admin.get_by_role("button", name="Create session P01").click()
                link = admin.locator(".created-session a").get_attribute("href")
                # The participant: its own window, with a clock the script can move forward (the timer colours).
                context = browser.new_context(viewport={"width": SIZES[0][0], "height": SIZES[0][1]})
                context.clock.install()
                page = context.new_page()
                page.goto(base_url + "/s/" + link.split("/s/")[1])
                print(f"Screenshots into {out}:")
                count = take(page, out)
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)
    print(f"{count} screens x {len(SIZES)} sizes saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
