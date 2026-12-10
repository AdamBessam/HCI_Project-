# SPEC changes v2 – final paper + GPT-4o mini chatbot for version 1 + local network

> **Historical.** Changes 1–4, 6 and 7 are superseded where they conflict with the agreed paper. The paper requires an unaided pre-test, a percentage prediction, seven Perceived Choice items and a stored full-solution baseline. The local-network setup is carried forward. See [SPEC.md](SPEC.md) for the current protocol.

This file updates `SPEC.md`. Where it conflicts with `SPEC.md`, **this file wins**.
Everything not mentioned here stays exactly as it is now: counterbalancing, blank-substitution scoring,
the `system` and `learner` tutors (stored hints, buttons), timers, isolated execution of participant code,
the admin page features, and the Windows workarounds documented in the README.

---

## Why

1. The final version of the paper changed the measures: **no pre-test**, the outcome is the **post-test score**,
   the prediction is a **number of problems**, and perceived control uses the paper's statements.
2. Version 1 (`answer_first`) becomes a **free chatbot backed by OpenAI GPT-4o mini**: the participant can ask
   anything, the way students use ChatGPT today. It is the study's baseline.
   Versions `system` and `learner` do **not** change: same 4 stored hint levels, buttons only, no LLM.
3. Participants open their session from **their own browser on the same local network** as the server laptop.

---

## Change 1 – Remove the pre-test

New block flow:

```
version_intro → training(problem 1) → training(problem 2) → prediction
→ post_test(problem 1) → post_test(problem 2) → questionnaire
```

- Remove the `pre_test` step from the plan. The full plan becomes 27 steps:
  consent, background, tutorial, 3 × 7 block steps, break (after block 2), debrief, done.
- Keep the `pre` problems in `problems.json` (do not delete them); they are just no longer used by the plan.
  The content validator must still pass.
- A session now lasts about 45 minutes.

## Change 2 – Prediction is a number of problems

- Screen text: "On the next test there are 2 new problems on the same technique, without the tutor.
  How many of them do you think you will solve completely?" Choices: **0, 1, 2** (radio buttons).
- A post-test problem counts as **solved** when its final score is 100 (after any `override_score`).
- `gap = predicted − post_solved` (range −2 … 2).

## Change 3 – Perceived control questionnaire

Replace the 7 IMI items with the paper's statements (1 = "not at all true" … 7 = "very true"),
stored in `content/texts.json` so the team can add items without touching code:

1. I felt I could choose how much help I received.
2. I felt I had to accept the help the tutor gave me. **(reversed)**
3. I decided how to use the tutor's help.

`perceived_control` = mean of the items after reversing the reversed ones with `8 − x`.
Each item in `texts.json` has a `reversed: true|false` flag; scoring reads that flag (no hard-coded indices).

**Manipulation check:** keep the existing question behind a config flag `ASK_MANIP_CHECK` (default `true`).
When `false`, the question is not shown and `manip_check` is empty in exports.

## Change 4 – Version 1 becomes a GPT-4o mini chatbot

### 4.1 Participant experience (training steps of `answer_first` blocks only)
- The right panel ("AI Tutor") becomes a **chat**: message list, a text box (max 1000 characters), a **Send** button.
- The participant can ask anything. No hint-level buttons in this version.
- The LLM automatically receives the problem context (statement, skeleton, the participant's current blanks),
  so the participant never has to paste the problem.
- Answers are **streamed** into the chat (server-sent events), with a "Tutor is typing…" indicator.
- Chat history resets for each problem. No chat outside training steps.
- The problem timer keeps running while the LLM answers. At timeout the pending request is cancelled
  (logged) and the answers are submitted as usual.
- Version intro text for `answer_first`: "In this part, you can chat with the AI tutor and ask it anything,
  as you would with ChatGPT."

### 4.2 Question limit
- `LLM_MAX_MESSAGES_PER_STUDENT=10` (total for the participant across the `answer_first` block; configurable).
- **No counter** is shown. When the limit is reached, disable the input and show:
  "You have reached the maximum number of questions for this part." Log `llm_limit_reached`.

### 4.3 Prompt
Stored in `content/llm_prompts.json` (editable; its version is recorded in the logs and exports). Default system prompt:

> You are a helpful AI assistant for programming, similar to ChatGPT. Answer the student's questions directly
> and completely. If the student asks for help, a solution or code, give the complete working code.
> Here is the exercise the student is working on: {statement} / {skeleton} / their current answers: {blanks}.

Do not add restrictions that would make it behave like a tutor: this version represents an unrestricted chatbot.

### 4.4 LLM client
- One module `backend/llm.py` with a provider interface and two providers:
  - `openai_compatible`: calls an OpenAI-compatible chat-completions endpoint. For the study it is configured
    for the OpenAI API with `gpt-4o-mini`.
  - `fake`: deterministic canned replies (one of them contains a full solution code block), used by tests
    and the end-to-end test.
- Config (non-secret values in `.env` / `.env.example`):
  `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=https://api.openai.com/v1`, `LLM_MODEL=gpt-4o-mini`,
  `LLM_TEMPERATURE=0`, `LLM_SEED=42`, `LLM_MAX_TOKENS=700`, `LLM_TIMEOUT_S=60`,
  `LLM_PRICE_INPUT_PER_M=0.15`, `LLM_PRICE_OUTPUT_PER_M=0.60`.
- On HTTP 429 or 5xx: retry up to 3 times with backoff, then fail (see 4.6).
- **Never** include the participant code or any identifier in the API request.

### 4.5 API key (never in a file)
- The key is **not** read from `.env` and never written anywhere.
- Add a launcher `run.py`:
  - uses `LLM_API_KEY` from the environment if it is already set;
  - otherwise asks for it in the terminal with `getpass` ("OpenAI API key (hidden): ");
  - keeps it in memory only (never written to disk, never logged, never sent to the browser, never in exports);
  - then starts uvicorn programmatically (`--host` and `--port` options, default `0.0.0.0:8000`).
- If `LLM_PROVIDER=fake`, `run.py` does not ask for a key.
- `run.py` becomes the normal way to start the app (README).

### 4.6 Availability
- Admin page: an **LLM status** box (provider, model, reachable?, latency of a test prompt) and a "Test LLM" button.
- Creating a session warns the experimenter if the LLM is unreachable (they can still create it for pilots).
- If a call fails during a session: show "The tutor is temporarily unavailable, please try again", log
  `llm_error`, and flag the session on the admin page. **Never** fall back to the stored hints
  (that would change the condition).

### 4.7 Logging and cost
- New event `llm_message` per exchange: participant text, full assistant text, model, prompt version,
  latency_ms, tokens in/out, error, cancelled (bool), `contains_solution` (bool).
- `contains_solution`: extract the Python code blocks from the assistant reply and run each one in the existing
  sandbox against the problem's hidden tests (calling `function_name`). True if any block passes all tests.
  Do this asynchronously after the reply so it never slows the chat.
- Admin page: estimated cost per session and in total (from token counts and the configured prices).

## Change 5 – Local network use
- `run.py` listens on `0.0.0.0` by default. The admin page shows the participant URL using the machine's
  **LAN IP** (e.g. `http://192.168.1.23:8000/s/<token>`), with a copy button.
- `/admin` only accepts requests from localhost by default (`ALLOW_REMOTE_ADMIN=false`).
- Several participants can run at the same time (sessions are independent).
- README: how to find the IP (`ipconfig`), allow port 8000 in the Windows firewall (private network),
  and what to do if the university Wi-Fi blocks device-to-device connections (phone hotspot or small router).

## Change 6 – Metrics, exports and analysis

`blocks.csv` changes:
- **Remove:** `pre_score`, `gain`, `time_pre_s`.
- **Add:** `post_solved` (0–2), `perceived_control`, `llm_messages`, `llm_mean_latency_ms`, `llm_cost_usd`.
- **Redefine:** `predicted` (0–2) and `gap = predicted − post_solved`.
- **For `answer_first` blocks:**
  - `help_requests` = number of participant messages;
  - `time_to_first_help_s` = time to the first message;
  - `full_solution_share` = share of the 2 training problems where any reply had `contains_solution = true`;
  - `jumped_to_solution_count` = training problems where the **first** reply contained the solution;
  - `highest_level_max` = empty (not applicable).
- `system` / `learner` blocks keep their current definitions; `llm_*` columns are empty for them.

`analysis/analyze.py`:
- **RQ1:** Friedman on `post_score`, then pairwise Wilcoxon with Holm correction (Kendall's W, rank-biserial r).
- **RQ1.2:** Spearman `full_solution_share` vs `post_score`, reported separately within `answer_first`,
  `system` and `learner`.
- **RQ2:** Friedman on `gap` + the same pairwise tests.
- **Perceived control:** Friedman on `perceived_control` + pairwise tests.
- **Manipulation check:** Wilcoxon learner vs system on `manip_check`, only if the column has data.
- Update `simulate.py`, `report.md` wording and the figures accordingly.

## Change 7 – Texts
- Consent: the AI tutor in one part of the study uses OpenAI's GPT-4o mini; messages typed in the chat are sent
  to OpenAI and recorded for the study; participants must not write any personal information in the chat.
- Update the `version_intro` texts (Change 4.1) and the prediction text (Change 2).

---

## Implementation order (stop and report after each step)

- **A.** Flow and measures without the LLM: Changes 1, 2, 3 and 7.
- **B.** LLM: Change 4 (client, fake provider, `run.py`, streaming chat panel, limit, logging, cost, admin status)
  and Change 5 (network).
- **C.** Metrics, exports, analysis, `simulate.py` (Change 6).
- **D.** Tests: update the existing ones; add tests for the new plan, the prediction count, perceived control scoring,
  the chat endpoint (fake provider), the question limit, `contains_solution`, `answer_first` metrics, admin
  localhost restriction, and that the API key never appears in logs or exports. Update the end-to-end test to send
  at least one chat message with `LLM_PROVIDER=fake`. All tests and the content validator must pass.

Update `README.md` (start with `run.py`, network setup, LLM settings) and add a "v2" section to `PLAN.md`
(decisions + a report per step).
