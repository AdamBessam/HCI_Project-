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


@pytest.mark.parametrize("order,size,reduced,dpr", [
    ("A", (1280, 720), False, 1),
    ("B", (1366, 768), True, 2),
])
def test_visual_v3_journey(visual_server, browser, order, size, reduced, dpr):  # noqa: F811
    origin, _ = visual_server
    with httpx.Client(base_url=origin, timeout=30) as api, browser.new_context(
        viewport={"width": size[0], "height": size[1]},
        device_scale_factor=dpr,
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
                # Q1: "Next question →" is primary blue; early finish is secondary
                expect(page.locator(".sq-foot button.primary")).to_have_text("Next question →")
                expect(page.get_by_role("button", name="Finish group 1 early", exact=True)).to_be_visible()
                # Exercise magnifier on the visual: keyboard zoom + arrow movement + Escape dismiss
                mag_btn = page.locator(".sq-stage .mag-toggle").first
                if mag_btn.count() > 0:
                    mag_btn.click()
                    expect(page.locator(".mag-lens")).to_be_visible()
                    page.keyboard.press("ArrowRight")
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Escape")
                    expect(page.locator(".mag-lens")).to_have_count(0)
                # Select B on Q1; verify it does NOT auto-advance
                page.locator('.sq-options label:has(input[value="B"])').click()
                expect(page.locator('.sq-options input[value="B"]')).to_be_checked()
                expect(page.locator(".sq-pill").nth(0)).to_have_attribute("aria-current", "step")
                # Jump directly to Q3, skip Q2, answer Q3, then go to Q4
                page.locator(".sq-pill").nth(2).click()
                expect(page.locator(".sq-pill").nth(2)).to_have_attribute("aria-current", "step")
                page.locator('.sq-options label:has(input[value="B"])').click()
                button("Next question →").click()
                expect(page.locator(".sq-pill").nth(3)).to_have_attribute("aria-current", "step")
                page.locator('.sq-options label:has(input[value="B"])').click()
                # On Q4 with Q2 unanswered: primary button is "Review question 2 →"; secondary is "Submit group anyway"
                expect(page.locator(".sq-foot button.primary")).to_have_text("Review question 2 →")
                button("Submit group anyway").click()
                expect(page.get_by_role("alertdialog")).to_be_visible()
                page.get_by_role("button", name="Review Q2", exact=True).click()
                expect(page.get_by_role("alertdialog")).to_have_count(0)
                expect(page.locator(".sq-pill").nth(1)).to_have_attribute("aria-current", "step")
                page.locator('.sq-options label:has(input[value="B"])').click()
                # Refresh mid-group: restores active question (Q2) and all 4 saved answers
                page.reload()
                expect(page.locator(".sq-pill").nth(1)).to_have_attribute("aria-current", "step")
                expect(page.locator('.sq-options input[value="B"]')).to_be_checked()
                expect(page.locator(".sq-pill.answered")).to_have_count(4)
                # When all 4 are answered on Q2: primary is still "Next question →" and secondary submit is offered
                expect(page.locator(".sq-foot button.primary")).to_have_text("Next question →")
                expect(page.locator(".sq-foot button.secondary.sq-ready-submit")).to_be_visible()
                # Revise Q1 B->C, jump to Q4 where primary button becomes final group submit
                page.locator(".sq-pill").nth(0).click()
                page.locator('.sq-options label:has(input[value="C"])').click()
                expect(page.locator('.sq-options input[value="C"]')).to_be_checked()
                page.locator(".sq-pill").nth(3).click()
                expect(page.locator(".sq-foot button.primary")).to_have_text("Save group 1 & continue")
                return
            for i in range(4):
                if i > 0:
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
                button("Save ratings & take a break").click()
                expect(page.get_by_role("heading", name="Halfway there", exact=True)).to_be_visible()
                expect(page.locator(".break-clock")).to_be_visible()
                # Reload on the break step keeps the break screen and never resets to ratings
                page.reload()
                expect(page.get_by_role("heading", name="Halfway there", exact=True)).to_be_visible()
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

            # Advance to halfway break and verify countdown hits 00:00 WITHOUT auto-advancing
            st = api.get(f"/api/session/{tok}/state").raise_for_status().json()
            while st["step"]["type"] != "break":
                t = st["step"]["type"]
                if st.get("problem"):
                    body = {"step_index": st["step"]["index"], "answers": ["A"] * len(st["problem"]["questions"])}
                else:
                    data = {
                        "reference_intro": {"ready": True, "lesson_motion": {}},
                        "prediction": {"predicted_correct": 5},
                        "questionnaire": {**{f"imi_pc_{i}": 4 for i in range(1, 8)}, "manip_check": 4},
                    }.get(t, {})
                    body = {"step_index": st["step"]["index"], "data": data}
                st = api.post(f"/api/session/{tok}/submit", json=body).raise_for_status().json()

            page.goto(f"{origin}/s/{tok}")
            expect(page.get_by_role("heading", name="Halfway there", exact=True)).to_be_visible()
            # Wait for 4.8s break countdown to reach 00:00 and display neutral readiness message
            expect(page.locator(".break-clock")).to_have_text("00:00", timeout=12_000)
            expect(page.locator(".break-caption")).to_contain_text("Ready when you are")
            # Stay 1.5s past zero to prove NO automatic advancement happens
            page.wait_for_timeout(1500)
            expect(page.get_by_role("heading", name="Halfway there", exact=True)).to_be_visible()
            page.get_by_role("button", name="Begin Part 2", exact=True).click()
            expect(page.locator(".lesson-text")).to_be_visible()
            # Confirm break_ended recorded duration and exceeded_suggested=True
            dump2 = api.get("/api/admin/export/dump.json").raise_for_status().json()
            ended = [e for e in dump2["events"] if e["type"] == "break_ended"]
            assert len(ended) == 1
            assert ended[0]["payload"]["exceeded_suggested"] is True
            assert ended[0]["payload"]["duration_s"] >= 4.0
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


def test_magnifier_updates_across_same_size_exhibits_and_frames(tmp_path_factory, browser):  # noqa: F811
    """Verify magnifier initial keyboard draw, same-size exhibit switching, and pinned frame updates on real banks."""
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    root = tmp_path_factory.mktemp("visual_v3_mag_switch")
    banks = ROOT / "content" / "visual"
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "visual-mcq-v3",
        "STUDY_CONTENT_DIR": str(banks),
        "DB_PATH": str(root / "mag.db"),
        "ADMIN_PIN": PIN,
        "TIME_SCALE": "1",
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
            pytest.fail("Magnifier test server did not start.")

        def sample_lens(page):
            return page.evaluate(
                """() => {
                    const c = document.querySelector('.mag-lens canvas');
                    if (!c || !c.width || !c.height) return null;
                    const ctx = c.getContext('2d');
                    const d = ctx.getImageData(0, 0, c.width, c.height).data;
                    const mid = ((Math.floor(c.height / 2) * c.width) + Math.floor(c.width / 2)) * 4;
                    let h = 2166136261;
                    for (let i = 0; i < d.length; i += 29) {
                        h ^= d[i];
                        h = Math.imul(h, 16777619) >>> 0;
                    }
                    return { alpha: d[mid + 3], hash: h };
                }"""
            )

        with browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=2) as context:
            context.set_default_timeout(10_000)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(origin + "/kit")
            page.locator('input[type="file"][accept*="json"]').set_input_files(str(banks / "image-processing.json"))
            expect(page.locator(".lesson-text")).to_be_visible()

            # Pinned lens on Lesson 7 sequence redraws automatically when advancing frames
            for _ in range(6):
                page.get_by_role("button", name="Next step", exact=True).click()
            pause_btn = page.get_by_role("button", name="Pause", exact=True)
            if pause_btn.count() > 0:
                pause_btn.click()
            img = page.locator(".scene.image.sequence img").first
            expect(img).to_be_visible()
            box = img.bounding_box()
            assert box is not None
            # Empty charcoal gap between photograph and enlargement (x=50%, y=50%) must NOT activate magnifier
            page.mouse.move(box["x"] + box["width"] * 0.50, box["y"] + box["height"] * 0.50)
            expect(page.locator(".mag-lens")).to_have_count(0)
            # Pin inside the valid enlargement region (x=75%, y=50%) and step frame 1 -> frame 2
            page.mouse.move(box["x"] + box["width"] * 0.75, box["y"] + box["height"] * 0.50)
            page.mouse.click(box["x"] + box["width"] * 0.75, box["y"] + box["height"] * 0.50)
            expect(page.locator(".mag-lens")).to_be_visible()
            expect(page.get_by_role("region", name="Magnified view (3x)")).to_contain_text("Pinned")
            page.wait_for_timeout(150)
            s_frame0 = sample_lens(page)
            assert s_frame0 and s_frame0["alpha"] == 255
            page.get_by_role("button", name="Next frame", exact=True).click()
            page.wait_for_timeout(250)
            s_frame1 = sample_lens(page)
            assert s_frame1 and s_frame1["alpha"] == 255 and s_frame1["hash"] != s_frame0["hash"]
            page.keyboard.press("Escape")

            # Check page: initial keyboard toggle on Q1 (before hover) + single hover on same-size Q2
            page.get_by_role("button", name="Check page").click()
            expect(page.locator(".sq-pill")).to_have_count(4)
            page.mouse.move(5, 5)
            page.locator(".sq-stage .mag-toggle").first.click()
            expect(page.locator(".mag-lens")).to_be_visible()
            page.wait_for_timeout(150)
            s_q1 = sample_lens(page)
            assert s_q1 and s_q1["alpha"] == 255
            page.keyboard.press("Escape")

            page.locator(".sq-pill").nth(1).click()
            expect(page.locator(".sq-pill").nth(1)).to_have_attribute("aria-current", "step")
            expect(page.locator(".mag-lens")).to_have_count(0)
            q2_img = page.locator(".sq-stage .scene.image img").first
            expect(q2_img).to_be_visible()
            q2_box = q2_img.bounding_box()
            assert q2_box is not None
            # Empty dark margins around static exhibit ix2.png must NOT activate the magnifier
            page.mouse.move(q2_box["x"] + q2_box["width"] * 0.98, q2_box["y"] + q2_box["height"] * 0.05)
            expect(page.locator(".mag-lens")).to_have_count(0)
            page.mouse.move(q2_box["x"] + q2_box["width"] * 0.98, q2_box["y"] + q2_box["height"] * 0.95)
            expect(page.locator(".mag-lens")).to_have_count(0)
            # Valid photograph region activates on first hover with distinct non-blank pixels
            page.mouse.move(q2_box["x"] + q2_box["width"] * 0.20, q2_box["y"] + q2_box["height"] * 0.50)
            expect(page.locator(".mag-lens")).to_be_visible()
            page.wait_for_timeout(150)
            s_q2 = sample_lens(page)
            assert s_q2 and s_q2["alpha"] == 255 and s_q2["hash"] != s_q1["hash"]
            assert not errors
    finally:
        process.terminate()
        process.wait(timeout=10)


def _make_split_band_png(top_rgb: tuple[int, int, int], bottom_rgb: tuple[int, int, int], w: int = 300, h: int = 200, split_y: int = 120) -> bytes:
    """Create an uncompressed-style valid RGB PNG with distinct top (visual) and bottom (text-zone) bands."""
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    rows = []
    top_row = b"\x00" + bytes(top_rgb) * w
    bot_row = b"\x00" + bytes(bottom_rgb) * w
    for y in range(h):
        rows.append(top_row if y < split_y else bot_row)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"".join(rows))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


@pytest.mark.parametrize("dpr,reduced", [(1, False), (2, True)])
def test_magnifier_excludes_text_and_clips_boundaries(tmp_path_factory, browser, dpr, reduced):  # noqa: F811
    """Regression: text/margins cannot activate magnifier, boundary sampling never leaks excluded band pixels,
    valid visual regions remain magnifiable across DPR 1 and 2, native captions update across frames, keyboard and
    reduced-motion work cleanly, and topography SVG lens excludes explanatory callouts while keeping contour labels.
    """
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    root = tmp_path_factory.mktemp(f"mag_regions_dpr{dpr}_{int(reduced)}")
    banks = root / "banks"
    assets = banks / "assets" / "image-processing"
    assets.mkdir(parents=True)

    # Frame 0: top 60% bright teal (valid visual), bottom 40% bright red (excluded text zone)
    # Frame 1: top 60% bright blue (valid visual), bottom 40% bright red (excluded text zone)
    # Text-only hint card: magnify=False
    (assets / "sample.png").write_bytes(_make_split_band_png((40, 210, 120), (245, 25, 25)))
    (assets / "step2.png").write_bytes(_make_split_band_png((55, 130, 240), (245, 25, 25)))
    (assets / "sol1.png").write_bytes(_make_split_band_png((220, 180, 45), (245, 25, 25)))
    (assets / "sol2.png").write_bytes(_make_split_band_png((200, 90, 220), (245, 25, 25)))

    img_bank = make_image_bank()
    # Two-region static exhibit on Form X Q1: left-top + right-top valid, bottom 40% excluded
    img_bank["forms"]["X"][0]["visual"]["magnify"] = [
        {"x": 0.0, "y": 0.0, "w": 0.48, "h": 0.60, "label": "Left panel"},
        {"x": 0.52, "y": 0.0, "w": 0.48, "h": 0.60, "label": "Right panel"},
    ]
    # Sequence lesson step (index 2): native captions + per-frame magnify (frame 0 top 60%, frame 1 top 60%)
    img_bank["lesson"][2]["visual"]["regions"] = [{"id": "viz", "label": "Visual area", "x": 0.0, "y": 0.0, "w": 1.0, "h": 0.60}]
    img_bank["lesson"][2]["visual"]["magnify"] = [{"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.60, "label": "Visual area"}]
    img_bank["lesson"][2]["options"] = {
        "captions": [
            "Native caption 1: inspect [[region:viz|the visual band]] above.",
            "Native caption 2: updated frame with clean visual evidence.",
        ],
        "frameRegions": [["viz"], []],
    }
    # Practice hint 2 disabled magnifier (text-only schematic card) + hint 4 native captions
    img_bank["training"][0]["hints"]["2"]["visual"] = {
        "kind": "image", "asset": "sample.png", "frames": ["sample.png", "step2.png"], "magnify": False,
    }
    img_bank["training"][0]["hints"]["2"]["play"] = "sequence"
    img_bank["training"][0]["hints"]["2"]["options"] = {"captions": ["Method step 1.", "Method step 2."]}
    img_bank["training"][0]["hints"]["4"]["visual"]["magnify"] = [{"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.60}]
    img_bank["training"][0]["hints"]["4"]["options"] = {"captions": ["Solution frame 1.", "Solution frame 2."]}

    (banks / "image-processing.json").write_text(json.dumps(img_bank), encoding="utf-8")
    topo_bank = make_topo_bank()
    topo_bank["lesson"][1]["play"] = "sync"
    topo_bank["lesson"][1]["visual"]["view"] = "split"
    (banks / "topography.json").write_text(json.dumps(topo_bank), encoding="utf-8")

    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "visual-mcq-v3",
        "STUDY_CONTENT_DIR": str(banks),
        "STUDY_SYNTHETIC": "true",
        "DB_PATH": str(root / "mag_regions.db"),
        "ADMIN_PIN": PIN,
        "TIME_SCALE": "1",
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
            pytest.fail("Magnifier region server did not start.")

        def inspect_lens_pixels(page):
            return page.evaluate(
                """() => {
                    const c = document.querySelector('.mag-lens canvas');
                    if (!c || !c.width || !c.height) return null;
                    const ctx = c.getContext('2d');
                    const d = ctx.getImageData(0, 0, c.width, c.height).data;
                    let redCount = 0, tealCount = 0, blueCount = 0;
                    for (let i = 0; i < d.length; i += 4) {
                        const r = d[i], g = d[i + 1], b = d[i + 2];
                        if (r > 180 && g < 80 && b < 80) redCount++;
                        if (g > 170 && r < 90 && b < 160) tealCount++;
                        if (b > 190 && r < 100) blueCount++;
                    }
                    return { width: c.width, height: c.height, redCount, tealCount, blueCount };
                }"""
            )

        with browser.new_context(
            viewport={"width": 1280, "height": 720},
            device_scale_factor=dpr,
            reduced_motion="reduce" if reduced else "no-preference",
        ) as context:
            context.set_default_timeout(10_000)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))

            # 1. Load image-processing bank in /kit
            page.goto(origin + "/kit")
            page.locator('input[type="file"][accept*="json"]').set_input_files(str(banks / "image-processing.json"))
            expect(page.locator(".lesson-text")).to_be_visible()

            # Navigate to lesson step 3 (sequence with native captions + region-bounded magnifier)
            page.get_by_role("button", name="Next step", exact=True).click()
            page.get_by_role("button", name="Next step", exact=True).click()
            pause_btn = page.get_by_role("button", name="Pause", exact=True)
            if pause_btn.count() > 0:
                pause_btn.click()

            # Under reduced motion, sequence starts at final frame (caption 2); otherwise frame 1 (caption 1).
            caption_el = page.locator(".img-frame-caption")
            expect(caption_el).to_be_visible()
            if reduced:
                expect(caption_el).to_contain_text("Native caption 2")
                # Step from the start to get frame 1 cleanly
                page.get_by_role("button", name="Step from the start", exact=True).click()
                expect(caption_el).to_contain_text("Native caption 1")
            else:
                expect(caption_el).to_contain_text("Native caption 1")

            # Hovering native caption text or heading MUST NOT activate magnifier
            cap_box = caption_el.bounding_box()
            assert cap_box is not None
            page.mouse.move(cap_box["x"] + cap_box["width"] * 0.5, cap_box["y"] + cap_box["height"] * 0.5)
            expect(page.locator(".mag-lens")).to_have_count(0)

            img = page.locator(".scene.image.sequence img").first
            expect(img).to_be_visible()
            ibox = img.bounding_box()
            assert ibox is not None

            # Hovering the excluded bottom text band (y = 80%) MUST NOT activate magnifier
            page.mouse.move(ibox["x"] + ibox["width"] * 0.5, ibox["y"] + ibox["height"] * 0.80)
            expect(page.locator(".mag-lens")).to_have_count(0)
            expect(page.locator(".mag-surface").first).to_have_attribute("data-in-region", "false")

            # Hovering right near the bottom boundary of the valid region (y = 58.5%) activates lens
            # AND MUST NEVER sample a single red pixel from the excluded band below y = 60%!
            page.mouse.move(ibox["x"] + ibox["width"] * 0.5, ibox["y"] + ibox["height"] * 0.585)
            expect(page.locator(".mag-lens")).to_be_visible()
            expect(page.locator(".mag-surface").first).to_have_attribute("data-in-region", "true")
            page.wait_for_timeout(120)
            px = inspect_lens_pixels(page)
            assert px is not None
            assert px["redCount"] == 0, f"Excluded text-band red pixels leaked into lens at DPR={dpr}: {px}"
            assert px["tealCount"] > 500, f"Valid visual pixels missing in lens at DPR={dpr}: {px}"
            assert px["width"] == 196 * dpr

            # Pin lens, step to frame 2, verify caption updates AND pinned lens updates from teal -> blue with 0 red!
            page.mouse.click(ibox["x"] + ibox["width"] * 0.5, ibox["y"] + ibox["height"] * 0.55)
            expect(page.get_by_role("region", name="Magnified view (3x)")).to_be_visible()
            page.get_by_role("button", name="Next frame", exact=True).click()
            expect(caption_el).to_contain_text("Native caption 2")
            page.wait_for_timeout(200)
            px2 = inspect_lens_pixels(page)
            assert px2 is not None
            assert px2["redCount"] == 0, f"Excluded band leaked after frame switch: {px2}"
            assert px2["blueCount"] > 500, f"Pinned lens did not update to frame 2 blue pixels: {px2}"
            page.keyboard.press("Escape")
            expect(page.locator(".mag-lens")).to_have_count(0)

            # 2. Assessment Check Q1: multi-region magnifier (left + right valid, middle gap & bottom excluded)
            page.get_by_role("button", name="Check page").click()
            expect(page.locator(".sq-pill")).to_have_count(4)
            q1_img = page.locator(".sq-stage .scene.image img").first
            expect(q1_img).to_be_visible()
            qbox = q1_img.bounding_box()
            assert qbox is not None
            # Middle excluded gap (x = 50%, y = 30%) and bottom excluded band (x = 25%, y = 80%) must not activate
            page.mouse.move(qbox["x"] + qbox["width"] * 0.50, qbox["y"] + qbox["height"] * 0.30)
            expect(page.locator(".mag-lens")).to_have_count(0)
            page.mouse.move(qbox["x"] + qbox["width"] * 0.25, qbox["y"] + qbox["height"] * 0.80)
            expect(page.locator(".mag-lens")).to_have_count(0)

            # Keyboard toggle opens inside region 0 ("Left panel"), ']' switches to "Right panel", never leaks red
            page.locator(".sq-stage .mag-toggle").first.click()
            region_dialog = page.get_by_role("region", name="Magnified view (3x)")
            expect(region_dialog).to_be_visible()
            expect(region_dialog).to_contain_text("Left panel")
            page.keyboard.press("]")
            expect(region_dialog).to_contain_text("Right panel")
            for _ in range(12):
                page.keyboard.press("ArrowDown")
            page.wait_for_timeout(100)
            px_kb = inspect_lens_pixels(page)
            assert px_kb and px_kb["redCount"] == 0 and px_kb["tealCount"] > 500
            page.keyboard.press("Escape")

            # 3. Practice hints: Level 2 (magnify=False) has NO magnifier controls; Level 4 has native caption + magnifier
            page.get_by_role("button", name="Practice").click()
            page.get_by_role("radio", name="Any level").click()
            page.get_by_role("button", name=re.compile(r"^Level 2: Show me the method")).click()
            expect(page.locator(".tutor-active-hint .img-frame-caption")).to_be_visible()
            expect(page.locator(".tutor-active-hint .mag-toggle")).to_have_count(0)
            page.get_by_role("button", name=re.compile(r"^Level 4: Show me the solution")).click()
            expect(page.locator(".tutor-active-hint .img-frame-caption")).to_be_visible()
            expect(page.locator(".tutor-active-hint .mag-toggle")).to_have_count(1)

            # 4. Content checks pass with zero failures
            page.get_by_role("button", name="Content checks").click()
            expect(page.locator(".kit-checks li.ok", has_text="Magnifier regions and per-frame captions are valid")).to_be_visible()
            expect(page.locator(".kit-checks li.fail")).to_have_count(0)

            # 5. Topography SVG lens strips explanatory [data-mag-exclude="true"] callouts while preserving contour labels
            page.locator('input[type="file"][accept*="json"]').set_input_files(str(banks / "topography.json"))
            page.get_by_role("button", name="Next step", exact=True).click()  # Step 2: play="sync" has valley/ridge fx-notebox
            show_res = page.get_by_role("button", name="Show the result", exact=True)
            if show_res.count() > 0:
                show_res.click()
            expect(page.locator(".tm-svg .fx-notebox")).not_to_have_count(0)
            # Hovering an excluded SVG callout note MUST NOT activate the magnifier
            note_box = page.locator(".tm-svg .fx-notebox").first.bounding_box()
            assert note_box is not None
            page.mouse.move(note_box["x"] + note_box["width"] * 0.5, note_box["y"] + note_box["height"] * 0.5)
            expect(page.locator(".mag-lens")).to_have_count(0)
            # Opening keyboard magnifier renders contour labels inside lens while stripping all excluded callouts
            page.locator(".tm-wrap .mag-toggle").first.click()
            expect(page.locator(".mag-svg-host svg")).to_be_visible()
            expect(page.locator('.mag-svg-host [data-mag-exclude="true"]')).to_have_count(0)
            expect(page.locator(".mag-svg-host .tm-clabel").first).to_be_attached()
            page.keyboard.press("Escape")

            assert not errors
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_topography_drainage_drop_marks_and_tallies(tmp_path_factory, browser):  # noqa: F811
    """Verify terrain.tsx resolves marked drop points (X -> 8 of 8 Lake M, W -> 7 of 7 Lake B) in both tutor modes."""
    if not INDEX_HTML.exists():
        pytest.skip("frontend not built: run npm --prefix frontend run build")
    root = tmp_path_factory.mktemp("topo_drop_tallies")
    banks = ROOT / "content" / "visual"
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "STUDY_PROTOCOL": "visual-mcq-v3",
        "STUDY_CONTENT_DIR": str(banks),
        "DB_PATH": str(root / "topo.db"),
        "ADMIN_PIN": PIN,
        "TIME_SCALE": "1",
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
            pytest.fail("Topography tally server did not start.")

        with httpx.Client(base_url=origin, timeout=30) as api, browser.new_context(
            viewport={"width": 1366, "height": 768}, reduced_motion="reduce"
        ) as context:
            context.set_default_timeout(10_000)
            api.post("/api/admin/login", json={"pin": PIN}).raise_for_status()
            for order in ("C", "D"):
                created = api.post("/api/admin/sessions", json={"order_letter": order, "rotation": 0, "is_pilot": True}).raise_for_status().json()
                tok = created["url"].split("/s/")[1]
                st = api.get(f"/api/session/{tok}/state").raise_for_status().json()
                seen_train = 0
                while not (st["step"]["type"] == "training" and seen_train == 2):
                    t = st["step"]["type"]
                    if st.get("problem"):
                        body = {"step_index": st["step"]["index"], "answers": ["A"] * len(st["problem"]["questions"])}
                    else:
                        data = {
                            "consent": {"agreed": True},
                            "background": {"prior_exposure": "no", "know_image-processing": "heard", "know_topography": "heard"},
                            "reference_intro": {"ready": True, "lesson_motion": {}},
                        }.get(t, {})
                        body = {"step_index": st["step"]["index"], "data": data}
                    st = api.post(f"/api/session/{tok}/submit", json=body).raise_for_status().json()
                    if st["step"]["type"] == "training":
                        seen_train += 1

                page = context.new_page()
                page.goto(f"{origin}/s/{tok}")
                levels = [1, 2, 3, 4] if order == "C" else [4, 3]
                for level in levels:
                    page.get_by_role("button", name=re.compile(rf"^Level {level}: .*Open$")).click()
                    expect(page.locator(f"#hint-{level}.expanded")).to_be_visible()
                    if level in (3, 4):
                        panel = page.locator(".tutor-active-hint")
                        tally = panel.locator(".tm-tally")
                        expect(tally).to_be_visible()
                        show_res = panel.get_by_role("button", name="Show the result", exact=True)
                        if show_res.count() > 0:
                            show_res.click()
                        txt = tally.inner_text()
                        if level == 3:
                            assert "8 of 8" in txt and "Lake M" in txt, f"Order {order} L3 unexpected tally: {txt}"
                        else:
                            assert "7 of 7" in txt and "Lake B" in txt, f"Order {order} L4 unexpected tally: {txt}"
                page.close()

            # Verify Topography Lesson 6 (climb) simultaneous profiles at end & meaningful completed manual stepping
            page = context.new_page()
            page.goto(origin + "/kit")
            page.locator('input[type="file"][accept*="json"]').set_input_files(str(banks / "topography.json"))
            for _ in range(5):
                page.get_by_role("button", name="Next step", exact=True).click()
            # Under reduced motion, Lesson 6 starts at completed simultaneous comparison of High and Low
            expect(page.locator(".tm-profile.compare")).to_be_visible()
            expect(page.locator('.pf-compare-series[data-route="High"] .pf-line.r1')).to_have_count(1)
            expect(page.locator('.pf-compare-series[data-route="Low"] .pf-line.r2')).to_have_count(1)
            expect(page.locator(".pf-x.up.r1")).to_have_count(3)
            expect(page.locator(".pf-x.up.r2")).to_have_count(6)
            # Step from the start -> Route High 100% completed (not an empty stub)
            page.get_by_role("button", name="Step from the start", exact=True).click()
            expect(page.locator(".tm-profile.compare")).to_have_count(0)
            expect(page.locator(".pf-line.r1")).to_have_count(1)
            expect(page.locator(".pf-x.up")).to_have_count(3)
            # Next route -> Route Low 100% completed (not an empty stub)
            page.get_by_role("button", name="Next route", exact=True).click()
            expect(page.locator(".tm-profile.compare")).to_have_count(0)
            expect(page.locator(".pf-line.r2")).to_have_count(1)
            expect(page.locator(".pf-x.up")).to_have_count(6)
            # Next route -> back to simultaneous comparison
            page.get_by_role("button", name="Next route", exact=True).click()
            expect(page.locator(".tm-profile.compare")).to_be_visible()
            page.close()

            # Verify Topography Lesson 4 (spacing): western gentle span x=1005..1405 at y=1250,
            # strict monotonic ascent crossing +700 and +750 in order, steep east 7 crossings,
            # and non-overlapping map + profile labels across 1280x720, 1366x768, and 1440x900.
            tmath_bundle = root / "terrainMath.cjs"
            subprocess.run(
                [
                    str(ROOT / "frontend" / "node_modules" / ".bin" / "esbuild"),
                    str(ROOT / "frontend" / "src" / "visuals" / "kinds" / "terrainMath.ts"),
                    "--bundle",
                    "--platform=node",
                    f"--outfile={tmath_bundle}",
                ],
                check=True,
                capture_output=True,
            )

            for vw, vh in ((1280, 720), (1366, 768), (1440, 900)):
                with browser.new_context(viewport={"width": vw, "height": vh}, reduced_motion="reduce") as vctx:
                    vctx.set_default_timeout(10_000)
                    vpage = vctx.new_page()
                    vpage.goto(origin + "/kit")
                    vpage.locator('input[type="file"][accept*="json"]').set_input_files(str(banks / "topography.json"))
                    for _ in range(3):
                        vpage.get_by_role("button", name="Next step", exact=True).click()
                    expect(vpage.locator('.tm-svg path[data-section-span="gentle"]')).to_have_count(1)
                    expect(vpage.locator('.tm-svg path[data-section-span="steep"]')).to_have_count(1)

                    g_coords = vpage.locator('.tm-svg path[data-section-span="gentle"]').get_attribute("data-section-coords")
                    s_coords = vpage.locator('.tm-svg path[data-section-span="steep"]').get_attribute("data-section-coords")
                    assert g_coords is not None and s_coords is not None
                    gx0, gy0 = (float(v) for v in g_coords.split(":")[0].split(","))
                    gx1, gy1 = (float(v) for v in g_coords.split(":")[1].split(","))
                    sx0, sy0 = (float(v) for v in s_coords.split(":")[0].split(","))
                    sx1, sy1 = (float(v) for v in s_coords.split(":")[1].split(","))
                    assert abs(gx0 - 1005.0) <= 5.0 and abs(gx1 - 1405.0) <= 5.0
                    assert abs(gy0 - 1250.0) < 1.0 and abs(gy1 - 1250.0) < 1.0
                    assert abs((gx1 - gx0) - 400.0) <= 1.0
                    assert gx1 < 1800.0 < sx0 < sx1  # strictly on western slope, never crossing summit

                    if vw == 1366:
                        # Independently evaluate elevation progression & contour crossings via terrainMath.ts
                        node_script = f"""
const fs = require("fs");
const tm = require({json.dumps(str(tmath_bundle))});
const topo = JSON.parse(fs.readFileSync({json.dumps(str(banks / "topography.json"))}, "utf8"));
const step4 = topo.lesson.find((s) => s.id === "spacing");
const L = tm.buildLand(step4.visual);
const seg = step4.visual.lessonMarks.section;
const full = tm.sampleProfile(L.h, tm.sampleStraight(seg[0], seg[1], 12));
const peak = full.reduce((a, b) => (b.z > a.z ? b : a), full[0]);
const evalSpan = (x0, x1, y) => {{
  const prof = tm.sampleProfile(L.h, tm.sampleStraight([x0, y], [x1, y], 10));
  const monoUp = prof.every((p, i) => i === 0 || p.z > prof[i - 1].z);
  const xs = tm.crossings(prof, L.interval).map((c) => (c.dir > 0 ? "+" : "-") + c.level);
  return {{ z0: prof[0].z, z1: prof[prof.length - 1].z, monoUp, xs }};
}};
console.log(JSON.stringify({{
  peakX: peak.x,
  gentle: evalSpan({gx0}, {gx1}, {gy0}),
  steep: evalSpan({sx0}, {sx1}, {sy0}),
}}));
"""
                        out = subprocess.run(["node", "-e", node_script], check=True, capture_output=True, text=True)
                        metrics = json.loads(out.stdout)
                        assert gx1 < metrics["peakX"] - 500.0
                        assert metrics["gentle"]["monoUp"] is True
                        assert 670.0 < metrics["gentle"]["z0"] < 685.0
                        assert 755.0 < metrics["gentle"]["z1"] < 770.0
                        assert metrics["gentle"]["xs"] == ["+700", "+750"]
                        assert len(metrics["steep"]["xs"]) == 7

                    # Verify labels show 2 lines vs 7 lines and have clear non-overlapping boxes on map & profile
                    vpage.wait_for_timeout(150)
                    g_prof = vpage.locator('.pf text.pf-marklab[data-section-span="gentle"]')
                    s_prof = vpage.locator('.pf text.pf-marklab[data-section-span="steep"]')
                    expect(g_prof).to_have_text("400 m gentle (2 lines)")
                    expect(s_prof).to_have_text("400 m steep (7 lines)")
                    gp_box = g_prof.bounding_box()
                    sp_box = s_prof.bounding_box()
                    pf_box = vpage.locator(".pf").bounding_box()
                    assert gp_box and sp_box and pf_box
                    assert gp_box["x"] + gp_box["width"] + 8 < sp_box["x"], f"Profile labels overlap at {vw}x{vh}: {gp_box} vs {sp_box}"
                    assert sp_box["x"] + sp_box["width"] <= pf_box["x"] + pf_box["width"] + 1, f"Steep label clipped at {vw}x{vh}"

                    gm_box = vpage.locator('.tm-svg g.fx-notebox[data-section-span="gentle"]').bounding_box()
                    sm_box = vpage.locator('.tm-svg g.fx-notebox[data-section-span="steep"]').bounding_box()
                    assert gm_box and sm_box
                    assert gm_box["x"] + gm_box["width"] + 8 < sm_box["x"], f"Map labels overlap at {vw}x{vh}: {gm_box} vs {sm_box}"
                    vpage.close()
    finally:
        process.terminate()
        process.wait(timeout=10)
