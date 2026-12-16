# SPEC – "Who Controls the Help?" experiment app

`paper-aligned-v1` follows §2.6 and Figure 1 of the agreed paper. The historical decisions in
[SPEC_CHANGES_v2.md](SPEC_CHANGES_v2.md) and [SPEC_CHANGES_v3.md](SPEC_CHANGES_v3.md) that conflict
with this protocol are superseded. The local networking, common problem layout and integrity logging
are carried forward.

The candidate includes a timing amendment after pilots P01 and P02, who timed out on 8/16 and 15/16
problems: longer problem timers (§4) and a 30-second hint interval in the system-controlled condition
only (§6). As in the paper, the learner can request any level at any time. The paper sets no timers.

## 1. Study design

Each participant completes three blocks, each on a different Python subtopic (two pointers, sliding
window and prefix sums). Version order and topic assignment are counterbalanced (§5).

| Paper measure or condition | Implementation |
|---|---|
| Prior knowledge | One timed, unaided `pre_test` in each block. |
| Answer-first baseline | First help request shows the full solution (stored level 4). Further help levels are unavailable. |
| System-controlled hints | Each request reveals the next eligible stored level, 1 → 2 → 3 → 4. The first is immediate. Later requests are spaced by 30 seconds (§6). |
| Learner-controlled hints | Choose any level at any time, in any order, with no waiting interval (§6). Both progressive conditions read the same content. |
| Learning gain | Post-test percentage minus the pre-test percentage for the block. Since the pilot amendment of 16 Dec 2026 each block has one new, unaided post-test (earlier builds: the mean of two). |
| Full-solution exposure | Share of training problems where level 4 was revealed. |
| Perceived learning | Integer percentage predicted immediately before the post-test. The gap is predicted minus actual post-test percentage. |
| Perceived choice and manipulation check | Seven adapted IMI statements and a separate manipulation check, all rated 1–7 (§9). |
| Help-seeking | The same event records help in every condition, including level shown, problem and timestamps (§10). |

Help is optional throughout training. The tutor uses the existing stored content in each condition. The
provenance of the hints awaits confirmation from the team.

## 2. App and scope

The local web app runs the study flow, scores problems, stores raw records and gives the experimenter
a page for session creation and review. Participants complete Python functions in a code skeleton with
four editable blanks. The Run button shows output on the visible example. Submission and timeout give
no correctness feedback.

## 3. Stack and local setup

Python 3.11+, FastAPI, SQLModel and SQLite. React, TypeScript and Vite share one CSS layout across all
conditions. See the [README](README.md) for startup and verification commands.

### 3.1 Launcher and local network

`run.py` serves the built frontend and API on port 8000. Use `--host 127.0.0.1` for local tests. The
experimenter page is local by default (`ALLOW_REMOTE_ADMIN=false`). It displays the participant URL
with the server's LAN address.

### 3.2 Participant interface

The header shows the part, phase, timer and progress. Every timed step uses the same problem
interface with inline blanks, Run on the example, and Submit. Training adds the tutor panel on the
right. The layout stacks on narrower screens. The pre-test, post-test and tutorial use the centred
problem layout. The countdown shows warning labels below 30 and 10 seconds. With empty blanks, an
early submission asks for confirmation. Tab moves between blanks and Ctrl+Enter runs the example.
The tutor's controls vary by condition, while the panel and cards share the same design.

## 4. Session flow

```
consent → background → tutorial
block 1: pre_test → version_intro → training × 2 → prediction → post_test × 2 → questionnaire
block 2: same
break
block 3: same
debrief → done
```

After the background answers, the background step shows a "How this session works" guide (`guide` in
`content/texts.json`), the same for every participant. The answers are sent when the participant leaves the guide,
so the guide is not a step of its own and the tutorial timer starts after it.

Before the tutorial, participants can return from the guide to their unsent background answers and
reopen the study information. Tutor introductions can show the general workspace instructions for
the current part. Predictions and questionnaires can be reviewed and edited up to final submission.
The current form draft survives refresh in the same browser tab. These views stay within the
current server step. A bookmarked URL or browser Back always loads the current step, with its
original deadline if timed. Completed steps and earlier tutor conditions cannot be reopened.

The backend stores the 27-step plan on creation (30 steps before the 16 Dec 2026 amendment). Each attempt stores the problem role `tutorial`,
`pre`, `train` or `post`. The tutorial, pre-test and each post-test problem last 180 seconds. Each training
problem lasts 240 seconds. The 120-second break is advisory. These replace the 120 and 180 seconds of
the first pilots; the pre-test and post-test keep the same limit so that the learning gain stays comparable. `TIME_SCALE` scales these durations.

The server checks whether an edit, Run, help request or submission is in time while processing it
under the session lock. At the deadline the server rejects additional draft edits, Run and help for that
step. A manual submission received in time uses its four raw blanks. A timeout uses the latest
draft edits saved before the deadline. The attempt time is capped at the deadline, while the submit
event records when the server finalized it. A browser refresh or late submit finalizes an expired problem
once. It starts the next step when the server processes that request. The client timer never grants extra
time. Edits still in transit or unsent when the deadline passes can be lost. Within the current step,
same-tab refresh can recover edits from browser session storage before the deadline.

### 4.1 Screenshot and copy protection

All timed problem screens use the same copy/paste deterrents, focus overlay, fullscreen prompt and
participant-code watermark. Focus losses are logged throughout the session. The deadline continues
while the problem is covered. PrintScreen handling is best-effort and records a key event when the
browser receives it. The experimenter already has counters and a flag for extended time away during
the post-test. A web page cannot detect screenshots taken outside the browser or with another device.

## 5. Counterbalancing

Six version orders (from our design):

| Order | Block 1 | Block 2 | Block 3 |
|---|---|---|---|
| A | answer_first | system | learner |
| B | answer_first | learner | system |
| C | system | answer_first | learner |
| D | system | learner | answer_first |
| E | learner | answer_first | system |
| F | learner | system | answer_first |

Subtopic per block position is rotated:
- base subtopic order `[two_pointers, sliding_window, prefix_sums]`
- `rotation r` shifts it left by r (r=1 → `[sliding_window, prefix_sums, two_pointers]`).

Default assignment for participant number `n` (1-based):
- `order = "ABCDEF"[(n - 1) % 6]`
- `rotation = ((n - 1) // 6) % 3`

Implement this in **one pure function** `assign(n) -> (order_letter, rotation, [(version, subtopic) x3])` in `backend/counterbalance.py`, with tests proving:
- for n = 1..6, each version appears exactly twice in each block position, and each version is paired with each subtopic exactly twice;
- for n = 1..18, each subtopic appears exactly 6 times in each block position.

The experimenter can override order/rotation on the admin page **before** the session starts.

---

## 6. Tutor panel (training steps only)

The `Tutor` panel reads the four predefined hint levels for the current training problem from
`content/problems.json`. Level 4 is exactly the completed reference solution. `answer_first` and
`system` share a single Ask button. The first request in `answer_first` immediately reveals level 4.
In `system`, the first request immediately reveals level 1 and later requests stay in order.
In `learner`, the first request and later eligible requests can select any unrevealed level.

The amendment gives participants 30 seconds to work with a hint before another level can
be revealed in `system`. `HINT_COOLDOWN_CONDITIONS` in `.env` sets which conditions wait (`system`, `system,learner` or `none`); the choice is recorded per session. `learner` has no interval: any level can be revealed at any time (paper §2.6).
The first pilots also applied the interval to `learner`; their provenance records that policy. The interval scales with `TIME_SCALE` and starts from the last
successful revelation's server timestamp on the current exercise. The server checks availability
and records the next revelation in one write transaction. Refresh restores the previously revealed
hints and remaining wait, and repeat requests for those levels return the saved hints. Eligibility
requires only elapsed time, and each eligible new revelation still requires a request. The exercise
clock continues through the wait. The next exercise starts with its first hint immediately available.
This amendment may change help uptake and the chance to reach a full solution before time expires.
Level 4 stays reachable after 90 seconds of a 240-second training problem.

## 7. Problems and content

### 7.1 Format
Each problem is a Python function with **exactly 4 blanks**. Each blank is one solution step and is worth 25%. Blanks are rendered as inline text inputs inside a monospace code block (Tab moves to the next blank). There is a **Run** button that runs the participant's completed code on the visible example only and shows the output or the error (truncated to 500 chars).

`content/problems.json` schema (one object per problem):

```json
{
  "id": "sw_pre",
  "subtopic": "sliding_window",
  "role": "pre",
  "title": "Highest total steps",
  "statement": "Given a list of daily step counts and k, return the highest total number of steps over k consecutive days. Use a single pass over the list.",
  "function_name": "max_steps",
  "skeleton": "def max_steps(steps, k):\n    total = {{0}}\n    best = total\n    for i in {{1}}:\n        total = {{2}}\n        best = {{3}}\n    return best\n",
  "reference_blanks": ["sum(steps[:k])", "range(k, len(steps))", "total + steps[i] - steps[i - k]", "max(best, total)"],
  "example": {"args": [[3, 8, 2, 9, 4, 1], 2], "expected": 13},
  "tests": [
    {"args": [[3, 8, 2, 9, 4, 1], 2], "expected": 13},
    {"args": [[1, 2, 3], 3], "expected": 6},
    {"args": [[5, 1, 1, 5], 1], "expected": 5},
    {"args": [[2, 9, 1, 1, 8, 8], 2], "expected": 16}
  ],
  "hints": null,
  "review_status": "draft"
}
```

- `role` ∈ `pre | train | post | tutorial`.
- `hints` is required for `train` problems: `{"1": "...", "2": "...", "3": "...", "4": "..."}` where level 4 is the full completed code. `null` otherwise.
- `review_status: "draft"` on everything you write; the team will review and switch to `"reviewed"`.
- Each blank must be a meaningful step of the technique (never a trivial blank like `return result`). 8–16 hidden tests per problem, including edge cases (k equal to the list length, no pair found → `None`, single query, etc.).

### 7.2 The 15 study problems + tutorial (examples are verified)

> **Pilot amendment of 16 Dec 2026.** The table below describes the earlier content. The current content
> (`content/problems.json`, 12 study problems + tutorial) has one post-test per topic (`*_post1`; the `*_post2`
> problems were dropped), simpler code scaffolds (one short step per blank, no tuple updates, generator expressions
> or inline conditionals), a new two-pointers post-test (`tp_post1` Best pair within budget), and the prefix-sums
> pre-test and post-test (`ps_pre`, `ps_post1`) as quizzes of four multiple-choice questions (25 points each, scored
> by the answer key). Practice problems stay code with the tutor and offer one optional extra minute.
> See `docs/pilot-amendment-2026-12-16.md`.

The plan uses the existing three pre-tests. See the [content review](docs/content-review.md) for comparability and approval decisions.

Steps that the 4 blanks must cover, per subtopic:
- **Two pointers:** (1) initialise both pointers at the two ends, (2) loop condition `left < right`, (3) the comparison/decision, (4) the pointer move.
- **Sliding window:** (1) sum of the first window, (2) loop range, (3) window update (add new value, remove old one), (4) keep the max / min / count.
- **Prefix sums:** (1) create the prefix array (e.g. `[0] * (len(xs) + 1)`), (2) loop range to fill it, (3) the running-total update, (4) the range-query formula `prefix[j + 1] - prefix[i]` (or the problem's variation).

Indices are 0-based and ranges are inclusive.

| id | Role | Problem | Example | Expected |
|---|---|---|---|---|
| `tp_pre` | pre | In a sorted list of prices, return the two prices that sum exactly to the budget (or `None`). | `([2, 5, 8, 12, 15], 13)` | `(5, 8)` |
| `tp_train1` | train | In a sorted list, return the pair that sums to the target (or `None`). | `([1, 3, 4, 6, 9], 13)` | `(4, 9)` |
| `tp_train2` | train | Return True if the word is a palindrome. | `("level",)` / `("lever",)` | `True` / `False` |
| `tp_post1` | post | In a sorted list of package weights, return the two weights that sum exactly to the truck limit (or `None`). | `([3, 7, 10, 14, 18], 24)` | `(10, 14)` |
| `tp_post2` | post | Return True if the list of numbers reads the same forwards and backwards. | `([1, 4, 7, 4, 1],)` / `([1, 4, 7, 5, 1],)` | `True` / `False` |
| `sw_pre` | pre | Highest total steps over k consecutive days. | `([3, 8, 2, 9, 4, 1], 2)` | `13` |
| `sw_train1` | train | Highest average visits over k consecutive hours (round to 2 decimals). | `([4, 2, 7, 1, 5], 3)` | `4.33` |
| `sw_train2` | train | Count the windows of k hours with at least X visits. | `([4, 2, 7, 1, 5], 2, 8)` | `2` |
| `sw_post1` | post | Highest total rainfall over k consecutive days. | `([5, 0, 12, 3, 8, 1], 3)` | `23` |
| `sw_post2` | post | Lowest total electricity use over k consecutive days. | `([6, 4, 9, 2, 3, 7], 2)` | `5` |
| `ps_pre` | pre | Total sales from day i to day j, for each query. | `([4, 2, 6, 1, 3], [(0, 2), (1, 3)])` | `[12, 9]` |
| `ps_train1` | train | Total expenses from month a to month b, for each query. | `([100, 250, 80, 120, 50], [(1, 3), (0, 4)])` | `[450, 600]` |
| `ps_train2` | train | Average score from position i to j, for each query. | `([12, 15, 9, 18], [(0, 1), (1, 3)])` | `[13.5, 14.0]` |
| `ps_post1` | post | Total rain from day i to day j, for each query. | `([3, 0, 5, 2, 4], [(0, 1), (2, 4)])` | `[3, 11]` |
| `ps_post2` | post | Which of two periods A=(i, j) and B=(i, j) had more visitors? Return `"A"` or `"B"`. | `([10, 20, 5, 15, 30, 10], (0, 2), (3, 5))` | `"B"` |
| `tutorial` | tutorial | Return the largest value of a list (no built-in `max` on the whole list). | `([7, 3, 9, 2],)` | `9` |

Within each subtopic, `post1` has the same structure as `pre`, and `post2` is a variation of the technique.

### 7.3 Content validator
`scripts/validate_content.py` must check, for every problem:
- schema is valid, exactly 4 blanks, `skeleton` placeholders `{{0}}..{{3}}` all present;
- the reference solution passes the example and all tests;
- scoring the reference blanks gives 100, scoring 4 empty blanks gives 0;
- `train` problems have 4 non-empty hints and level 4 equals the completed reference code;
- prints a warning for every problem still in `"draft"`.

It also checks `texts.json`: required sections, the option keys the server accepts, and the perceived-control items
(each with a unique `id`, a non-empty `text` and a boolean `reversed` flag).

---

## 8. Execution and scoring

### 8.1 Running code

The default runner launches a disposable Docker container per batch of test cases. The process uses
a non-root user, a read-only root filesystem, a small temporary filesystem, no network or host bind
mounts, dropped capabilities, and process, memory, CPU, output-file and execution time limits. It uses
a locally installed runner image. An unavailable runner returns HTTP 503. The server keeps the accepted answer snapshot and its
submission time so a retry can finish scoring it.

`CODE_RUNNER=local` runs Python in a temporary directory with limited resources and a reduced
environment for trusted fixtures. This is a subprocess with access to the user's files and network.
The container configuration is a prototype. See the [content review](docs/content-review.md) for
remaining isolation and pilot checks.

### 8.2 Semantic step scoring

`semantic-context-v3` evaluates the four predefined steps in a coherent supported solution
context. In the unscored Largest value tutorial, the loop can visit indices or values directly.
A separate run checks the full submission against hidden cases and direct-oracle inputs.
The automatic score is 25 times the number of credited steps. The
[grading manual](analysis/SCORING_MANUAL.md) and [validation report](analysis/GRADING_VALIDATION.md)
describe the proposed rubric and its limits.

An attempt stores the raw blanks, four step results, automatic score, full-program result and
review flag. Its `attempt_graded` event stores the grading version, selected context and review
reasons. A flagged automatic score is provisional and remains available beside any separately
adjudicated score. When a runner launch or result transport fails, the submission stays pending
with its original answers and submission time. No automatic score is written until retry succeeds.

A score of 100 also counts as a completely solved problem. Use the approved grading policy
before interpreting any score as a study outcome.

---

## 9. Questionnaires

The background form records years of programming, self-rated Python level, prior familiarity with
each technique, and frequency of using AI tools in coursework.

Prediction is submitted as `{"predicted": integer}`. The entry starts empty and the server accepts whole
numbers from 0 to 100 inclusive. The question uses the upcoming two-problem post-test percentage.

The seven adapted IMI Perceived Choice statements in `content/texts.json` reproduce the paper's wording
and order. The API stores raw values under `imi_pc_1` through `imi_pc_7`. In derived scoring, reverse
items 2, 3, 4, 5 and 7 with `8 - raw`, then average the seven values. The separate `manip_check` asks
“How much did the tutor let you decide what to do next?” Each Perceived Choice item uses “not at all
true” to “very true”. The manipulation check uses “not at all” to “completely”. All eight responses
are required. The historical `pc_1` through `pc_3` responses belong to a different instrument.

## 10. Logging

The existing event schema retains server and client timestamps, step, block, problem and payload.
`help_requested` uses `mode`, `level_shown` and a raw `answers` snapshot for every condition. Each
successful first reveal of a level is logged once. `problem_submitted` includes the scored raw answers
and the server's `submit` or `timeout` reason. `prediction_submitted` and `questionnaire_submitted`
retain raw values. See `backend/sessions.py` for the event list.
The help endpoint returns the tutor state, including `cooldown.available_at_ms` and
`cooldown.remaining_ms`. An early request for an eligible new level returns HTTP 429 with
`code=hint_cooldown` and the same state. It creates no exposure event.

## 11. Derived metrics and export integration

The integration branch combines the corrected application and the versioned analysis. The analysis
keeps pilot, synthetic, legacy and study cohorts distinct.

- Group by session and block. Use `pre` and `post` attempt roles to compute the respective scores on
  the same 0–100 scale. Use the actual number of scheduled problems when deciding completeness.
- Derive learning gain as `post_score - pre_score` and calibration as `predicted - post_score`.
- Compute Perceived Choice from the seven raw values and reversal flags. Retain the manipulation check separately.
- Compute help counts, initial help latency, highest revealed level and first-request level-4 events
  from `help_requested` in every corrected condition. Read historic chat and lock events only for their own protocols.
- Carry `protocol_version` and `is_pilot` into exports. Filter analyses by both fields.

## 12. Experimenter page and session records

New records store `protocol_version=paper-aligned-v1` and an explicit `is_pilot` boolean. Check **Pilot
session** or use `scripts/create_session.py --pilot` to mark a full-duration pilot. Scaled timers also
mark the session as a pilot. Metadata is returned by admin and participant APIs and logged in
`session_created`. The app uses a fresh SQLite file by default and rejects a database with
an older schema without modifying it. Earlier records keep their historical status.

Every new session has its own UUID. At creation, the app records the backend commit and frontend
build metadata, canonical SHA-256 hashes of the problems, hints, hidden tests and questionnaires, the
scoring implementation, semantic grader, grading profiles and direct-oracle source digests, and the runner configuration and time limits. It uses
the same loaded content for scoring and participant display, and refuses to resume a session with
a different snapshot. The saved plan has its own digest. A dirty checkout is explicitly marked.
Sessions in the amendment record `session-provenance-v2` and
`runtime.hint_cooldown` with the policy, base and effective millisecond intervals, and affected
conditions. No-cooldown sessions use their original provenance schema and matching release manifest.

The local, authenticated exports include this snapshot in `participants.csv` and `dump.json`. The latter
also carries the plan and the export-time manifest. Historical provenance remains unversioned. Pilot
skips are logged. There is no bulk deletion. Individual withdrawal requires the session UUID and PIN,
and retired display numbers are not reused. See [the experimenter instructions](docs/experimenter-instructions.md).
The completion screen shows the participant code and withdrawal reference with copy controls.

The admin page displays assignment, progress, raw answers, automatic scores, whole-program
correctness and review flags. Assignment overrides and manual step skips stay in the event log.

## 13. Verification

Run the backend tests, content validator, frontend type check and build, and the full-session browser
test against a disposable database. See the [README](README.md) for commands, and the
[content review](docs/content-review.md) for the items to approve before recruitment.
