"""interactive-mcq-v2 in Chrome: both tutor conditions, lessons with linked highlighting, reduced motion, refresh.

The banks are the synthetic ones from test_interactive_protocol (the protocol's own topics are being replaced).
"""

import json
import os
import re
import subprocess
import sys
import time

import httpx
import pytest

from backend.config import ROOT
from backend.tests.test_e2e import FULL_DURATION
from backend.tests.test_e2e import INDEX_HTML, PIN, browser, expect, free_port  # noqa: F401
from backend.tests.test_interactive_protocol import HINT_SECRET, SCENES, bank

pytestmark = pytest.mark.e2e
SCALE = 1.0 if FULL_DURATION else 0.1


@pytest.fixture
def interactive_server(tmp_path):
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    banks = tmp_path / "banks"
    banks.mkdir()
    for domain in SCENES:
        (banks / f"{domain}.json").write_text(json.dumps(bank(domain)), encoding="utf-8")
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "interactive-mcq-v2",
        "STUDY_CONTENT_DIR": str(banks),
        "STUDY_SYNTHETIC": "true",
        "DB_PATH": str(tmp_path / "browser.db"),
        "TIME_SCALE": str(SCALE),
        "ADMIN_PIN": PIN,
    }
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port)],
                               env=env, cwd=ROOT)
    try:
        for _ in range(100):
            try:
                httpx.get(f"{origin}/api/health").raise_for_status()
                break
            except httpx.TransportError:
                time.sleep(0.1)
        else:
            pytest.fail("The rehearsal backend did not start.")
        yield origin
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.parametrize("order,size,reduced", [("A", (1280, 720), False), ("B", (1366, 768), True)])
def test_interactive_journey(interactive_server, browser, order, size, reduced):  # noqa: F811
    with httpx.Client(base_url=interactive_server, timeout=30) as api, browser.new_context(
        viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce" if reduced else "no-preference",
    ) as context:
        context.set_default_timeout(8_000)
        api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
        created = api.post("/api/admin/sessions", json={"order_letter": order, "rotation": 0}).raise_for_status().json()
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        payloads = []
        page.on("response", lambda response: payloads.append(response.text())
                if "/api/" in response.url and response.ok and response.request.resource_type == "fetch" else None)
        page.goto(interactive_server + "/s/" + created["url"].split("/s/")[1])

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def answer_all():
            questions = page.locator(".quiz-question")
            expect(questions.first).to_be_visible()
            for question in questions.all():
                question.locator('label:has(input[value="A"])').click()  # the label, as a pointer would
                expect(question.locator('input[value="A"]')).to_be_checked()

        button("I agree and continue").click()
        for topic in ("Image compression (run-length encoding)", "Gear transmissions"):
            page.get_by_role("radio", name=f"{topic}: Never studied", exact=True).check()
        page.get_by_role("radio", name="No", exact=True).check()
        button("See how the session works").click()
        button("Open the first lesson").click()

        modes = ("system", "learner") if order == "A" else ("learner", "system")
        for part, mode in enumerate(modes, start=1):
            # Lesson: linked highlighting both ways, then the last step and the start of the check.
            expect(page.locator(".lesson-text")).to_be_visible()
            link = page.locator(".link-mark").first
            link.hover()
            expect(page.locator(".link-mark.on")).to_have_count(1)
            expect(page.locator(".wheel-highlight, .pixel-highlight").first).to_be_visible()
            if reduced:
                expect(button("Replay")).to_be_visible()  # reduced motion starts at the end, nothing to wait for
            button("Next step").click()
            page.locator(".lesson-card .primary, article .primary").filter(has_text="Quick reference").click()
            expect(page.get_by_text("Fixture reference.", exact=True)).to_be_visible()
            button("Start the first check").click()

            # First check: unaided, two pages of four.
            expect(page.locator(".tutor")).to_have_count(0)
            answer_all()
            if part == 1:
                page.reload()  # answers survive a refresh mid-page
                expect(page.locator('.quiz-question input[value="A"]:checked')).to_have_count(4)
            button("Save page 1 & continue").click()
            answer_all()
            button("Save & meet the tutor").click()

            expect(page.locator(".tutor-preview, .tutor").first).to_be_visible()
            button("Start practice 1").click()

            # Practice: the tutor is beside the exercise, same four cards in both conditions.
            tutor = page.locator(".tutor")
            expect(tutor).to_be_in_viewport()
            expect(tutor.locator(".level")).to_have_count(4)
            answer_all()
            opened = (1, 2) if mode == "system" else (4, 1)
            if mode == "system":
                expect(page.get_by_role("button", name=re.compile(r"^Level 3: .*Open$"))).to_have_count(0)
            for level in opened:  # one after the other: no cooldown
                page.get_by_role("button", name=re.compile(rf"^Level {level}: .*Open$")).click()
                expect(tutor.get_by_text(HINT_SECRET.format(level=level, exercise=1), exact=True)).to_be_visible()
            page.get_by_role("button", name=re.compile(rf"^Level {opened[0]}: .*Show again$")).click()
            button("Save & start practice 2").click()
            answer_all()
            button("Save & continue").click()

            page.locator('input[name="predicted_correct"][value="6"]').check()
            expect(page.get_by_text(re.compile(r"6 out of 8"))).to_be_visible()
            button("Save & start the final check").click()

            expect(page.locator(".tutor")).to_have_count(0)
            answer_all()
            button("Save page 1 & continue").click()
            answer_all()
            button("Save & finish this part").click()

            ratings = page.get_by_role("radiogroup")
            expect(ratings).to_have_count(8)  # seven perceived-control items and the manipulation check
            for group in ratings.all():
                group.get_by_role("radio", name=re.compile(r": 4$")).check()
            if part == 1:
                button("Continue").click()
                button("Begin Part 2").click()
            else:
                button("Save & continue").click()

        expect(page.locator(".choice-chips, .chips").first).to_be_visible()
        button("Continue").click()
        button("Finish the session").click()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
        page.reload()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()

        dump = api.get("/api/admin/export/dump.json").raise_for_status().json()
        assert not errors
        for payload in payloads:  # no answer key ever reaches the browser
            assert not re.search(r'"(correctOptionId|objective_keys|step_results|reference_blanks|score|answer)"\s*:',
                                 payload)
        actions = [event["type"] for event in dump["events"]]
        assert actions.count("help_requested") == 4 and actions.count("hint_revisited") == 2
        blocks = [block for block in dump["blocks"] if block["session_complete"]]
        assert len(blocks) == 2 and {block["predicted_correct"] for block in blocks} == {6}
        assert {block["version"] for block in blocks} == set(modes)
