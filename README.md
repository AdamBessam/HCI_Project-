# "Who Controls the Help?" experiment app

The current protocol, `dual-domain-mcq-v1`, compares sequential hints with freely selectable hints. Each participant completes both tutor conditions across Mendelian genetics and mechanical gear transmissions.

See [the two-domain protocol](docs/dual-domain-study.md) for bank setup, timing, exports and release validation. [SPEC.md](SPEC.md) and [the historical study-day guide](docs/study-day.md) describe the earlier Python study.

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

## Running the historical Python pilot

The commands and settings below describe `paper-aligned-v1` unless noted. For the new protocol, use the [two-domain guide](docs/dual-domain-study.md).

See the [pilot runbook](docs/pilot-runbook.md) for macOS and study-laptop setup, exports and blind review.

Build the frontend with `make build` or `npm --prefix frontend run build`. The default code runner requires a
local Docker daemon and a local image. Install the digest pinned in `.env.example` on the local daemon before the rehearsal. Use a new database for
the pilot. The corrected default is `data/paper-aligned-v1.db`.

```bash
STUDY_PROTOCOL=paper-aligned-v1 DB_PATH="$(mktemp -d)/pilot.db" .venv/bin/python run.py --host 127.0.0.1
```

On Windows PowerShell, set `$env:STUDY_PROTOCOL = "paper-aligned-v1"` and `$env:DB_PATH` to an unused path, then run
`.venv\Scripts\python.exe run.py --host 127.0.0.1`.

1. Open `http://localhost:8000/admin` and enter `ADMIN_PIN`.
2. Leave **Pilot session** checked. This also marks a pilot with ordinary timers (`TIME_SCALE=1`).
   Scaled timers always mark the session as a pilot. The CLI equivalent is `python scripts/create_session.py --pilot`.
3. Review the suggested order and rotation, create the session and open the participant link. With a loopback
   server, use `localhost:8000` with the same `/s/<token>` path.
4. In the session detail, check raw attempts, per-blank scores, full-program results and flags for review.
   A pilot step skipped with the admin control leaves an event instead of an attempt. See the [experimenter instructions](docs/experimenter-instructions.md) for withdrawal and data handling.

The countdown runs from the original start across page refreshes. At expiry the app submits the answers saved
to the server before the cutoff. The same browser tab can recover more recent local edits if the step is still
active. See [SPEC.md](SPEC.md) for the deadline rules.

### Screenshot and copy protection (all three versions)

A web page **cannot block screenshots** (PrintScreen, Snipping Tool, a phone camera). The app discourages them,
detects them and logs them, and above all keeps the hints and solutions from being copied into the post-test. On the
problem screens:
- **No copying:** the problem and the hints cannot be selected, copied, dragged or right-clicked
  (`copy_attempt`).
- **No pasting:** nothing can be pasted into the blanks; a short message says "Pasting is disabled in this study"
  (`paste_blocked`).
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
   - **A phone hotspot:** connect every laptop to the phone's hotspot.
   - **A small travel router:** connect every laptop to its Wi-Fi.

`/admin` only answers on the server laptop itself, so participants on the network cannot open it. To allow it from
other computers (not recommended), set `ALLOW_REMOTE_ADMIN=true`.

### Development

`make dev` runs the backend on port 8000 and Vite on port 5173. For trusted inputs on a local machine,
set `CODE_RUNNER=local` in the backend environment. The local subprocess can access host files and the
network. To use the Docker runner, keep the image installed and the local daemon running.

## Data and analysis

The app stores attempt rows with raw blanks, role, per-blank results, score, full-program pass status,
review flag and submission reason. The export also includes the grader version, selected context and
review reasons. Flagged automatic scores are provisional. The event log keeps raw prediction and questionnaire values and
records the level shown on every successful help reveal. Session metadata is available in the admin API,
`session_created` events and the dump's participant records.

The server saves the accepted answers and receipt timestamp in `problem_submission_pending` before
grading. The restricted export retains this record after grading so it can be checked against the
final attempt.

The session UUID is the join key in every export. `participants.csv` and `dump.json` include the captured
session provenance. `dump.json` also contains the saved plan. `responses.csv`, `attempts.csv` and `events.csv`
carry the raw records. `answers.csv` gives the questionnaire answers as a table, one row per question. `blocks.csv` contains the derived measures. Exports require an experimenter login on
the server laptop. Historical provenance is marked `legacy-unversioned`. Archival join keys only link files
within the same archive.

Pilot and recorded-cohort analysis and blind packet preparation require an explicit frozen
`--release` manifest. The documented workflow uses resolved blind judgments for unaided scores and
the automatic scores for comparison. [Pilot runbook](docs/pilot-runbook.md) ·
[Release validation](analysis/RESEARCH_RELEASE.md) · [Blind review](analysis/ADJUDICATION.md)

## Everyday commands

| What | With make | Without make (Windows) |
|---|---|---|
| Run the tests | `make test` | `.venv\Scripts\python.exe -m pytest` and `cd frontend; npm run typecheck` |
| Check the problems file | `make validate` | `.venv\Scripts\python.exe scripts\validate_content.py` |
| Screenshots of every screen | `make screenshots` | `cd frontend; npm run build; cd ..` then `.venv\Scripts\python.exe scripts\take_screenshots.py` |

On Linux/macOS replace `.venv\Scripts\python.exe` with `.venv/bin/python`.

The validator fails if one of the 16 problems is missing, and the app refuses to serve problems in that case.

### End-to-end browser test

The Playwright test starts the built app in Chrome (Edge on Windows) with a disposable database. It
creates a session through the admin page, completes all 27 steps, and checks raw attempts and logged help.
It covers pre-test refresh, optional assistance, the percentage input, all seven IMI items, the separate
manipulation check and the original browser protections.

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run build
.venv/bin/python -m pytest -m "not e2e"
CODE_RUNNER=local .venv/bin/python scripts/validate_content.py
E2E_CODE_RUNNER=docker .venv/bin/python -m pytest -m e2e
```

The backend suite includes the analysis integration check and historical metrics fixtures.
The browser test defaults to the trusted local runner. See the [rehearsal notes](docs/integration-verification.md) for the full-duration run and export reconciliation. It is skipped when Playwright, a browser or
the frontend build is absent. Use `E2E_BROWSER_CHANNEL=chrome` or `msedge` to choose a browser.

### Screenshots

`python scripts/take_screenshots.py --out /path/to/captures` captures the timed flow at 1366×768 and
1920×1080 with a full-duration pilot and a disposable database. The six [protocol screenshots](docs/screenshots/paper-aligned-v1/1920x1080) show the pre-test, the three tutor conditions, prediction and the questionnaire. The original renders and design notes
in `docs/screenshots/` and `DESIGN.md` describe the earlier interface.

## Settings (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `ADMIN_PIN` | `1234` | Change the PIN for the experimenter page. |
| `TIME_SCALE` | `1.0` | Multiplier applied when creating a session. A different value marks the session as a pilot. |
| `DB_PATH` | `data/paper-aligned-v1.db` | SQLite file. Start with a new path for the corrected protocol. Earlier schemas are refused. |
| `CODE_RUNNER` | `docker` | Restricted container. Use `local` for trusted inputs in development. |
| `CODE_RUNNER_IMAGE` | Pinned Python image digest in `.env.example` | Install the exact image locally. The runner requires a digest. |
| `ALLOW_REMOTE_ADMIN` | `false` | Allow the experimenter page from other machines. |
| `HINT_COOLDOWN_CONDITIONS` | `system` | Which tutors wait 30 s between two hint reveals: `system`, `system,learner` or `none` (decision R01). |
| `INTEGRITY_AWAY_LIMIT_S` | `20` | Time away from one post-test above which the experimenter page flags the session, scaled with `TIME_SCALE`. |

## Editing content

- `content/problems.json`: problems, reference blanks, tests and hints. Run the validator after every change,
  then **restart the server** (problems are loaded once at startup). All problems are `"review_status": "draft"`.
  Switch each one to `"reviewed"` once the team has checked it. The validator warns until then.
  - `example_display` (optional) controls how the example is shown, e.g. `"(5, 8)"`: JSON has no tuples, so
    `expected` holds `[5, 8]`. The validator checks that both mean the same values.
- `content/texts.json`: participant-facing texts. Restart the backend after an edit, since sessions are tied to the loaded wording.
  - Change the labels freely, but **do not rename option keys** such as `never_heard` or `weekly`: the analysis uses them.
    The validator checks them.
  - The seven statements use the fixed `imi_pc_1` through `imi_pc_7` identifiers and the paper's order.
    Items 2, 3, 4, 5 and 7 use `8 - raw` in the derived score.
  - Keys starting with `_` are internal. The `_review` entries on consent and debrief mark drafts that still need approval.
  - Keep the existing placeholders in the headers and messages. The validator checks them.
- `content/llm_prompts.json` and the chat modules are retained as historical code.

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

**Code runner unavailable.** Check that the local Docker daemon is running and that the configured image
is installed. The app returns HTTP 503 for a runner startup failure and preserves the submitted snapshot for recovery.

## Code map

| File | What it does |
|---|---|
| `run.py` | Serves the frontend and API on the configured address |
| `backend/config.py` | Reads the settings (`ADMIN_PIN`, `TIME_SCALE`, `CODE_RUNNER`, ...) from the environment / `.env` |
| `backend/llm.py` | LLM providers (OpenAI-compatible, fake), and credential handling for the historical chatbot |
| `backend/chat.py` | Historical chatbot code: checks, prompt, streamed reply, logging, `contains_solution` |
| `backend/network.py` | The LAN address for participant URLs, and the "from this laptop?" check for `/admin` |
| `backend/counterbalance.py` | `assign(n)` gives the version order and subtopic rotation for participant `n` |
| `backend/plan.py` | `build_plan(blocks, time_scale)` gives the linear list of session steps |
| `backend/sessions.py` | Session logic: create, start/advance steps, timers, forced timeouts, submissions, tutor rules |
| `backend/routes/participant.py` | Participant API: `state`, `submit`, `events`, `run`, `help`, `texts` |
| `backend/routes/admin.py` | Experimenter API (localhost only): login, sessions, skip, delete and exports |
| `backend/metrics.py` | The `blocks.csv` metrics (one row per participant × block) |
| `backend/export.py` | The CSV / JSON exports |
| `backend/questionnaires.py` | What each questionnaire screen sends, and the checks (allowed values) |
| `backend/content.py` | Schema of `problems.json`, loading, `fill_skeleton()`, temporary placeholders |
| `backend/runner.py` | Runs code in a restricted container or a trusted local subprocess |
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
| `frontend/src/steps/TutorPanel.tsx` | Shared tutor panel, help controls and hint cards |
| `frontend/src/steps/ChatPanel.tsx` | Historical chat panel |
| `frontend/src/steps/RichText.tsx` | Hint text with code, and the small Markdown renderer for chat replies |
| `frontend/src/steps/VersionIntroStep.tsx` | The screen before each part, with an illustration of the tutor panel |
| `frontend/src/steps/*Step.tsx` | One file per screen: consent, background, prediction, questionnaire, break, debrief |
| `frontend/src/steps/form.tsx` | Shared form pieces: answer buttons, 1–7 scales, required questions, Continue button |
| `frontend/src/steps/Toast.tsx`, `frontend/src/icons.tsx` | Short confirmations ("Answers submitted"); the few SVG icons and the spinner |
| `frontend/src/events.ts` | Event queue: batched every 2 s, retried on failure, `sendBeacon` on page close |
| `frontend/src/admin/` | Experimenter page: login, new session, sessions list, session detail, exports |
| `scripts/validate_content.py` | Checks `problems.json`, `texts.json` and `llm_prompts.json` |
| `backend/tests/test_e2e.py` | End-to-end test: a full session in a real browser |
| `analysis/analyze.py` | Statistics: descriptives, RQ1, RQ1.2, RQ2, perceived control, manipulation check, figures, report |
| `analysis/simulate.py` | Writes fake exports to try the analysis before the study |
| `scripts/create_session.py` | Creates a participant session from the command line |
| `scripts/take_screenshots.py` | Screenshots of every participant screen at both screen sizes, into `docs/screenshots/` |
