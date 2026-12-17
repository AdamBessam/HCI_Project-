"""visual-mcq-v3 in Chrome: image-processing and topography renderers, both tutor conditions, /kit preview,
reduced motion, keyboard links, stationary tutor controls, rules-only reference drawer, and zero answer leaks.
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
from backend.tests.test_visual_protocol import HINT_TEXT, TINY_PNG, make_image_bank, make_topo_bank

pytestmark = pytest.mark.e2e
SCALE = 1.0 if FULL_DURATION else 0.1

FINAL_LABELS = [
    "Help me get started",
    "Show me the method",
    "Walk me through a similar example",
    "Show me the solution",
]


@pytest.fixture
def visual_server(tmp_path):
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    banks = tmp_path / "banks"
    assets = banks / "assets" / "image-processing"
    assets.mkdir(parents=True)
    for name in ("sample.png", "step2.png", "sol1.png", "sol2.png"):
        (assets / name).write_bytes(TINY_PNG)
    (banks / "image-processing.json").write_text(json.dumps(make_image_bank()), encoding="utf-8")
    (banks / "topography.json").write_text(json.dumps(make_topo_bank()), encoding="utf-8")

    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "visual-mcq-v3",
        "STUDY_CONTENT_DIR": str(banks),
        "STUDY_SYNTHETIC": "true",
        "DB_PATH": str(tmp_path / "visual-browser.db"),
        "TIME_SCALE": str(SCALE),
        "ADMIN_PIN": PIN,
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port)],
        env=env, cwd=ROOT,
    )
    try:
        for _ in range(100):
            try:
                httpx.get(f"{origin}/api/health").raise_for_status()
                break
            except httpx.TransportError:
                time.sleep(0.1)
        else:
            pytest.fail("The visual-mcq-v3 backend did not start.")
        yield origin, banks
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.parametrize("order,size,reduced", [("A", (1280, 720), False), ("B", (1366, 768), True)])
def test_visual_v3_journey(visual_server, browser, order, size, reduced):  # noqa: F811
    origin, _ = visual_server
    with httpx.Client(base_url=origin, timeout=30) as api, browser.new_context(
        viewport={"width": size[0], "height": size[1]},
        reduced_motion="reduce" if reduced else "no-preference",
    ) as context:
        context.set_default_timeout(8_000)
        api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
        created = api.post("/api/admin/sessions", json={"order_letter": order, "rotation": 0}).raise_for_status().json()
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        payloads = []
        page.on(
            "response",
            lambda resp: payloads.append(resp.text())
            if "/api/" in resp.url and resp.ok and resp.request.resource_type == "fetch"
            else None,
        )
        page.goto(origin + "/s/" + created["url"].split("/s/")[1])

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def answer_all():
            questions = page.locator(".quiz-question")
            expect(questions.first).to_be_visible()
            for q in questions.all():
                q.locator('label:has(input[value="B"])').click()
                expect(q.locator('input[value="B"]')).to_be_checked()

        def answer_group(exercise_nav=False):
            expect(page.locator(".sq-pill")).to_have_count(4)
            expect(page.locator(".quiz-question")).to_have_count(1)
            if exercise_nav:
                # Select B on Q1; verify it does NOT auto-advance
                page.locator('.sq-options label:has(input[value="B"])').click()
                expect(page.locator('.sq-options input[value="B"]')).to_be_checked()
                expect(page.locator(".sq-pill").nth(0)).to_have_attribute("aria-current", "step")
                # Jump directly to Q3, skip Q2, then go Previous to Q2
                page.locator(".sq-pill").nth(2).click()
                expect(page.locator(".sq-pill").nth(2)).to_have_attribute("aria-current", "step")
                page.locator('.sq-options label:has(input[value="B"])').click()
                button("Previous").click()
                expect(page.locator(".sq-pill").nth(1)).to_have_attribute("aria-current", "step")
                # Trigger unanswered confirmation while on unanswered Q2; Review Q2 dismisses it cleanly
                page.locator(".work-foot button.primary").click()
                expect(page.get_by_role("alertdialog")).to_be_visible()
                page.get_by_role("button", name="Review Q2", exact=True).click()
                expect(page.get_by_role("alertdialog")).to_have_count(0)
                page.locator('.sq-options label:has(input[value="B"])').click()
                # Refresh mid-group: restores active question (Q2) and saved selections across Q1-Q3
                page.reload()
                expect(page.locator(".sq-pill").nth(1)).to_have_attribute("aria-current", "step")
                expect(page.locator('.sq-options input[value="B"]')).to_be_checked()
                # Change Q1 from B to C, then jump to Q4 and answer
                page.locator(".sq-pill").nth(0).click()
                page.locator('.sq-options label:has(input[value="C"])').click()
                expect(page.locator('.sq-options input[value="C"]')).to_be_checked()
                page.locator(".sq-pill").nth(3).click()
                page.locator('.sq-options label:has(input[value="B"])').click()
                expect(page.locator(".sq-pill.answered")).to_have_count(4)
                return
            for i in range(4):
                page.locator(".sq-pill").nth(i).click()
                page.locator('.sq-options label:has(input[value="B"])').click()
                expect(page.locator('.sq-options input[value="B"]')).to_be_checked()

        button("I agree and continue").click()
        for topic in ("Digital image processing", "Topographic map interpretation"):
            page.get_by_role("radio", name=f"{topic}: Never studied", exact=True).check()
        page.get_by_role("radio", name="No", exact=True).check()
        button("See how the session works").click()
        button("Open the first lesson").click()

        modes = ("system", "learner") if order == "A" else ("learner", "system")
        domains = ("image-processing", "topography")
        for part, (mode, domain) in enumerate(zip(modes, domains), start=1):
            expect(page.locator(".lesson-text")).to_be_visible()
            if domain == "image-processing":
                # Step 1: wipe comparison with interactive divider & tabs
                expect(page.locator(".img-wipe-scrub")).to_be_visible()
                page.get_by_role("radio", name="Mean vs Median").click()
                button("Next step").click()
                # Step 2: linked highlighting via keyboard focus on [[p:2,2|the centre]]
                link = page.locator(".link-mark").first
                link.focus()
                expect(page.locator(".link-mark.on")).to_have_count(1)
                expect(page.locator(".img-pixel.hl")).to_have_count(1)
                if reduced:
                    expect(page.get_by_role("button", name="Step from the start")).to_be_visible()
                button("Next step").click()
                # Step 3: multi-frame sequence
                expect(page.locator(".scene.image.sequence")).to_be_visible()
                page.locator(".lesson-card .primary").filter(has_text="Quick reference").click()
            else:
                # Topography lesson: 3D relief canvas + linked highlight
                expect(page.locator(".tm-relief canvas")).to_be_visible()
                link = page.locator(".link-mark").first
                link.focus()
                expect(page.locator(".link-mark.on")).to_have_count(1)
                button("Next step").click()
                expect(page.locator(".tm-svg")).to_be_visible()
                page.locator(".lesson-card .primary").filter(has_text="Quick reference").click()

            button("Start the first check").click()

            # Check group 1: rules-only Reference drawer (no "Lesson steps" tab), no tutor, no terrain relief tint
            expect(page.locator(".tutor")).to_have_count(0)
            if domain == "topography":
                expect(page.locator(".q-options.pictures .option-picture")).to_have_count(4)
                expect(page.locator(".tm-svg image")).to_have_count(0)  # situation maps NEVER draw tinted raster
            button("Reference").click()
            expect(page.locator("#reference-drawer")).to_be_visible()
            expect(page.locator("#reference-drawer").get_by_role("tab", name="Lesson steps")).to_have_count(0)
            page.keyboard.press("Escape")
            expect(page.locator("#reference-drawer")).to_be_hidden()

            answer_group(exercise_nav=(part == 1))
            button("Save group 1 & continue").click()
            expect(page.locator(".sq-pill").first).to_contain_text("5")
            # Browser Back cannot reopen submitted Group 1
            if part == 1:
                page.go_back()
                page.goto(origin + "/s/" + created["url"].split("/s/")[1])
                expect(page.locator(".sq-pill").first).to_contain_text("5")
            answer_group()
            button("Save & meet the tutor").click()

            # Tutor intro shows exact final labels
            for lbl in FINAL_LABELS:
                expect(page.locator(".tutor").get_by_text(lbl, exact=True)).to_be_visible()
            button("Start practice 1").click()

            # Practice 1: all 4 tutor level controls remain visible even after opening long hints
            tutor = page.locator(".tutor")
            expect(tutor.locator(".level")).to_have_count(4)
            answer_all()
            opened = (1, 2, 3) if mode == "system" else (4, 2)
            for lvl in opened:
                page.get_by_role("button", name=re.compile(rf"^Level {lvl}: .*Open$")).click()
                expect(tutor.get_by_text(HINT_TEXT.format(level=lvl, domain=domain, exercise=1), exact=True)).to_be_visible()
                for card in tutor.locator(".level").all():
                    expect(card).to_be_in_viewport()
            button("Save & start practice 2").click()
            answer_all()
            button("Save & continue").click()

            page.locator('input[name="predicted_correct"][value="5"]').check()
            button("Save & start the final check").click()
            answer_group()
            button("Save group 1 & continue").click()
            answer_group()
            button("Save & finish this part").click()

            ratings = page.get_by_role("radiogroup")
            expect(ratings).to_have_count(8)
            for group in ratings.all():
                group.get_by_role("radio", name=re.compile(r": 4$")).check()
            if part == 1:
                button("Continue").click()
                button("Begin Part 2").click()
            else:
                button("Save & continue").click()

        button("Continue").click()
        button("Finish the session").click()
        expect(page.get_by_role("heading", name="Session complete", exact=True)).to_be_visible()

        assert not errors
        for payload in payloads:
            assert not re.search(r'"(correctOptionId|objective_keys|step_results|reference_blanks|score|answer)"\s*:', payload)


def test_v3_navigation_expiry_preserves_unviewed_and_edited_answers(tmp_path_factory, browser):  # noqa: F811
    """1->3->1, change B->C, leave 3 blank, expire naturally without ever viewing Q2 or Q4 on real Stage 2 banks."""
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    root = tmp_path_factory.mktemp("visual_v3_expiry")
    banks = ROOT / "content" / "visual"
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "visual-mcq-v3",
        "STUDY_CONTENT_DIR": str(banks),
        "DB_PATH": str(root / "expiry.db"),
        "ADMIN_PIN": PIN,
        "TIME_SCALE": "0.04",  # 120s * 0.04 = 4.8s per assessment group
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                httpx.get(f"{origin}/api/health").raise_for_status()
                break
            except httpx.TransportError:
                time.sleep(0.1)
        else:
            pytest.fail("Expiry visual-mcq-v3 server did not start.")

        with httpx.Client(base_url=origin, timeout=30) as api, browser.new_context(
            viewport={"width": 1280, "height": 720}
        ) as context:
            context.set_default_timeout(12_000)
            api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
            created = api.post("/api/admin/sessions", json={"order_letter": "A", "rotation": 0, "is_pilot": True}).raise_for_status().json()
            tok = created["url"].split("/s/")[1]
            # Advance to pre_test group 1 via API
            st = api.get(f"/api/session/{tok}/state").raise_for_status().json()
            while st["step"]["type"] != "pre_test":
                t = st["step"]["type"]
                data = {
                    "consent": {"agreed": True},
                    "background": {"prior_exposure": "no", "know_image-processing": "never_heard", "know_topography": "never_heard"},
                    "reference_intro": {"ready": True, "lesson_motion": {}},
                }.get(t, {})
                st = api.post(f"/api/session/{tok}/submit", json={"step_index": st["step"]["index"], "data": data}).raise_for_status().json()
            pre1_step = st["step"]["index"]

            page = context.new_page()
            page.goto(f"{origin}/s/{tok}")
            expect(page.locator(".sq-pill")).to_have_count(4)
            # Q1: choose B -> jump to Q3 (leave blank) -> back to Q1 -> change B->C -> wait for natural expiry
            page.locator('.sq-options label:has(input[value="B"])').click()
            page.locator(".sq-pill").nth(2).click()
            expect(page.locator(".sq-pill").nth(2)).to_have_attribute("aria-current", "step")
            page.locator(".sq-pill").nth(0).click()
            page.locator('.sq-options label:has(input[value="C"])').click()
            expect(page.locator('.sq-options input[value="C"]')).to_be_checked()

            # Wait for natural timeout to advance automatically to Group 2 (pill starts at 5)
            expect(page.locator(".sq-pill").first).to_contain_text("5", timeout=15_000)

            dump = api.get("/api/admin/export/dump.json").raise_for_status().json()
            assert dump["measurement_version"] == "visual-block-metrics-v3"
            attempts = [a for a in dump["attempts"] if a["step_index"] == pre1_step]
            assert len(attempts) == 1
            assert attempts[0]["submit_reason"] == "timeout"
            assert attempts[0]["answers"] == ["C", "", "", ""]

            qviews = [e for e in dump["events"] if e["step_index"] == pre1_step and e["type"] == "question_viewed"]
            viewed_indices = [e["payload"]["index"] for e in qviews]
            assert viewed_indices == [0, 2, 0]
            assert 1 not in viewed_indices and 3 not in viewed_indices
            assert [e["payload"]["visit"] for e in qviews] == [1, 1, 2]
            assert [e["payload"]["trigger"] for e in qviews] == ["initial", "jump", "jump"]

            changes = [e for e in dump["events"] if e["step_index"] == pre1_step and e["type"] == "blank_changed"]
            assert [(e["payload"]["index"], e["payload"]["value"]) for e in changes] == [(0, "B"), (0, "C")]
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_kit_renders_both_visual_domains(visual_server, browser):  # noqa: F811
    origin, banks = visual_server
    with browser.new_context(viewport={"width": 1280, "height": 720}) as context:
        context.set_default_timeout(8_000)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(origin + "/kit")

        for bank_name, kind_name in (("image-processing.json", "image"), ("topography.json", "terrain")):
            page.locator('input[type="file"][accept*="json"]').set_input_files(str(banks / bank_name))
            expect(page.locator(".lesson-text")).to_be_visible()
            page.get_by_role("button", name="Check page").click()
            expect(page.locator(".sq-pill")).to_have_count(4)
            page.locator(".sq-pill").nth(2).click()
            expect(page.locator(".sq-pill").nth(2)).to_have_attribute("aria-current", "step")
            page.get_by_role("button", name="Content checks").click()
            expect(page.locator(".kit-checks li.ok", has_text=f"Scene kind {kind_name} has a renderer")).to_be_visible()
            expect(page.locator(".kit-checks li.fail")).to_have_count(0)
            page.get_by_role("button", name="Practice").click()
            expect(page.locator(".tutor .level")).to_have_count(4)
            expect(page.locator(".tutor").get_by_text("Show me the method", exact=True)).to_be_visible()
            page.get_by_role("radio", name="Any level").click()
            page.get_by_role("button", name=re.compile(r"^Level 2: Show me the method")).click()
            expect(page.locator(".hint-figure.example")).to_be_visible()

        assert not errors
