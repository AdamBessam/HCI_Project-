# Participant experience

The redesign starts from the accepted main commit `c6fb66c` and incorporates the guide from PR #11.
The participant screens use the original charcoal surfaces, warm white accent, fonts, controls,
syntax colours and study layout. The header uses the original breadcrumb, countdown and progress
line, with a phase line-up where there is room. The original interface and Agent C’s 1366 × 768 walkthrough were reviewed from consent through
completion. The walkthrough identified unannounced timed transitions and example output below the
fold. Its scripted timings and scores do not estimate human performance.

| Stage | Design decision | Possible effect to check in the pilot |
| --- | --- | --- |
| Consent and setup | Show the session route first. Group the existing consent disclosures by purpose and keep withdrawal details visible on request. The decline action ends the local interaction without sending a consent response. | Check that students know how participation, stopping and withdrawal work. Consent and debrief still contain pending terms. |
| Background and guide | Keep the questionnaire and answer values. Use the existing background step to review the setup guide before starting the tutorial. The participant can return to their unsent background answers from the guide. | Reading the guide adds time before the tutorial. It could also reduce first-test friction by teaching basic editor and input conventions. |
| Timed transitions | Show the part, phase, and exercise position. Name the next action and tell participants when it starts a clock. Adjacent timed steps still advance immediately on the same server transition. | Advance notice could reduce lost time at the beginning of a task. There is no new readiness pause, task preview or client timer reset. |
| Programming workspace | Reserve one region for output and submission. At laptop sizes, the editor can scroll within the workspace while the timer and controls stay visible. Long input wraps in the editable blank. Use text for draft, retry, saved and timeout states. | Reduced scrolling and clearer feedback could affect task completion and time on screen. Run still executes only the public example, and the exercise and grading assets stay fixed. |
| Tutor | Use one panel design and one static, non-programming example for the three introductions. Live controls state what they reveal. | Discoverability and wording can change help uptake even when the reveal policy stays fixed. Check that the neutral examples and controls are equally clear. |
| Measures and completion | Explain that the prediction concerns the average of two four-step exercise scores. Preserve the 0–100 entry without a default. Align the seven IMI items and keep their original order, anchors and separate final item. Explain that the break waits for the participant and confirm completion after saving. | The scoring explanation can change calibration. Check how students interpret the prediction and questionnaire in the pilot before freezing the wording. |

The browser uses the same server plan, clock, attempt and response endpoints, and saved-state
recovery. The draft indicator confirms a server save only when all events in its batch were
acknowledged. The event names, payloads, and posting cadence stay the same. The same background
response starts the tutorial. Returning from the guide or study information keeps the background
answers. Refresh restores the current form's draft in the same tab and returns to the editable view.
Tutor introductions can reopen neutral workspace instructions within that introduction. The
prediction and questionnaire each have a review view before the final save. In-stage review adds
reading or reconsideration time within existing untimed stages. Timed steps still start immediately
after confirmation. Browser history and bookmarks load the current server step and clock, with no
access to completed exercises or submitted responses. Session help explains how to stop and where
to ask for assistance.

The wording and interface are part of the treatment. A clean rehearsal and a new release manifest
are required before pooling data from this build. The prior manifest still describes its original
build. Its text fixture is archived under `analysis/grading_fixtures/semantic-context-v1-texts.json`
for regression tests that use the historical manifest. This branch is for design review and disposable testing while study materials await approval.

For a separate screenshot run, build the frontend and run
`.venv/bin/python scripts/take_screenshots.py --out /path/to/disposable-evidence`. The script starts
its own local server and database and captures 1280 × 720, 1366 × 768 and 1440 × 900. Screenshots
can show exercises and should stay with the study team. A Docker browser regression can inject one
recoverable grading failure by setting `E2E_GRADING_OUTAGE=1` with `E2E_CODE_RUNNER=docker`.
