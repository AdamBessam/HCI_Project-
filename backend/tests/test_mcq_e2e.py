"""Rehearse both orders in Chrome with the study banks and a disposable database."""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from backend.config import ROOT
from backend.dual_domain import load_banks
from backend.tests.test_e2e import FULL_DURATION
from backend.tests.test_e2e import INDEX_HTML, PIN, browser, expect, free_port  # noqa: F401

pytestmark = pytest.mark.e2e
BANK_DIR = ROOT / "content" / "dual-domain"
SCALE = 1.0 if FULL_DURATION else 0.1


@pytest.fixture
def mcq_server(tmp_path):
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "dual-domain-mcq-v1",
        "STUDY_CONTENT_DIR": str(BANK_DIR),
        "STUDY_SYNTHETIC": "false",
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


@pytest.mark.parametrize("order,rotation,size", [("A", 0, (1280, 720)), ("D", 3, (1366, 768)), ("B", 1, (1440, 900))])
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
        payloads = []
        page.on("response", lambda response: payloads.append(response.text())
                if "/api/" in response.url and response.ok and response.request.resource_type == "fetch" else None)
        page.goto(mcq_server + "/s/" + link.get_attribute("href").split("/s/")[1])
        page.bring_to_front()

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        banks = load_banks(BANK_DIR)

        def answer(items):
            expect(page.locator(".quiz-question")).to_have_count(len(items))
            for index, item in enumerate(items):
                question = page.locator(".quiz-question").nth(index)
                expect(question.locator(".quiz-prompt")).to_have_text(item.prompt)
                expect(question.locator(".quiz-option")).to_have_text([option.text for option in item.options])
                question.locator(f'input[value="{item.correctOptionId}"]').check()

        def assessment(form, page_number):
            expect(page.locator("[data-area=hints]")).to_have_count(0)
            expect(page.locator(".topic-reference summary")).to_have_text(bank.reference.title)
            start = 4 * (page_number - 1)
            answer(bank.forms[form][start:start + 4])

        expect(page.get_by_text("Withdrawal reference", exact=False)).to_be_visible()
        expect(page.locator(".overview-route")).not_to_contain_text(re.compile("Programming|Part 3|tutorial"))
        button("I agree and continue").click()
        for topic in ("Mendelian genetics", "Mechanical gear transmissions"):
            page.get_by_role("radio", name=f"{topic}: Seen but not practised", exact=True).check()
        page.get_by_role("radio", name="No", exact=True).check()
        button("Review session guide").click()
        button("Read the first topic reference").click()

        lost = []

        def lose_first_submit_response(route):
            submission = route.request.post_data_json
            if submission["step_index"] == 3 and not lost:
                saved = route.fetch()
                assert saved.ok
                lost.append(submission["step_index"])
                route.abort()
            else:
                route.continue_()

        if order == "A":
            page.route("**/api/session/*/submit", lose_first_submit_response)

        modes = ("system", "learner") if order == "A" else ("learner", "system")
        domains = ("genetics", "transmissions") if order != "D" else ("transmissions", "genetics")
        def check_workspace():
            expect(page.locator(".topic-reference")).to_have_count(1)
            summary = page.locator(".problem .topic-reference summary")
            summary.click()
            reference = page.locator(".problem .reference-content")
            questions = page.locator(".question-scroll")
            submit = page.locator(".work-controls .primary")
            expect(reference).to_be_in_viewport(ratio=0.99)
            expect(questions).to_be_in_viewport(ratio=0.99)
            expect(submit).to_be_in_viewport(ratio=0.99)
            assert questions.bounding_box()["height"] >= 120
            assert reference.bounding_box()["x"] >= questions.bounding_box()["x"] + questions.bounding_box()["width"]
            reference.evaluate("el => el.scrollTop = el.scrollHeight")
            assert reference.evaluate("el => el.scrollHeight <= el.clientHeight || el.scrollTop > 0")
            if page.locator(".tutor").count():
                tutor_box = page.locator(".tutor").bounding_box()
                assert reference.bounding_box()["x"] + reference.bounding_box()["width"] <= tutor_box["x"] + 1
            assert questions.evaluate("el => el.scrollTop") == 0
            page.locator(".quiz-question").last.locator("input").first.focus()
            expect(submit).to_be_in_viewport(ratio=0.99)
            expect(reference).to_be_in_viewport(ratio=0.99)
            summary.click()
            expect(reference).to_be_hidden()

        for period, mode in enumerate(modes, start=1):
            bank = banks[domains[period - 1]]
            pre, post = ("Y", "X") if rotation & (1 if bank.id == "genetics" else 2) else ("X", "Y")
            expect(page.get_by_role("heading", name="Read the topic reference")).to_be_visible()
            expect(page.get_by_role("timer")).to_have_count(0)
            expect(page.locator(".quiz")).to_have_count(0)
            expect(page.get_by_text(bank.reference.sections[0].body, exact=True)).to_be_visible()
            button("Start pre-test").click()
            expect(page.get_by_text(f"Part {period} of 2", exact=True)).to_be_visible()
            expect(page.locator(".site-header-step")).to_have_text("Pre-test · page 1 of 2")
            expect(page.locator("[data-area=hints]")).to_have_count(0)
            check_workspace()
            assessment(pre, 1)
            button("Submit & start page 2").click()
            expect(page.locator(".site-header-step")).to_have_text("Pre-test · page 2 of 2")
            if period == 1 and order == "A":
                assert lost == [3]
                first = bank.forms[pre][4]
                selected = page.locator(".quiz-question").first.locator(f'input[value="{first.correctOptionId}"]')
                selected.check()
                expect(page.get_by_text("Draft saved to server")).to_be_visible()
                page.reload()
                expect(selected).to_be_checked()
                expect(button("Start timed practice 1")).to_be_visible(timeout=120_000 * SCALE + 5_000)
            else:
                assessment(pre, 2)
                button("Submit & review tutor instructions").click()
            button("Start timed practice 1").click()
            expect(page.locator(".site-header-step")).to_have_text("Practice 1 of 2")
            check_workspace()
            answer(bank.training[0].questions)
            tutor = page.locator("[data-area=hints]")
            if mode == "system":
                for level in range(1, 5):
                    button("Show next hint").click()
                    expect(tutor.get_by_text(bank.training[0].hints[level - 1].text, exact=True)).to_be_visible()
            else:
                for level, label in ((4, "Complete solution"), (1, "Orientation"), (3, "Worked example"), (2, "Approach")):
                    button(label).click()
                    expect(tutor.get_by_text(bank.training[0].hints[level - 1].text, exact=True)).to_be_visible()
            expect(page.get_by_role("timer", name="Time until another hint is available")).to_have_count(0)
            button("Revisit level 1").click()
            button("Submit & start practice 2").click()
            expect(page.locator(".site-header-step")).to_have_text("Practice 2 of 2")
            check_workspace()
            answer(bank.training[1].questions)
            if period == 1 and order == "D":
                expect(page.get_by_text("Draft saved to server")).to_be_visible()
                page.reload()
                expect(page.locator(".quiz-question").last.locator("input:checked")).to_have_count(1)
            button("Submit & go to prediction").click()
            page.get_by_role("spinbutton").fill("75")
            button("Review prediction").click()
            button("Save prediction & start post-test").click()
            expect(page.locator(".site-header-step")).to_have_text("Post-test · page 1 of 2")
            expect(page.locator(".topic-reference summary")).to_be_visible()
            expect(page.locator("[data-area=hints]")).to_have_count(0)
            assessment(post, 1)
            button("Submit & start page 2").click()
            expect(page.locator(".site-header-step")).to_have_text("Post-test · page 2 of 2")
            assessment(post, 2)
            button("Submit & open questionnaire").click()
            ratings = page.locator(".questionnaire").get_by_role("radiogroup")
            expect(ratings).to_have_count(8)
            for group in ratings.all():
                group.get_by_role("radio", name=re.compile(r": 5$")).check()
            expect(page.locator("textarea")).to_have_count(0)
            button("Review responses").click()
            if period == 1:
                button("Continue").click()
                button("Begin Part 2").click()
            else:
                button("Save & continue").click()
        page.locator("#part1_help_seeking").fill("A rehearsal answer.")
        page.locator("#part2_perceived_usefulness").fill("A second answer.")
        page.locator("#interface_preference").fill("Any level.")
        button("Continue to debrief").click()
        button("Save & finish session").click()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
        expect(page.get_by_label("Participant code", exact=True)).to_have_value("P01")
        page.reload()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()
        api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
        dump = api.get("/api/admin/export/dump.json").raise_for_status().json()
        assert not errors
        assert len(payloads) >= 25
        actions = [event["type"] for event in dump["events"]]
        assert actions.count("reference_opened") >= 6 and actions.count("reference_closed") >= 6
        assert actions.count("hint_revisited") == 2 and actions.count("help_requested") == 8
        for payload in payloads:
            assert not re.search(r'"(correctOptionId|objective_keys|step_results|reference_blanks|score|answer)"\s*:',
                                 payload)
        assert len(dump["attempts"]) == 12 and len(dump["quiz_items"]) == 40
        assert dump["participants"][0]["time_scale"] == SCALE
        assert all(attempt["score"] == (25 if attempt["submit_reason"] == "timeout" else 100)
                   for attempt in dump["attempts"])
        if export_dir := os.environ.get("MCQ_EXPORT_DIR"):
            destination = Path(export_dir) / order
            destination.mkdir(parents=True, exist_ok=False)
            for filename in ("dump.json", "participants.csv", "attempts.csv", "blocks.csv", "quiz_items.csv",
                             "responses.csv", "answers.csv", "events.csv"):
                result = api.get(f"/api/admin/export/{filename}").raise_for_status()
                (destination / filename).write_bytes(result.content)
        assert all(block["session_complete"] and block["gap"] == -25 for block in dump["blocks"])
        assert [a["submit_reason"] for a in dump["attempts"]].count("timeout") == (1 if order == "A" else 0)
