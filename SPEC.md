# SPEC – "Who Controls the Help?" experiment app (v2)

This file is the single source of truth for the app. Read it fully before writing code.
If something is not in this spec, choose the simplest option and write it down in `PLAN.md` under "Decisions".

**Version 2** merges `SPEC_CHANGES_v2.md` (final paper measures, a GPT-4o mini chatbot for version 1, use over the
local network) into the first version. Section numbers are unchanged, so references such as "SPEC §11" in the code
stay valid. v2 material is added as subsections (§3.1, §6.2, §11.1) or inside the existing sections.

---

## 1. Context (why this app exists)

We are a team of 6 Ensimag students running an HCI lab study.

**Research question:** How does *who controls the help* of an AI tutor affect what students can do *without AI* afterwards?

We compare 3 versions of the tutor:

| Version id | Name | Behaviour |
|---|---|---|
| `answer_first` | Free chatbot (baseline) | A chat backed by OpenAI GPT-4o mini. The participant can ask anything, the way students use ChatGPT today (§6.2). |
| `system` | System-controlled hints | 4 stored hint levels. Each help request reveals only the next level, in order 1 → 2 → 3 → 4. No skipping. |
| `learner` | Learner-controlled hints | The same 4 stored hint levels, all available from the start; the participant opens any level, any time. |

`system` and `learner` use identical pre-written hints; only who decides which hint is shown changes. They use buttons
only and never call an LLM. The version id `answer_first` is kept for version 1 (code, exports, counterbalancing).

**Design:** within-subjects. Each participant does 3 blocks, one per version, each block on a different subtopic
(two pointers, sliding window, prefix sums). The outcome is the **post-test score**, where tests are solved **without**
the tutor. There is no pre-test.

Research sub-questions the data must answer:
- **RQ1** Does the post-test score differ between the 3 versions?
- **RQ1.2** Is getting the full solution during training associated with a lower post-test score (within each version)?
- **RQ2** Does the gap between the predicted and the actual number of solved post-test problems differ between versions?
- **Perceived control** Does perceived control over the help differ between versions?

---

## 2. What to build

A **local web app** running on the experimenter's laptop. Participants open their session **from their own browser on
the same local network**; several participants can take part at the same time (sessions are independent). The app
guides each participant through the whole ~45-minute session, shows the problems and the tutor, enforces time limits,
scores answers automatically, logs every action, and exports CSV files for analysis. Plus a small **experimenter page**
to create sessions, watch them, and export data.

### Non-goals (do NOT build)
- No LLM outside version 1. The `system` and `learner` hints are pre-written and stored in `content/problems.json`
  (a deliberate study choice: identical hints across those versions). Version 1 never falls back to stored hints.
- No user accounts, no cloud hosting, no analytics trackers. The only external service is the OpenAI API, used by the
  version 1 chat.
- No free-text chat outside the training steps of `answer_first` blocks. `system` and `learner` use buttons only.
- No full code editor (no Monaco/CodeMirror). Problems are code skeletons with inline blanks.
- No names or e-mails stored. Participants are identified by a code like `P07`, which is never sent to the LLM API.

---

## 3. Stack and constraints

- **Backend:** Python 3.11+, FastAPI, SQLModel on SQLite (`data/study.db`), pytest.
- **Frontend:** React + Vite + TypeScript. Plain CSS (no UI framework needed). Clean, neutral, academic look.
- **Run modes:**
  - `python run.py` → the normal way to start the app (§3.1): asks for the OpenAI API key, then serves the built
    frontend and the API on `0.0.0.0:8000`.
  - `make dev` → backend on :8000, frontend on :5173 with proxy (development).
  - `make build` → builds the frontend that `run.py` serves.
- **Config via env vars** (`.env.example`, non-secret values only):
  - `ADMIN_PIN`, `TIME_SCALE` (default `1.0`; `0.1` makes all timers 10× shorter for pilots and tests), `DB_PATH`;
  - `ASK_MANIP_CHECK` (default `true`, §9);
  - `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=https://api.openai.com/v1`, `LLM_MODEL=gpt-4o-mini`,
    `LLM_TEMPERATURE=0`, `LLM_SEED=42`, `LLM_MAX_TOKENS=700`, `LLM_TIMEOUT_S=60`,
    `LLM_PRICE_INPUT_PER_M=0.15`, `LLM_PRICE_OUTPUT_PER_M=0.60`, `LLM_MAX_MESSAGES_PER_STUDENT=10` (§6.2);
  - `ALLOW_REMOTE_ADMIN` (default `false`, §3.1).
  - The API key is **never** in a file (§6.2.5).
- UI language: **English**. All participant-facing texts live in `content/texts.json` so we can edit them without touching code.
- Keep the code simple and readable: students will maintain it. Prefer plain functions over clever abstractions.
- The server is the source of truth for the session state and timers. A page refresh must resume the participant exactly where they were, with the timer still running from the original start time. The participant cannot go back to a previous step.
- The Windows workarounds documented in the README (pure-Python SQLAlchemy, Rollup WebAssembly build, no pandas) stay.

### 3.1 Launcher and local network
- `run.py` starts uvicorn programmatically, with `--host` and `--port` options (default `0.0.0.0:8000`), after
  getting the API key (§6.2.5).
- The admin page shows the participant URL with the machine's **LAN IP** (e.g. `http://192.168.1.23:8000/s/<token>`),
  with a copy button.
- `/admin` (the page and its API) only accepts requests from localhost unless `ALLOW_REMOTE_ADMIN=true`.
- README: how to find the IP (`ipconfig`), allow port 8000 in the Windows firewall (private network), and what to do
  if the university Wi-Fi blocks device-to-device connections (phone hotspot or small router).

---

## 4. Session flow (exact)

When a session is created, the server builds a **linear plan** (list of steps) for that participant. The frontend just asks "what is my current step?" and renders it by `type`.

```
consent
background
tutorial
block 1:  version_intro → training(problem 1) → training(problem 2) → prediction
          → post_test(problem 1) → post_test(problem 2) → questionnaire
block 2:  same
break
block 3:  same
debrief
done
```

That is 27 steps: consent, background, tutorial, 3 × 7 block steps, break (after block 2), debrief, done.

| Step type | Content | Time limit (× TIME_SCALE) |
|---|---|---|
| `consent` | Consent text + "I agree" button | none |
| `background` | Background questions (§9) | none |
| `tutorial` | Neutral practice problem (find the max of a list) showing the skeleton, blanks, Run button and timer. **No tutor panel** in the tutorial. Not scored for the study. | 120 s |
| `version_intro` | Explains how help works in this block (text per version in `texts.json`). Button "Start" | none |
| `training` | 1 problem + tutor panel in this block's mode (§6) | 180 s per problem |
| `prediction` | "On the next test there are 2 new problems on the same technique, without the tutor. How many of them do you think you will solve completely?" Radio buttons **0, 1, 2** | none |
| `post_test` | 1 problem, no tutor | 120 s per problem |
| `questionnaire` | Perceived-control statements + manipulation check if `ASK_MANIP_CHECK` (§9) | none |
| `break` | 2-minute countdown, "Continue" button always available | 120 s (soft) |
| `debrief` | Explains the purpose of the study + optional free-text comment | none |
| `done` | "Thank you, please call the experimenter." | – |

Rules for timed problem steps:
- Countdown visible. Participant may click **Submit** early.
- At 0 the client auto-submits the current answers (`submit_reason = "timeout"`). The server also accepts/forces a timeout if the client is late (grace 5 s).
- The timer keeps running while the chatbot answers (§6.2). At timeout a pending chat request is cancelled (logged) and the answers are submitted as usual.
- After submission, no feedback on correctness is shown (not during tests, not during training). Just move to the next step.

Version intro texts (neutral wording, never say "learner-controlled" to participants):
- `answer_first`: "In this part, you can chat with the AI tutor and ask it anything, as you would with ChatGPT."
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

Shown on the right of the problem during `training` steps only. The panel is titled "AI Tutor".

### 6.1 Hint tutor (`system` and `learner`)

Hint levels and labels:

| Level | Label | Content type |
|---|---|---|
| 1 | Small hint | orientation |
| 2 | Hint | instrumental |
| 3 | Detailed hint | worked example / partial code |
| 4 | Full solution | the completed skeleton |

Behaviour per mode (hints reset for each new problem):
- `system`: one button **"Ask the tutor for help"**. Each click reveals the next level (1, then 2, then 3, then 4). Revealed levels stay visible, stacked. Button disabled after level 4.
- `learner`: four buttons (Small hint / Hint / Detailed hint / Full solution), clickable in any order. Opened levels stay visible.

Every click is logged (§10).

### 6.2 Chatbot (`answer_first`)

#### 6.2.1 Participant experience
- The panel is a **chat**: message list, a text box (max 1000 characters), a **Send** button. No hint-level buttons.
- The participant can ask anything.
- The LLM automatically receives the problem context (statement, skeleton, the participant's current blanks), so the
  participant never has to paste the problem.
- Answers are **streamed** into the chat (server-sent events), with a "Tutor is typing…" indicator.
- Chat history resets for each problem. No chat outside training steps.
- The problem timer keeps running while the LLM answers. At timeout the pending request is cancelled (logged) and the
  answers are submitted as usual.

#### 6.2.2 Question limit
- `LLM_MAX_MESSAGES_PER_STUDENT=10`: total for the participant across the `answer_first` block (configurable).
- **No counter** is shown. When the limit is reached, the input is disabled and the panel shows: "You have reached the
  maximum number of questions for this part." Log `llm_limit_reached`.

#### 6.2.3 Prompt
Stored in `content/llm_prompts.json` (editable; its version is recorded in the logs and exports). Default system prompt:

> You are a helpful AI assistant for programming, similar to ChatGPT. Answer the student's questions directly
> and completely. If the student asks for help, a solution or code, give the complete working code.
> Here is the exercise the student is working on: {statement} / {skeleton} / their current answers: {blanks}.

Do not add restrictions that would make it behave like a tutor: this version represents an unrestricted chatbot.

#### 6.2.4 LLM client
- One module `backend/llm.py` with a provider interface and two providers:
  - `openai_compatible`: calls an OpenAI-compatible chat-completions endpoint. For the study it is configured for the
    OpenAI API with `gpt-4o-mini`.
  - `fake`: deterministic canned replies (one of them contains a full solution code block), used by tests and the
    end-to-end test.
- Settings: the `LLM_*` variables of §3.
- On HTTP 429 or 5xx: retry up to 3 times with backoff, then fail (§6.2.6).
- **Never** include the participant code (e.g. `P07`) or any identifier in the API request.

#### 6.2.5 API key (never in a file)
- The key is **not** read from `.env` and never written anywhere.
- `run.py` uses `LLM_API_KEY` from the environment if it is already set; otherwise it asks for it in the terminal with
  `getpass` ("OpenAI API key (hidden): ").
- The key is kept in memory only: never written to disk, never logged, never sent to the browser, never in exports.
- If `LLM_PROVIDER=fake`, `run.py` does not ask for a key.

#### 6.2.6 Availability
- Admin page: an **LLM status** box (provider, model, reachable?, latency of a test prompt) and a "Test LLM" button.
- Creating a session warns the experimenter if the LLM is unreachable (they can still create it for pilots).
- If a call fails during a session: show "The tutor is temporarily unavailable, please try again", log `llm_error`,
  and flag the session on the admin page. **Never** fall back to the stored hints (that would change the condition).

#### 6.2.7 Logging and cost
- Event `llm_message` per exchange: participant text, full assistant text, model, prompt version, latency_ms,
  tokens in/out, error, cancelled (bool), `contains_solution` (bool).
- `contains_solution`: extract the Python code blocks from the assistant reply and run each one in the existing
  sandbox (§8.1) against the problem's hidden tests (calling `function_name`). True if any block passes all tests.
  Done asynchronously after the reply, so it never slows the chat.
- Admin page: estimated cost per session and in total (from token counts and the configured prices).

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

The 3 `pre` problems stay in `problems.json` and are still validated, but **the plan no longer uses them** (v2: no pre-test).

Steps that the 4 blanks must cover, per subtopic:
- **Two pointers:** (1) initialise both pointers at the two ends, (2) loop condition `left < right`, (3) the comparison/decision, (4) the pointer move.
- **Sliding window:** (1) sum of the first window, (2) loop range, (3) window update (add new value, remove old one), (4) keep the max / min / count.
- **Prefix sums:** (1) create the prefix array (e.g. `[0] * (len(xs) + 1)`), (2) loop range to fill it, (3) the running-total update, (4) the range-query formula `prefix[j + 1] - prefix[i]` (or the problem's variation).

Indices are 0-based and ranges are inclusive.

| id | Role | Problem | Example | Expected |
|---|---|---|---|---|
| `tp_pre` | pre (unused) | In a sorted list of prices, return the two prices that sum exactly to the budget (or `None`). | `([2, 5, 8, 12, 15], 13)` | `(5, 8)` |
| `tp_train1` | train | In a sorted list, return the pair that sums to the target (or `None`). | `([1, 3, 4, 6, 9], 13)` | `(4, 9)` |
| `tp_train2` | train | Return True if the word is a palindrome. | `("level",)` / `("lever",)` | `True` / `False` |
| `tp_post1` | post | In a sorted list of package weights, return the two weights that sum exactly to the truck limit (or `None`). | `([3, 7, 10, 14, 18], 24)` | `(10, 14)` |
| `tp_post2` | post | Return True if the list of numbers reads the same forwards and backwards. | `([1, 4, 7, 4, 1],)` / `([1, 4, 7, 5, 1],)` | `True` / `False` |
| `sw_pre` | pre (unused) | Highest total steps over k consecutive days. | `([3, 8, 2, 9, 4, 1], 2)` | `13` |
| `sw_train1` | train | Highest average visits over k consecutive hours (round to 2 decimals). | `([4, 2, 7, 1, 5], 3)` | `4.33` |
| `sw_train2` | train | Count the windows of k hours with at least X visits. | `([4, 2, 7, 1, 5], 2, 8)` | `2` |
| `sw_post1` | post | Highest total rainfall over k consecutive days. | `([5, 0, 12, 3, 8, 1], 3)` | `23` |
| `sw_post2` | post | Lowest total electricity use over k consecutive days. | `([6, 4, 9, 2, 3, 7], 2)` | `5` |
| `ps_pre` | pre (unused) | Total sales from day i to day j, for each query. | `([4, 2, 6, 1, 3], [(0, 2), (1, 3)])` | `[12, 9]` |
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
- Run Python code in a **subprocess** (`python -I`), in a temp dir, with a **2-second timeout**, capturing stdout/stderr. On Linux/macOS also set CPU and memory limits with `resource`.
- A small harness file loads the participant function and calls it with JSON test args; results are returned as JSON.
- Compare results with: exact equality, tuples and lists treated as equal, floats compared with `abs_tol=1e-6` after rounding to 2 decimals where the problem says so.
- The same sandbox checks the code blocks of chatbot replies (`contains_solution`, §6.2.7).

### 8.2 Step-based scoring (blank substitution)
For each blank `i` (0..3):
1. Build a program from the **reference** skeleton where every blank uses the reference answer **except blank i**, which uses the participant's answer.
2. Run all hidden tests. Step `i` is correct if all tests pass (no exception, no timeout).
3. An empty blank is incorrect without running anything.

`score = 25 × number_of_correct_steps` (0, 25, 50, 75, 100).

Also run the participant's **full** program (all their blanks). If it passes all tests but `score < 100`, set `needs_review = true` (they may have used a different but valid approach). The experimenter can set `override_score` on the admin page; exports use `override_score` when present.

Scoring happens on the server when a problem is submitted. Store raw answers, per-step results, score, full-program result, `needs_review`.

A post-test problem counts as **solved** when its final score (after any `override_score`) is 100.

---

## 9. Questionnaires

**Background** (no identifying data):
- Years of programming experience (number).
- Python level (1 = beginner … 5 = expert).
- For each technique (two pointers, sliding window, prefix sums): "Never heard of it / Heard of it / Have used it".
- How often do you use AI tools (ChatGPT, Copilot…) for coursework? Never / Monthly / Weekly / Daily.

**Prediction** (before the post-test of each block): how many of the 2 post-test problems the participant thinks they
will solve completely: **0, 1 or 2** (radio buttons, §4).

**Questionnaire after each block:** the paper's perceived-control statements (Likert 1 = "not at all true" … 7 = "very true"):
1. I felt I could choose how much help I received.
2. I felt I had to accept the help the tutor gave me. **(reversed)**
3. I decided how to use the tutor's help.

The statements are stored in `content/texts.json` so the team can add items without touching code. Each item has an
`id` (the key of the stored answer) and a `reversed: true|false` flag; scoring reads that flag (no hard-coded indices).
`perceived_control` = mean of the items after reversing the reversed ones with `8 − x`.

**Manipulation check** (1 = "not at all" … 7 = "completely"): "How much did the tutor let you decide what to do next?"
It is shown only when the config flag `ASK_MANIP_CHECK` is `true` (default). When `false`, the question is not shown
and `manip_check` is empty in exports.

All answers required before continuing. Item order fixed.

---

## 10. Logging

Table `Event`: `id, participant_id, ts_server (ms), ts_client (ms), type, block_index, problem_id, payload (JSON)`.

Event types (at least):
`session_created, consent_given, background_submitted, step_started, problem_shown, blank_changed (debounced 1 s, payload: blank index + value), code_run (payload: output or error), help_requested (payload: mode, level_shown), problem_submitted (payload: answers, reason submit|timeout), prediction_submitted, questionnaire_submitted, break_started, break_ended, debrief_submitted, session_completed, admin_override`,
and for the chatbot (§6.2): `llm_message, llm_error, llm_limit_reached`.

Logging must never block the UI: the client batches events and retries if the request fails.
The API key is never logged (§6.2.5).

---

## 11. Derived metrics and export

`backend/metrics.py` computes **one row per participant × block** (`blocks.csv`):

| Column | Definition |
|---|---|
| `participant_code, number, order_letter, rotation, block_index, version, subtopic` | assignment |
| `train_score` | mean score of the 2 training problems (performance *with* help) |
| `post_score` | mean score of the 2 post-test problems (RQ1) |
| `post_solved` | number of post-test problems solved (final score 100), 0–2 |
| `full_solution_share` | share of the 2 training problems where the full solution was shown (0, 0.5, 1) (RQ1.2). `system`/`learner`: level 4 displayed. `answer_first`: any reply had `contains_solution = true`. |
| `jumped_to_solution_count` | training problems where the **first** help request (`system`/`learner`) or the **first** reply (`answer_first`) gave the full solution |
| `highest_level_max` | highest level displayed in the block (0 = no help); empty for `answer_first` (not applicable) |
| `help_requests` | number of help clicks in the block; for `answer_first`, number of participant messages |
| `time_to_first_help_s` | mean over training problems of seconds from `problem_shown` to the first help request (or first message for `answer_first`); empty if none |
| `predicted` | predicted number of solved post-test problems, 0–2 |
| `gap` | `predicted − post_solved`, −2 … 2 (RQ2) |
| `perceived_control` | mean of the perceived-control items after reversing the reversed ones with `8 − x` (§9) |
| `manip_check` | manipulation check value (empty when `ASK_MANIP_CHECK=false`) |
| `llm_messages` | number of chat messages (`answer_first` only) |
| `llm_mean_latency_ms` | mean latency of the chat replies (`answer_first` only) |
| `llm_cost_usd` | estimated cost of the block's chat (`answer_first` only) |
| `time_train_s, time_post_s` | time spent per phase |
| `needs_review` | true if any attempt in the block needs review |

`llm_*` columns are empty for `system` and `learner` blocks. (v1 columns `pre_score`, `gain` and `time_pre_s` are removed.)

Exports (admin page, CSV + one full JSON dump): `participants.csv` (code, number, order, rotation, background answers, timestamps), `blocks.csv`, `attempts.csv`, `events.csv`.
The prompt version is recorded in the logs and exports. The API key never appears in an export.

### 11.1 Analysis (`analysis/analyze.py`)
- **RQ1:** Friedman on `post_score`, then pairwise Wilcoxon with Holm correction (Kendall's W, rank-biserial r).
- **RQ1.2:** Spearman `full_solution_share` vs `post_score`, reported separately within `answer_first`, `system` and `learner`.
- **RQ2:** Friedman on `gap` + the same pairwise tests.
- **Perceived control:** Friedman on `perceived_control` + pairwise tests.
- **Manipulation check:** Wilcoxon learner vs system on `manip_check`, only if the column has data.
- Descriptive statistics per version, `report.md`, figures; `simulate.py` writes fake data in the export format.

---

## 12. Experimenter page (`/admin`)

Protected by `ADMIN_PIN` (simple form, stored in a cookie for the browser session), and reachable from localhost only
unless `ALLOW_REMOTE_ADMIN=true` (§3.1).
- **New session:** auto-picks the next participant number, shows the code (`P01`…), the assignment (order, rotation, 3 blocks), allows override before start, and shows the participant URL with the machine's LAN IP (e.g. `http://192.168.1.23:8000/s/<token>`) and a copy button. Warns if the LLM is unreachable.
- **Sessions list:** status and current step (refresh every 5 s); sessions with an `llm_error` are flagged.
- **Session detail:** attempts with answers, per-step results, score, `needs_review`, and an input to set `override_score`.
- **LLM status** box and "Test LLM" button; estimated LLM cost per session and in total (§6.2).
- **Pilot tools:** "Skip current step" button (logged), and a banner when `TIME_SCALE != 1`.
- **Export** buttons (§11).

---

## 13. Repository layout

```
Projet_HCI/
  SPEC.md  SPEC_CHANGES_v2.md  PLAN.md  README.md  Makefile  .env.example  run.py
  backend/
    main.py  config.py  db.py  models.py  plan.py  counterbalance.py  sessions.py  questionnaires.py
    content.py  runner.py  harness.py  scoring.py  metrics.py  export.py  llm.py
    routes/ (participant.py, admin.py)
    tests/
  content/ problems.json  texts.json  llm_prompts.json
  scripts/ validate_content.py  create_session.py
  frontend/ (Vite + React + TS)
  analysis/ analyze.py  simulate.py  test_analyze.py
  data/ (gitignored)
```

---

## 14. Milestones

**v1 (done):**
1. **Core backend without UI:** repo scaffold, models, `counterbalance.assign` + tests, session plan builder + tests, `runner` + `scoring` + tests, content schema with `sw_pre` and `tutorial` fully written, `validate_content.py` passing.
2. **Participant flow:** API (`GET /api/session/{token}/state`, `POST .../submit`, `POST .../events`, `POST .../run`), frontend renderer for every step type, timers with resume after refresh, problem screen with inline blanks + Run + Submit.
3. **Tutor panel:** 3 modes, with logging.
4. **Questionnaires & screens:** consent, background, prediction, questionnaire + manipulation check, break, debrief, with `texts.json`.
5. **Experimenter page & exports:** §11 and §12, metrics with unit tests on a hand-made fake session.
6. **Full content & end-to-end test:** all 15 problems + 24 draft hints written and passing the validator; one Playwright test that completes a full session with `TIME_SCALE=0.05`, then checks the exported `blocks.csv` has 3 rows with the right columns.
7. **Analysis:** `analysis/` script, statistics and plots.

**v2 (implement in this order, stop after each step and report):**
- **A.** Flow and measures without the LLM: no pre-test (§4), prediction as a number of problems (§4, §9), perceived-control questionnaire and `ASK_MANIP_CHECK` (§9), texts (consent, version intros, prediction).
- **B.** LLM: the chatbot of §6.2 (client, fake provider, `run.py`, streaming chat panel, limit, logging, cost, admin status) and the local network (§3.1).
- **C.** Metrics, exports, analysis, `simulate.py` (§11, §11.1).
- **D.** Tests: update the existing ones; add tests for the new plan, the prediction count, perceived control scoring, the chat endpoint (fake provider), the question limit, `contains_solution`, `answer_first` metrics, the admin localhost restriction, and that the API key never appears in logs or exports. The end-to-end test sends at least one chat message with `LLM_PROVIDER=fake`. All tests and the content validator must pass.

## 15. Definition of done (every milestone or step)
- `pytest` passes; frontend builds with no TypeScript errors.
- README explains how to run it (v2: start with `run.py`, network setup, LLM settings).
- `PLAN.md` updated: what was done, decisions taken, what is next.
