# "Who Controls the Help?" experiment app

Local web app for our HCI lab study. See `SPEC.md` (the specification) and `PLAN.md` (progress and decisions).

**Status:** v1 is done (milestones 1–7). **v2** (`SPEC_CHANGES_v2.md`, see `PLAN.md`):
- **Step A (done):** no pre-test (27 steps), prediction as a number of problems (0–2), the paper's perceived-control
  statements.
- **Step B (done):** version 1 (`answer_first`) is a chat with OpenAI GPT-4o mini, and participants connect from
  their own laptop over the local network.
- **Step C (done):** the final `blocks.csv` (chat measures for version 1, no pre-test columns) and the v2 analysis.
- **Still to come:** D, the new tests.

**v3 is done** (`SPEC_CHANGES_v3.md`, on the `v3` branch):
- **Step E1 (done):** the system-controlled tutor makes the participant try each hint (change a blank and click Run,
  or wait 30 s) before the next one.
- **Step E2 (done):** screenshot and copy protection on the problem screens (see "Screenshot and copy protection").
- **Step E3 (done):** the UI redesign: design tokens, a header with the part, step, timer and progress, the same
  60/40 layout in all versions, and screenshots of every screen. `DESIGN.md` explains each choice.

**Before the study:** the team must review the problems, hints, consent and debrief texts (all drafts), then run a pilot.

## Setup (once)

You need **Python 3.11+** and **Node.js 18+** (LTS recommended: https://nodejs.org).

If you installed Node with **fnm** (what nodejs.org suggests on Windows), run this once, then reopen VS Code.
Otherwise terminals will say `node` is not recognized:
```powershell
if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }
Add-Content $PROFILE 'fnm env --use-on-cd --shell powershell | Out-String | Invoke-Expression'
```

```bash
make install
cp .env.example .env      # then edit ADMIN_PIN (and TIME_SCALE for pilots)
```

Without `make` (e.g. Windows PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend; npm install; cd ..
copy .env.example .env
```

On **Linux (Ubuntu/Debian)**, Ubuntu's own `nodejs` package is often older than 18. Install Node.js 22 LTS from
NodeSource, then the same steps (`make install` works too):

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt-get install -y nodejs    # check with: node --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd frontend && npm install && cd ..
cp .env.example .env
```

## Starting the app (study laptop)

Build the frontend once (and again after every frontend change): `make build`, or `cd frontend; npm run build; cd ..`.
Then start the app with `run.py`:

```powershell
.venv\Scripts\python.exe run.py          # or: make serve
```

On Linux/macOS: `.venv/bin/python run.py` (or `make serve`). To pass the key without typing it there, use
`export LLM_API_KEY="sk-..."` instead of the PowerShell `$env:` line below.

1. It asks: `OpenAI API key (hidden):`. Paste the key and press Enter (nothing is shown while you type).
   - **Where the key lives:** only in the memory of this process. It is never written to a file, logged, sent to the
     browsers, or put in an export. You type it again at every start.
   - **Without typing it:** set it in the terminal first, `$env:LLM_API_KEY = "sk-..."` (PowerShell), and `run.py`
     uses it without asking.
   - **Never put the key in `.env`:** the app ignores it there.
2. It prints the two addresses:
   - **Experimenter page, on this laptop only:** `http://localhost:8000/admin`.
   - **Participants:** `http://<this laptop's LAN address>:8000/s/<token>`. The admin page shows each participant's
     full URL.
3. Stop it with **Ctrl+C**.

Options: `--port 8080`, or `--host 127.0.0.1` to refuse other computers (a single-laptop test).

## Running a session

1. Open the **experimenter page** on the server laptop: `http://localhost:8000/admin` (`http://localhost:5173/admin`
   in development). Log in with `ADMIN_PIN`.
2. Check the **LLM status** box. It sends a tiny test prompt when the page opens; the **Test LLM** button sends another.
   - **It must say "reachable".** Otherwise version 1's chatbot will not answer.
   - **Common causes of failure:** a missing or wrong API key, no internet, or no credit on the OpenAI account.
3. **New session** shows the next participant code and its counterbalanced assignment. Change the order or rotation
   there if needed, *before* creating the session (the change is logged). Then press **Create session**.
   - It warns you if the LLM is unreachable. You can still create the session for a pilot.
   - A session created by mistake can be deleted as long as the participant has not opened the link.
   - Without the admin page: `make session` (or `python scripts/create_session.py --order C --rotation 2`).
4. Give the participant the **participant URL** shown (it contains this laptop's LAN address, with a Copy button). They
   open it in their own browser, on the same network. Several participants can take part at the same time.
   - If a participant uses the server laptop itself, **press "Log out"** first (or use another browser window for the
     admin page): the admin cookie lasts until the browser is closed.
5. While sessions run, the sessions list shows each participant's current step (refreshed every 5 s) and their chat
   use: messages, estimated cost, and a red **LLM error** flag if a chatbot call failed. The **Protection** column
   counts window losses, PrintScreen presses, blocked pastes and full-screen exits (see below). Click a session to see its
   attempts, answers and computed block metrics.
6. After the session, check the attempts marked **needs review** (the participant's own program passes all tests but
   the blank-by-blank score is below 100: maybe a different valid approach). Set an **override** score if needed.
   Exports use the override when there is one.
7. **Pilot tools:** "Skip current step" moves the participant forward without storing anything for that step; refresh
   the participant's page afterwards. A red banner shows when `TIME_SCALE` is not 1.

Refreshing the page resumes the same step, with the timer still running. The participant cannot go back.

### Screenshot and copy protection (all three versions)

A web page **cannot block screenshots** (PrintScreen, Snipping Tool, a phone camera). The app discourages them,
detects them and logs them, and above all keeps the hints and solutions from being copied into the post-test. On the
problem screens:
- **No copying:** the problem, the hints and the chat replies cannot be selected, copied, dragged or right-clicked
  (`copy_attempt`).
- **No pasting:** nothing can be pasted into the blanks; a short message says "Pasting is disabled in this study"
  (`paste_blocked`). Pasting still works in the chat box.
- **Leaving the window:** while the participant is in another window or tab, the screen is hidden. They click
  Continue to see it again. The timer keeps running (`focus_lost`, then `focus_back` with the time away).
- **PrintScreen:** the screen is hidden for 2 s and the clipboard is emptied when the browser allows it
  (`screenshot_key`). On Windows 11 the key may open the Snipping Tool instead; the window then loses focus, which
  is logged.
- **Full screen:** "I agree" on the consent screen turns on full screen. Without full screen (Esc, or after a
  refresh) a banner asks the participant to return, with a button. It never blocks (`fullscreen_exit`).
- **Watermark:** the participant code is written very faintly over the problem and the tutor, so a leaked screenshot
  can be traced.

The experimenter page shows these counters for each session, and a red **away … s in a post-test** flag when the
participant left the window for longer than `INTEGRITY_AWAY_LIMIT_S` (20 s × `TIME_SCALE`) during one post-test problem.
For quick pilots, set `TIME_SCALE=0.1` in `.env` before creating the session (all timers become 10x shorter).

### Local network setup

Participants' laptops must reach the server laptop on port 8000.

1. **Use the same network.** All laptops must be on the same Wi-Fi or local network.
2. **Find the server laptop's address.** `run.py` and the admin page show it. By hand: run `ipconfig` and look for
   the "IPv4 Address" of the Wi-Fi adapter, e.g. `192.168.1.23`.
3. **Allow port 8000 in the Windows firewall.** The first time `run.py` starts, Windows may ask whether Python can
   accept connections: tick **Private networks** and allow. To do it by hand, in an **administrator** PowerShell:
   ```powershell
   New-NetFirewallRule -DisplayName "HCI study app (port 8000)" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
   ```
   - The network must be set as **Private** in Windows: Settings → Network & internet → Wi-Fi → (the network) →
     Private network.
   - **On Linux:** find the address with `ip -4 -br addr` (e.g. `wlp108s0 UP 192.168.1.44/24`). If the `ufw`
     firewall is active (`sudo ufw status`), allow port 8000 from local networks only:
     ```bash
     sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp
     ```
     A phone hotspot may use another range (e.g. `172.20.10.x` on iPhone): add a rule for it, e.g. `from 172.16.0.0/12`.
4. **Test before the participants arrive.** Open the participant URL on another laptop or a phone. If it doesn't
   load, check steps 1–3.
5. **University Wi-Fi often blocks connections between devices** ("client isolation"), so the URL will never load
   there. Use one of these instead:
   - **A phone hotspot:** connect every laptop to the phone's hotspot. The server laptop still needs internet for
     OpenAI, which the hotspot provides.
   - **A small travel router:** connect every laptop to its Wi-Fi.

`/admin` only answers on the server laptop itself, so participants on the network cannot open it. To allow it from
other computers (not recommended), set `ALLOW_REMOTE_ADMIN=true`.

### Development

- `make dev`, then open `http://localhost:5173/admin`. Without make, use two terminals:
  `.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000` and `cd frontend; npm run dev`.
- **No API key in development:** set `LLM_PROVIDER=fake` in `.env`. The chatbot then gives canned replies, with no
  network: a question mentioning "solution", "code" or "answer" gets the full solution, and a question containing
  `FAKE_ERROR` simulates a failure.
- **To use the real API in development:** set `$env:LLM_API_KEY` in the backend terminal before starting uvicorn.

## Exports

The **Export** buttons on the experimenter page download:

| File | One row per | Content |
|---|---|---|
| `participants.csv` | participant | assignment, `time_scale` (filter out pilots), status, timestamps, background answers, debrief comment |
| `blocks.csv` | participant × block | the analysis table of SPEC §11: post-test score, solved post-test problems (0–2), help use, prediction gap (predicted − solved), perceived control, chat use and cost (version 1), times. For version 1, the help columns come from the chat (messages, replies with a full solution). For the system tutor, how its locks were opened (`unlock_by_attempt_count`, `unlock_by_timer_count`), and for both hint tutors the mean time between two hints. The protection counters: window losses and time away during training and during the post-test, PrintScreen presses, blocked pastes, full-screen exits. Only sessions that have started. |
| `attempts.csv` | submitted problem | answers, per-blank results, score, override, final score, needs review, submit reason, duration |
| `events.csv` | logged event | every action, with the payload as JSON text. Each chatbot exchange is an `llm_message` event: participant text, full reply, model, prompt version, latency, tokens, error, `cancelled`, `contains_solution`. There are also `llm_error` and `llm_limit_reached` events. The system tutor's lock logs `hint_locked`, `hint_unlocked` (reason `attempt` or `timer`, seconds since the hint) and `help_request_blocked`; `help_requested` includes the blanks at that moment. The protection logs `copy_attempt`, `paste_blocked`, `focus_lost` / `focus_back` (`away_ms`), `screenshot_key` and `fullscreen_exit`. |
| `dump.json` | — | every table as JSON, plus the block metrics |

CSV format: UTF-8, comma-separated, header row. An empty cell means missing (e.g. a skipped step). Booleans are
`True`/`False`, and timestamps are milliseconds since 1970. How each `blocks.csv` column is computed is explained
at the top of `backend/metrics.py`.

## Analysis (statistics for the paper)

`analysis/analyze.py` reads `blocks.csv` and `participants.csv` and writes a report with tables and figures.

```powershell
.venv\Scripts\python.exe -m pip install -r analysis\requirements.txt   # once (numpy, scipy, matplotlib)
# put the two exported files in analysis\data\ (this folder is gitignored), then:
.venv\Scripts\python.exe analysis\analyze.py                          # results in analysis\output\
```

- **Output:** `report.md` (every result in words, ready for the results section), `descriptives.csv`, `tests.csv`
  (statistic, p, Holm-corrected p, effect size) and 5 figures (`fig_*.png`).
- **Tests run:**
  - **RQ1:** Friedman on `post_score`, plus pairwise Wilcoxon tests with Holm correction.
  - **RQ1.2:** Spearman `full_solution_share` vs `post_score`, within each version (free chatbot, system, learner).
  - **RQ2:** Friedman on `gap` (predicted − solved), plus the same pairwise tests.
  - **Perceived control:** Friedman on `perceived_control`, plus the same pairwise tests.
  - **Manipulation check:** Wilcoxon learner vs system on `manip_check`. It is skipped when the column is empty
    (`ASK_MANIP_CHECK=false`).
  - **Effect sizes:** Kendall's W, rank-biserial r, ρ.
- **Figures:** post-test score, predicted vs solved, prediction gap, perceived control (+ manipulation check), and the
  RQ1.2 scatter plots.
- **Who is analysed:** α = 0.05. Unfinished sessions and pilots (`time_scale` ≠ 1) are excluded; use
  `--include-incomplete` / `--include-pilots` to keep them, and `--alpha 0.01` to change α. A participant missing a
  value is left out of the tests that need it (see each n).
- **No data yet?** `python analysis\simulate.py` writes FAKE exports (codes `SIM01`…) to `analysis\simulated\`. Then
  `python analysis\analyze.py --data analysis\simulated --out analysis\simulated\output`.
- **No pandas:** Windows Smart App Control blocks its compiled files on our laptop, so the script uses only Python's
  `csv` module, numpy, scipy and matplotlib.

## Everyday commands

| What | With make | Without make (Windows) |
|---|---|---|
| Run the tests | `make test` | `.venv\Scripts\python.exe -m pytest` and `cd frontend; npm run typecheck` |
| Check the problems file | `make validate` | `.venv\Scripts\python.exe scripts\validate_content.py` |
| Screenshots of every screen | `make screenshots` | `cd frontend; npm run build; cd ..` then `.venv\Scripts\python.exe scripts\take_screenshots.py` |

On Linux/macOS replace `.venv\Scripts\python.exe` with `.venv/bin/python`.

The validator fails if one of the 16 problems is missing, and the app refuses to serve problems in that case.

### End-to-end browser test

`backend/tests/test_e2e.py` starts the real app (with `TIME_SCALE=0.05` and a fresh database), creates a session on
the experimenter page, and clicks through the whole participant session in **Microsoft Edge** (Chrome on Linux/macOS).
In the version 1 block it sends two chat messages with the fake LLM provider. In the system block it opens the hint
lock once by trying the hint (blanks + Run) and once by waiting (`HINT_UNLOCK_SECONDS=50`, so 2.5 s). It also tries
the protection: a right-click, full screen and PrintScreen in the tutorial, then leaving the window and pasting in a
post-test problem. It also checks the interface: the timer in the header, Ctrl+Enter to run, "Part n of 3", the
timeout toast, and the "Submit anyway?" question when a blank is empty. Then it checks `blocks.csv`, `events.csv` (the chat log, the protection events), `attempts.csv`,
`participants.csv` and the counters on the experimenter page. It takes about 25 s.

- It uses the **built** frontend: run `make e2e` (rebuild + test), or `cd frontend; npm run build` before `pytest`.
- It is skipped when Playwright, the browser or `frontend/dist` is missing. Run `pytest -m "not e2e"` to leave it out.
- Choose the browser with `E2E_BROWSER_CHANNEL=chrome`. Set `E2E_SCREENSHOT_DIR=some/folder` to get a screenshot of every step.

### Screenshots and the design

`DESIGN.md` explains the look of the participant screens. In short: every colour, space and font size is a variable in
`frontend/src/tokens.css`, and the three versions share every rule, so the look never differs between conditions.

- **Colours:** change a colour in `tokens.css`, never directly in `styles.css`. `backend/tests/test_design_tokens.py`
  checks that every text colour keeps a 4.5:1 contrast (WCAG AA) on its backgrounds.
- **Screenshots:** `scripts/take_screenshots.py` saves all 25 participant screens at 1366×768 and 1920×1080 in
  `docs/screenshots/`. It uses real timers, the fake chatbot and a throw-away database, and takes about a minute.
  After a visible change, run it again and look at the images, especially the 1366×768 ones, which are the tightest.

## Settings (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `ADMIN_PIN` | `1234` | PIN for the experimenter page. **Change it.** |
| `TIME_SCALE` | `1.0` | Multiplies every timer. Use `0.1` for pilots (10x shorter). Applied when a session is created. |
| `ASK_MANIP_CHECK` | `true` | Ask the manipulation check question after each block. `false`: not shown, and `manip_check` is empty in exports. |
| `DB_PATH` | `data/study.db` | SQLite file (the `data/` folder is gitignored). |
| `ALLOW_REMOTE_ADMIN` | `false` | `true` lets other computers open `/admin`. By default only the server laptop can. |
| `HINT_UNLOCK_SECONDS` | `30` | System tutor: after hint levels 1–3 the button is locked this long (× `TIME_SCALE`) unless the participant tries the hint first. Must stay below 60 (3 locks < 180 s), the validator checks it. |
| `HINT_UNLOCK_REQUIRES_RUN` | `true` | System tutor: trying the hint = changing a blank **and** clicking Run. `false`: changing a blank is enough. |
| `INTEGRITY_AWAY_LIMIT_S` | `20` | The experimenter page flags a session when the participant left the window for longer than this (× `TIME_SCALE`) during one post-test problem. |
| `LLM_PROVIDER` | `openai_compatible` | `fake` = canned replies with no network (development, demos, tests). |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint. |
| `LLM_MODEL` | `gpt-4o-mini` | |
| `LLM_TEMPERATURE`, `LLM_SEED` | `0`, `42` | As deterministic as the API allows. |
| `LLM_MAX_TOKENS` | `700` | Longest reply. |
| `LLM_TIMEOUT_S` | `60` | How long to wait for the LLM server. Rate limits and server errors (429, 5xx) are retried 3 times. |
| `LLM_PRICE_INPUT_PER_M`, `LLM_PRICE_OUTPUT_PER_M` | `0.15`, `0.60` | USD per million tokens, for the cost estimate. |
| `LLM_MAX_MESSAGES_PER_STUDENT` | `10` | Chat messages per participant (whole version 1 block). No counter is shown. |

The OpenAI **API key is not a setting**: `run.py` asks for it, or reads `LLM_API_KEY` from the terminal's environment.
It is never stored in a file.

## Editing content

- `content/problems.json`: problems, reference blanks, tests and hints. Run the validator after every change,
  then **restart the server** (problems are loaded once at startup). All problems are `"review_status": "draft"`.
  Switch each one to `"reviewed"` once the team has checked it. The validator warns until then.
  - `example_display` (optional) controls how the example is shown, e.g. `"(5, 8)"`: JSON has no tuples, so
    `expected` holds `[5, 8]`. The validator checks that both mean the same values.
- `content/texts.json`: every participant-facing text (read on each page load, no restart needed).
  - Change the labels freely, but **do not rename option keys** such as `never_heard` or `weekly`: the analysis uses them.
    The validator checks them.
  - **Perceived-control statements:** `questionnaire.items`, one `{"id": "pc_1", "text": "...", "reversed": false}` per
    statement, shown in this order.
    - **Adding:** you can add statements (with a new, unique `id`).
    - **Reversed items:** `reversed: true` means the item is scored as 8 − x in `perceived_control`.
    - **Never change** an `id` or a `reversed` flag once real sessions have started: the stored answers use the ids.
  - Keys starting with `_` are never shown.
  - A `_review` entry marks a text that still needs the team's approval. **The consent and debrief texts are drafts**,
    and the validator warns until you replace them and delete their `_review` line.
  - `tutor.chat`: the chat panel's texts (placeholder, Send, "Tutor is typing…", the error and limit messages).
  - `tutor.locked_button`, `tutor.locked_help`, `tutor.locked_help_no_run`, `tutor.unlocked`: the system tutor's
    locked button. Keep `{time}` in the two help texts: it is replaced by the countdown (e.g. `0:24`).
  - `protection`: the protection messages ("Pasting is disabled in this study", the hidden-screen texts, the
    full-screen banner and its button).
  - `header`: the header's texts ("Part {n} of {total}", the step names in `header.steps`, one per step type).
    `ui` and `tutor` also hold the interface texts: the timer labels, the Submit confirmation ("{n} blanks are
    empty. Submit anyway?"), the toasts and the empty-panel sentences (`tutor.empty`). Keep the `{n}`, `{total}`
    and `{time}` placeholders. The validator checks them.
- `content/llm_prompts.json`: the version 1 chatbot's system prompt.
  - **Placeholders:** the server fills in `{statement}`, `{skeleton}` and `{blanks}` (the problem and the
    participant's current answers).
  - **Version:** change `"version"` every time you change the prompt. It is recorded with every chat message.
  - **No tutor-like restrictions:** this version represents an unrestricted chatbot, so don't add any.
  - **Reloading:** the file is read on every message, so no restart is needed.

### Writing hints (`train` problems)

`"hints": {"1": "...", "2": "...", "3": "...", "4": "..."}`. Level 1 is a small hint (orientation), level 2 a hint
(instrumental), level 3 a detailed hint (worked example / partial code), and level 4 the full solution.
- **Level 4** must be exactly the completed reference code (the validator checks this). It is shown as a code block.
- **Levels 1–3** are plain text with two formatting options:
  - `` `backticks` `` for inline code;
  - fenced blocks for multi-line code. Put the opening fence on its own line, optionally followed by `python`:
    `"Try this:\n```python\nleft, right = 0, len(xs) - 1\n```"`.

  Line breaks (`\n`) are kept.

## Troubleshooting

**`ImportError: DLL load failed ... _util_cy` (Windows, "application control policy blocked this file").**
Windows Smart App Control blocks SQLAlchemy's compiled speed-ups. Reinstall the pure-Python version (same features):

```powershell
$env:DISABLE_SQLALCHEMY_CEXT = "1"
.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps --no-binary sqlalchemy "sqlalchemy==2.1.9"
```

**Rollup "Application Control policy has blocked this file"** should not happen: `frontend/package.json` already
replaces Rollup's native binary with its WebAssembly build (`overrides`). If it comes back after an upgrade, check that
the override is still there, delete `frontend/node_modules`, and run `npm install` again.

**Participants' laptops cannot open the URL.** See "Local network setup": same network, firewall rule for port 8000
on a Private network, and no client isolation (use a phone hotspot or a small router).

**LLM status says "UNREACHABLE".** The message tells why:
- `No API key`: restart with `run.py` and type the key.
- `HTTP 401 (invalid_api_key)`: wrong key.
- `HTTP 429 (insufficient_quota)`: no credit left on the OpenAI account.
- `ConnectError`: no internet.

During a session, a failed call shows "The tutor is temporarily unavailable, please try again" to the participant and
flags the session. The app never falls back to the stored hints, because that would change the condition.

## Code map

| File | What it does |
|---|---|
| `run.py` | Starts the app for the study: asks for the API key, listens on the local network |
| `backend/config.py` | Reads the settings (`ADMIN_PIN`, `TIME_SCALE`, `LLM_*`, ...) from the environment / `.env` |
| `backend/llm.py` | LLM providers (OpenAI-compatible, fake), retries, the in-memory API key, the admin LLM test |
| `backend/chat.py` | Version 1 chatbot: checks, prompt, streamed reply, logging, `contains_solution` |
| `backend/network.py` | The LAN address for participant URLs, and the "from this laptop?" check for `/admin` |
| `backend/counterbalance.py` | `assign(n)` gives the version order and subtopic rotation for participant `n` |
| `backend/plan.py` | `build_plan(blocks, time_scale)` gives the linear list of session steps |
| `backend/sessions.py` | Session logic: create, start/advance steps, timers, forced timeouts, submissions, tutor rules |
| `backend/routes/participant.py` | Participant API: `state`, `submit`, `events`, `run`, `help`, `chat`, `texts` |
| `backend/routes/admin.py` | Experimenter API (localhost only): login, sessions, skip, delete, score override, LLM status, exports |
| `backend/metrics.py` | The `blocks.csv` metrics (one row per participant × block) |
| `backend/export.py` | The CSV / JSON exports |
| `backend/questionnaires.py` | What each questionnaire screen sends, and the checks (allowed values) |
| `backend/content.py` | Schema of `problems.json`, loading, `fill_skeleton()`, temporary placeholders |
| `backend/runner.py` | Runs code in a separate `python -I` process (2 s timeout), plus the Run button output |
| `backend/harness.py` | The small script executed inside that process |
| `backend/scoring.py` | Blank-substitution scoring (25 points per correct blank) |
| `backend/models.py`, `backend/db.py` | SQLite tables: Participant, Attempt, StepResponse, Event |
| `backend/main.py` | FastAPI app; also serves the built frontend |
| `frontend/src/ParticipantApp.tsx` | Asks the server for the current step, renders the header and the step by type, runs the one countdown |
| `frontend/src/tokens.css`, `frontend/src/styles.css` | The design tokens (colours, spacing, fonts...), then every style, using only the tokens |
| `frontend/src/steps/Header.tsx` | The header: "Part n of 3", step name, timer, progress bar |
| `frontend/src/steps/Timer.tsx` | The countdown (`useStepCountdown`) and the timer display (colours with words, screen-reader announcements) |
| `frontend/src/steps/ProblemStep.tsx` | Problem screen: blanks, Run and its output, Submit (asks if blanks are empty), submits at 0 |
| `frontend/src/steps/CodeWithBlanks.tsx` | The code with its inline blanks (Tab between blanks, Ctrl+Enter runs, no paste) |
| `frontend/src/protection.tsx` | Screenshot and copy protection: window focus, copy blocking, PrintScreen, full screen, watermark |
| `frontend/src/steps/TutorPanel.tsx` | "AI Tutor" hint panel (system and learner training): buttons, lock, hint cards |
| `frontend/src/steps/ChatPanel.tsx` | "AI Tutor" chat (version 1 training): bubbles, streamed replies, question limit |
| `frontend/src/steps/RichText.tsx` | Hint text with code, and the small Markdown renderer for chat replies |
| `frontend/src/steps/VersionIntroStep.tsx` | The screen before each part, with its picture of the AI Tutor panel |
| `frontend/src/steps/*Step.tsx` | One file per screen: consent, background, prediction, questionnaire, break, debrief |
| `frontend/src/steps/form.tsx` | Shared form pieces: answer buttons, 1–7 scales, required questions, Continue button |
| `frontend/src/steps/Toast.tsx`, `frontend/src/icons.tsx` | Short confirmations ("Answers submitted"); the few SVG icons and the spinner |
| `frontend/src/events.ts` | Event queue: batched every 2 s, retried on failure, `sendBeacon` on page close |
| `frontend/src/admin/` | Experimenter page: login, LLM status, new session, sessions list, session detail, exports |
| `scripts/validate_content.py` | Checks `problems.json`, `texts.json` and `llm_prompts.json` |
| `backend/tests/test_e2e.py` | End-to-end test: a full session in a real browser |
| `analysis/analyze.py` | Statistics: descriptives, RQ1, RQ1.2, RQ2, perceived control, manipulation check, figures, report |
| `analysis/simulate.py` | Writes fake exports to try the analysis before the study |
| `scripts/create_session.py` | Creates a participant session from the command line |
| `scripts/take_screenshots.py` | Screenshots of every participant screen at both screen sizes, into `docs/screenshots/` |
