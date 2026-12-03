# SPEC – "Who Controls the Help?" experiment app

This file is the single source of truth for the app. Read it fully before writing code.
If something is not in this spec, choose the simplest option and write it down in `PLAN.md` under "Decisions".

---

## 1. Context (why this app exists)

We are a team of 6 Ensimag students running an HCI lab study.

**Research question:** How does *who controls the hint level* of an AI tutor affect what students can do *without AI* afterwards?

We compare 3 versions of the same tutor. The hints are identical in all versions; only who decides which hint is shown changes:

| Version id | Name in the paper | Behaviour |
|---|---|---|
| `answer_first` | Answer-first (baseline) | The first help request shows the full solution (level 4). |
| `system` | System-controlled hints | Each help request reveals only the next level, in order 1 → 2 → 3 → 4. No skipping. |
| `learner` | Learner-controlled hints | All 4 levels are available from the start; the participant opens any level, any time. |

**Design:** within-subjects. Each participant does 3 blocks, one per version, each block on a different subtopic (two pointers, sliding window, prefix sums). Learning is measured as **post-test score − pre-test score**, where tests are solved **without** the tutor.

Research sub-questions the data must answer:
- **RQ1** Does the learning gain (post − pre) differ between the 3 versions?
- **RQ1.2** Is reaching the full solution during training associated with a lower learning gain?
- **RQ2** Does the gap between predicted score and actual post-test score differ between versions?

---

## 2. What to build

A **local web app** that runs one participant at a time on one laptop, guides them through the whole ~50-minute session, shows the problems and the tutor, enforces time limits, scores answers automatically, logs every action, and exports CSV files for analysis. Plus a small **experimenter page** to create sessions and export data.

### Non-goals (do NOT build)
- No live LLM calls. All hints are pre-written and stored in `content/problems.json` (that is a deliberate study choice: identical hints across versions).
- No user accounts, no cloud, no external services, no analytics trackers.
- No free-text chat with the tutor. Help is requested with buttons only.
- No full code editor (no Monaco/CodeMirror). Problems are code skeletons with inline blanks.
- No names or e-mails stored. Participants are identified by a code like `P07`.

---

## 3. Stack and constraints

- **Backend:** Python 3.11+, FastAPI, SQLModel on SQLite (`data/study.db`), pytest.
- **Frontend:** React + Vite + TypeScript. Plain CSS (no UI framework needed). Clean, neutral, academic look.
- **Run modes:**
  - `make dev` → backend on :8000, frontend on :5173 with proxy.
  - `make build && make serve` → FastAPI serves the built frontend on :8000 (used on the study laptop).
- **Config via env vars** (`.env.example`): `ADMIN_PIN`, `TIME_SCALE` (default `1.0`; `0.1` makes all timers 10× shorter for pilots and tests), `DB_PATH`.
- UI language: **English**. All participant-facing texts live in `content/texts.json` so we can edit them without touching code.
- Keep the code simple and readable: students will maintain it. Prefer plain functions over clever abstractions.
- The server is the source of truth for the session state and timers. A page refresh must resume the participant exactly where they were, with the timer still running from the original start time. The participant cannot go back to a previous step.

---

## 4. Session flow (exact)

When a session is created, the server builds a **linear plan** (list of steps) for that participant. The frontend just asks "what is my current step?" and renders it by `type`.

```
consent
background
tutorial
block 1:  pre_test(1 problem) → version_intro → training(problem 1) → training(problem 2)
          → prediction → post_test(problem 1) → post_test(problem 2) → questionnaire
block 2:  same
break
block 3:  same
debrief
done
```

| Step type | Content | Time limit (× TIME_SCALE) |
|---|---|---|
| `consent` | Consent text + "I agree" button | none |
| `background` | Background questions (§9) | none |
| `tutorial` | Neutral practice problem (find the max of a list) showing the skeleton, blanks, Run button and timer. **No tutor panel** in the tutorial. Not scored for the study. | 120 s |
| `pre_test` | 1 problem, no tutor | 120 s |
| `version_intro` | Explains how help works in this block (text per version in `texts.json`). Button "Start" | none |
| `training` | 1 problem + tutor panel in this block's mode | 180 s per problem |
| `prediction` | "On the next test (2 new problems on the same technique, without the tutor), what score do you think you will get?" Slider 0–100, step 5 | none |
| `post_test` | 1 problem, no tutor | 120 s per problem |
| `questionnaire` | 7 IMI items + manipulation check (§9) | none |
| `break` | 2-minute countdown, "Continue" button always available | 120 s (soft) |
| `debrief` | Explains the purpose of the study + optional free-text comment | none |
| `done` | "Thank you, please call the experimenter." | – |

Rules for timed problem steps:
- Countdown visible. Participant may click **Submit** early.
- At 0 the client auto-submits the current answers (`submit_reason = "timeout"`). The server also accepts/forces a timeout if the client is late (grace 5 s).
- After submission, no feedback on correctness is shown (not during tests, not during training). Just move to the next step.

Version intro texts (neutral wording, never say "learner-controlled" to participants):
- `answer_first`: "In this part, when you ask the tutor for help, it shows you the full solution."
- `system`: "In this part, each time you ask the tutor for help, it shows the next hint, from a small hint to the full solution, in order."
- `learner`: "In this part, you can open any of the 4 help levels, from a small hint to the full solution, whenever you want."

---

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

Shown on the right of the problem during `training` steps only. Hint levels and labels:

| Level | Label | Content type |
|---|---|---|
| 1 | Small hint | orientation |
| 2 | Hint | instrumental |
| 3 | Detailed hint | worked example / partial code |
| 4 | Full solution | the completed skeleton |

Behaviour per mode (hints reset for each new problem):
- `answer_first`: one button **"Ask the tutor for help"**. Click → shows level 4. Nothing else.
- `system`: one button **"Ask the tutor for help"**. Each click reveals the next level (1, then 2, then 3, then 4). Revealed levels stay visible, stacked. Button disabled after level 4.
- `learner`: four buttons (Small hint / Hint / Detailed hint / Full solution), clickable in any order. Opened levels stay visible.

Every click is logged (§10). The panel is titled "AI Tutor".

---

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
- Each blank must be a meaningful step of the technique (never a trivial blank like `return result`). 4–6 hidden tests per problem, including edge cases (k equal to the list length, no pair found → `None`, single query, etc.).

### 7.2 The 15 study problems + tutorial (examples are verified)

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

---

## 8. Execution and scoring

### 8.1 Running code
- Run Python code in a **subprocess** (`python -I`), in a temp dir, with a **2-second timeout**, capturing stdout/stderr. On Linux/macOS also set CPU and memory limits with `resource`.
- A small harness file loads the participant function and calls it with JSON test args; results are returned as JSON.
- Compare results with: exact equality, tuples and lists treated as equal, floats compared with `abs_tol=1e-6` after rounding to 2 decimals where the problem says so.

### 8.2 Step-based scoring (blank substitution)
For each blank `i` (0..3):
1. Build a program from the **reference** skeleton where every blank uses the reference answer **except blank i**, which uses the participant's answer.
2. Run all hidden tests. Step `i` is correct if all tests pass (no exception, no timeout).
3. An empty blank is incorrect without running anything.

`score = 25 × number_of_correct_steps` (0, 25, 50, 75, 100).

Also run the participant's **full** program (all their blanks). If it passes all tests but `score < 100`, set `needs_review = true` (they may have used a different but valid approach). The experimenter can set `override_score` on the admin page; exports use `override_score` when present.

Scoring happens on the server when a problem is submitted. Store raw answers, per-step results, score, full-program result, `needs_review`.

---

## 9. Questionnaires

**Background** (no identifying data):
- Years of programming experience (number).
- Python level (1 = beginner … 5 = expert).
- For each technique (two pointers, sliding window, prefix sums): "Never heard of it / Heard of it / Have used it".
- How often do you use AI tools (ChatGPT, Copilot…) for coursework? Never / Monthly / Weekly / Daily.

**Questionnaire after each block** (Likert 1 = "not at all true" … 7 = "very true"). IMI Perceived Choice subscale, adapted; (R) = reverse-scored:
1. I believe I had some choice about using the tutor's help.
2. I felt like it was not my own choice to use the tutor this way. (R)
3. I didn't really have a choice about how I used the tutor. (R)
4. I felt like I had to use the tutor this way. (R)
5. I used the tutor this way because I had no choice. (R)
6. I used the tutor this way because I wanted to.
7. I used the tutor this way because I had to. (R)

Manipulation check (1 = "not at all" … 7 = "completely"): "How much did the tutor let you decide what to do next?"

All answers required before continuing. Item order fixed.

---

## 10. Logging

Table `Event`: `id, participant_id, ts_server (ms), ts_client (ms), type, block_index, problem_id, payload (JSON)`.

Event types (at least):
`session_created, consent_given, background_submitted, step_started, problem_shown, blank_changed (debounced 1 s, payload: blank index + value), code_run (payload: output or error), help_requested (payload: mode, level_shown), problem_submitted (payload: answers, reason submit|timeout), prediction_submitted, questionnaire_submitted, break_started, break_ended, debrief_submitted, session_completed, admin_override`.

Logging must never block the UI: the client batches events and retries if the request fails.

---

## 11. Derived metrics and export

`backend/metrics.py` computes **one row per participant × block** (`blocks.csv`):

| Column | Definition |
|---|---|
| `participant_code, number, order_letter, rotation, block_index, version, subtopic` | assignment |
| `pre_score` | score of the pre-test problem (0–100) |
| `train_score` | mean score of the 2 training problems (performance *with* help) |
| `post_score` | mean score of the 2 post-test problems |
| `gain` | `post_score − pre_score` (RQ1) |
| `full_solution_share` | share of the 2 training problems where level 4 was displayed (0, 0.5, 1) (RQ1.2) |
| `jumped_to_solution_count` | training problems where the **first** help request displayed level 4 |
| `highest_level_max` | highest level displayed in the block (0 = no help) |
| `help_requests` | number of help clicks in the block |
| `time_to_first_help_s` | mean over training problems of seconds from `problem_shown` to first help request (empty if none) |
| `predicted` | prediction slider value |
| `gap` | `predicted − post_score` (RQ2) |
| `imi_choice` | mean of the 7 items after reversing (R) items with `8 − x` |
| `manip_check` | manipulation check value |
| `time_pre_s, time_train_s, time_post_s` | time spent per phase |
| `needs_review` | true if any attempt in the block needs review |

Exports (admin page, CSV + one full JSON dump): `participants.csv` (code, number, order, rotation, background answers, timestamps), `blocks.csv`, `attempts.csv`, `events.csv`.

---

## 12. Experimenter page (`/admin`)

Protected by `ADMIN_PIN` (simple form, stored in a cookie for the browser session).
- **New session:** auto-picks the next participant number, shows the code (`P01`…), the assignment (order, rotation, 3 blocks), allows override before start, and shows the participant URL (e.g. `/s/<token>`).
- **Sessions list:** status and current step (refresh every 5 s).
- **Session detail:** attempts with answers, per-step results, score, `needs_review`, and an input to set `override_score`.
- **Pilot tools:** "Skip current step" button (logged), and a banner when `TIME_SCALE != 1`.
- **Export** buttons (§11).

---

## 13. Repository layout

```
hci-tutor/
  SPEC.md  PLAN.md  README.md  Makefile  .env.example
  backend/
    main.py  db.py  models.py  plan.py  counterbalance.py
    runner.py  scoring.py  metrics.py  export.py
    routes/ (participant.py, admin.py)
    tests/
  content/ problems.json  texts.json
  scripts/ validate_content.py
  frontend/ (Vite + React + TS)
  analysis/ (later)
  data/ (gitignored)
```

---

## 14. Milestones (implement in this order, stop after each one and report)

1. **Core backend without UI:** repo scaffold, models, `counterbalance.assign` + tests, session plan builder + tests, `runner` + `scoring` + tests, content schema with `sw_pre` and `tutorial` fully written, `validate_content.py` passing.
2. **Participant flow:** API (`GET /api/session/{token}/state`, `POST .../submit`, `POST .../events`, `POST .../run`), frontend renderer for every step type, timers with resume after refresh, problem screen with inline blanks + Run + Submit.
3. **Tutor panel:** 3 modes exactly as in §6, with logging.
4. **Questionnaires & screens:** consent, background, prediction, IMI + manipulation check, break, debrief, with `texts.json`.
5. **Experimenter page & exports:** §11 and §12, metrics with unit tests on a hand-made fake session.
6. **Full content & end-to-end test:** all 15 problems + 24 draft hints written and passing the validator; one Playwright test that completes a full session with `TIME_SCALE=0.05`, then checks the exported `blocks.csv` has 3 rows with the right columns.
7. **Later (separate request):** `analysis/` script: descriptive stats per version, manipulation check (Wilcoxon learner vs system), RQ1 Friedman on `gain` + Holm-corrected Wilcoxon post-hoc, RQ1.2 Spearman `full_solution_share` vs `gain` within `system` and `learner`, RQ2 Friedman on `gap`, plots.

## 15. Definition of done (every milestone)
- `pytest` passes; frontend builds with no TypeScript errors.
- README explains how to run it.
- `PLAN.md` updated: what was done, decisions taken, what is next.
