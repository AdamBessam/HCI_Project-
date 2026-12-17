"""Rehearse both orders in Chrome with disposable banks and a scaled clock."""

import os
import re
import subprocess
import sys
import time

import httpx
import pytest

from backend.config import ROOT
from backend.tests.mcq_fixtures import write_banks
from backend.tests.test_e2e import INDEX_HTML, PIN, browser, expect, free_port  # noqa: F401

pytestmark = pytest.mark.e2e


@pytest.fixture
def mcq_server(tmp_path):
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "dual-domain-mcq-v1",
        "STUDY_CONTENT_DIR": str(write_banks(tmp_path / "banks")),
        "STUDY_SYNTHETIC": "true",
        "DB_PATH": str(tmp_path / "browser.db"),
        "TIME_SCALE": "0.1",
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


@pytest.mark.parametrize("order,rotation,size", [("A", 0, (1366, 768)), ("D", 3, (1920, 1080))])
def test_mcq_rehearsal(mcq_server, browser, order, rotation, size):  # noqa: F811
    with httpx.Client(base_url=mcq_server, timeout=30) as api, browser.new_context(
        viewport={"width": size[0], "height": size[1]},
    ) as context:
        context.set_default_timeout(8_000)
        admin = context.new_page()
        admin.goto(f"{mcq_server}/admin")
        admin.get_by_label("PIN").fill(PIN)
        admin.get_by_role("button", name="Log in", exact=True).click()
        admin.get_by_label("Order", exact=True).select_option(order)
        admin.get_by_label("Rotation", exact=True).select_option(str(rotation))
        expect(admin.get_by_text("Pre → post forms", exact=True)).to_be_visible()
        admin.get_by_role("button", name="Create session P01", exact=True).click()
        link = admin.locator(".created-session a")
        expect(link).to_be_visible()
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(mcq_server + "/s/" + link.get_attribute("href").split("/s/")[1])
        page.bring_to_front()

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def answer(count, label="Alpha"):
            expect(page.locator(".quiz-question")).to_have_count(count)
            for index in range(count):
                page.locator(".quiz-question").nth(index).get_by_role("radio", name=label, exact=True).check()

        expect(page.get_by_text("Withdrawal reference", exact=False)).to_be_visible()
        button("I agree and continue").click()
        for topic in ("Mendelian genetics", "Mechanical gear transmissions"):
            page.get_by_role("radio", name=f"{topic}: I have studied it a little", exact=True).check()
        button("Review session guide").click()
        button("Start Part 1 pre-test").click()

        lost = []

        def lose_first_submit_response(route):
            submission = route.request.post_data_json
            if submission["step_index"] == 2 and not lost:
                saved = route.fetch()
                assert saved.ok
                lost.append(submission["step_index"])
                route.abort()
            else:
                route.continue_()

        if order == "A":
            page.route("**/api/session/*/submit", lose_first_submit_response)

        modes = ("system", "learner") if order == "A" else ("learner", "system")
        for period, mode in enumerate(modes, start=1):
            expect(page.get_by_text(f"Part {period} of 2", exact=True)).to_be_visible()
            expect(page.locator(".site-header-step")).to_have_text("Pre-test · page 1 of 2")
            expect(page.locator("[data-area=hints]")).to_have_count(0)
            page.locator(".topic-reference summary").click()
            expect(page.get_by_text("Reference text for a technical rehearsal.")).to_be_visible()
            answer(4)
            button("Submit & start page 2").click()
            expect(page.locator(".site-header-step")).to_have_text("Pre-test · page 2 of 2")
            if period == 1 and order == "A":
                assert lost == [2]
                page.locator(".quiz-question").first.get_by_role("radio", name="Alpha", exact=True).check()
                expect(page.get_by_text("Draft saved to server")).to_be_visible()
                page.reload()
                expect(page.locator(".quiz-question").first.get_by_role("radio", name="Alpha", exact=True)).to_be_checked()
                expect(button("Start timed practice 1")).to_be_visible(timeout=16_000)
            else:
                answer(4)
                button("Submit & review tutor instructions").click()
            button("Start timed practice 1").click()
            answer(2)
            tutor = page.locator("[data-area=hints]")
            if mode == "system":
                for level in range(1, 5):
                    button("Show next hint").click()
                    expect(tutor.get_by_text(f"Fixture hint {level}.", exact=True)).to_be_visible()
            else:
                for level, label in ((4, "Full solution"), (1, "Small hint"), (3, "Detailed hint"), (2, "Hint")):
                    button(label).click()
                    expect(tutor.get_by_text(f"Fixture hint {level}.", exact=True)).to_be_visible()
            expect(page.get_by_role("timer", name="Time until another hint is available")).to_have_count(0)
            button("Submit & start practice 2").click()
            answer(5)
            if period == 1 and order == "D":
                expect(page.get_by_text("Draft saved to server")).to_be_visible()
                page.reload()
                expect(page.locator(".quiz-question").last.get_by_role("radio", name="Alpha", exact=True)).to_be_checked()
            button("Submit & go to prediction").click()
            page.get_by_role("spinbutton").fill("75")
            button("Review prediction").click()
            button("Save prediction & start post-test").click()
            expect(page.locator(".site-header-step")).to_have_text("Post-test · page 1 of 2")
            expect(page.locator(".topic-reference summary")).to_be_visible()
            expect(page.locator("[data-area=hints]")).to_have_count(0)
            answer(4)
            button("Submit & start page 2").click()
            expect(page.locator(".site-header-step")).to_have_text("Post-test · page 2 of 2")
            answer(4)
            button("Submit & open questionnaire").click()
            ratings = page.locator(".questionnaire").get_by_role("radiogroup")
            expect(ratings).to_have_count(8)
            for group in ratings.all():
                group.get_by_role("radio", name=re.compile(r": 5$")).check()
            page.locator("#help_seeking").fill("A rehearsal answer.")
            button("Review responses").click()
            expect(page.get_by_text("A rehearsal answer.", exact=True)).to_be_visible()
            if period == 1:
                button("Continue").click()
                button("Begin Part 2").click()
            else:
                button("Save & open debrief").click()
        page.locator("#interface_preference").fill("Any level.")
        button("Save & finish session").click()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
        expect(page.get_by_label("Participant code", exact=True)).to_have_value("P01")
        page.reload()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
        api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
        dump = api.get("/api/admin/export/dump.json").raise_for_status().json()
        assert not errors
        assert len(dump["attempts"]) == 12 and len(dump["quiz_items"]) == 46
        assert all(block["session_complete"] and block["gap"] == -25 for block in dump["blocks"])
        assert [a["submit_reason"] for a in dump["attempts"]].count("timeout") == (1 if order == "A" else 0)
