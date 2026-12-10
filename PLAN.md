# PLAN – "Who Controls the Help?" experiment app

> **Historical.** This file records the earlier implementation. See [SPEC.md](SPEC.md) for the current protocol.

## v3 – SPEC_CHANGES_v3.md (current work)

`SPEC_CHANGES_v3.md` applies on top of `SPEC_CHANGES_v2.md`; where they conflict, v3 wins. `SPEC.md` now includes it
(v3). The v2 section below stays valid for everything v3 does not mention.

**What changes:**
- **System-controlled tutor ("try the hint first", SPEC §6.1.1):** after each of levels 1–3 the button is locked until
  the participant changes a blank and clicks Run, or 30 s pass. The server enforces it and logs the locks.
  `learner` and `answer_first` are unchanged.
- **Protection (SPEC §4.1):** no copy on the problem, hints and chat replies; no paste in the blanks; a blurred overlay
  when the window is left; PrintScreen handling; full-screen request and banner; watermark; counters on the admin page
  and in `blocks.csv`. The same in all three versions.
- **UI (SPEC §3.2):** one design-token CSS file, a header with part, step, timer and progress, the same layout in all
  versions, better blanks, Run output, tutor cards and Likert buttons, accessibility, `DESIGN.md` and screenshots.
- **Unchanged:** the `learner` and `answer_first` tutor rules, counterbalancing, scoring, timers, the sandbox, the
  chatbot and the Windows workarounds.

### v3 steps (stop and report after each one)
- [x] **E1. Try each hint first** (Change 1): lock rules on the server (`HINT_UNLOCK_SECONDS`,
      `HINT_UNLOCK_REQUIRES_RUN`), 409 + `help_request_blocked`, `hint_locked` / `hint_unlocked`, lock state restored
      after a refresh, locked button with countdown and progress ring, new `blocks.csv` columns, tests.
- [x] **E2. Protection** (Change 2): copy and paste blocking, focus-loss overlay and logs, PrintScreen, full-screen
      banner, watermark, admin counters, new columns, end-to-end test.
- [x] **E3. UI** (Change 3): design tokens, layout, components, accessibility, screenshots, `DESIGN.md`.
- **v2 step D (tests) is still open.** v3 does not replace it; see decision 119.

### v3 decisions (numbering continues from v2)

118. **The v3 work is on a git branch `v3`,** created from `v2` (which is not merged into `main` yet).
     `SPEC_CHANGES_v3.md` is committed as is on `v3`. Nothing is pushed.
119. **v2 step D stays open.** Its tests (chat endpoint, limit, `contains_solution`, admin localhost restriction, key
     never in logs/exports...) are still to write when you ask for them. Each v3 step adds and updates its own tests,
     and the suite stays green after every step.
120. **SPEC.md keeps its section numbers.** v3 material is in §3.2 (UI), §4.1 (protection) and §6.1.1 (try first),
     plus rows in the §10 events, §11 columns and §12 admin lists, and the E1–E3 steps in §14.

Step E1:

121. **The unlock delay follows `TIME_SCALE`,** like every timer: `HINT_UNLOCK_SECONDS × the session's time scale`.
     Level 4 is then reachable at any scale (3 × 30 s = 90 s < 180 s), and pilots at `TIME_SCALE=0.1` wait 3 s.
     The end-to-end test (scale 0.05) waits 1.5 s.
122. **"Changed a blank since level L was shown"** means: the 4 blanks of the Run differ from the 4 blanks at the
     moment level L was shown. To know them, the help request now sends the current blanks, and `help_requested`
     stores them (`answers`, in both hint modes). A request without blanks uses the last saved draft. Typing something
     and then deleting it is not a change.
123. **A Run needs all 4 blanks filled** (existing rule: the browser says "Fill in all blanks" and does not call the
     server). Such a click is not an attempt; the timer still unlocks the button within 30 s. Changing the Run rule
     would change the problem screen in all versions.
124. **`HINT_UNLOCK_REQUIRES_RUN=false`:** changing a blank is enough. The browser enables the button as soon as a
     blank differs from the blanks at level L, and the server checks the blanks sent with the help request.
125. **When `hint_unlocked` is logged:**
     - **attempt:** at the Run that opens the lock; `seconds_since_shown` = Run time − time level L was shown.
     - **timer:** the server notices it at the participant's next help request, Run or submission of that problem
       (timeouts included). `seconds_since_shown` is the delay itself, the exact moment the button unlocked.
     - A timer that would end after the problem's deadline does not count, and a lock still closed when the problem
       ends is not logged as unlocked.
     - If the timer had already run out when an attempt arrives, the reason is `timer` (it came first).
126. **Blocked request:** HTTP 409 with `{"code": "HINT_LOCKED", "lock": ...}`, so the browser can show the right
     countdown. `help_request_blocked` (requested level, locked level, seconds since shown) is saved even though the
     request fails. A request for a level that is already shown stays a silent no-op, as before.
127. **`hint_locked`** payload: the level and `unlock_after_s` (the scaled delay).
128. **Metrics:**
     - `unlock_by_attempt_count` / `unlock_by_timer_count` count the `hint_unlocked` events of the block's training
       problems: always 0 for `learner` (no lock), empty for `answer_first`.
     - `mean_time_between_hints_s`: every gap between two consecutive hints on the same training problem, pooled over
       the block's 2 problems (browser clock when both events have it). Empty when no problem had 2 hints, and for
       `answer_first`.
     - The 3 columns come right after `time_to_first_help_s`.
129. **Run and the session lock:** the code still runs outside the lock (up to 2 s), then the lock is taken to log
     `code_run` and check the unlock, so a Run and a help request never decide the same unlock twice.
130. **Locked-state UI:** the same button in the same place, disabled, with the text "Try this hint first"; under it
     the helper text with a live `m:ss` countdown and a small progress ring; when it unlocks, a short highlight
     (none with `prefers-reduced-motion`) and an `aria-live` "Next hint available". The texts are in `texts.json`
     (`tutor.locked_button`, `tutor.locked_help`, `tutor.locked_help_no_run`, `tutor.unlocked`, `{time}` placeholder)
     and the validator checks them. The full visual redesign is E3.
131. **The validator also checks the setting:** `3 × HINT_UNLOCK_SECONDS` must be shorter than the training time
     limit, so a wrong `.env` cannot make level 4 unreachable.
132. **The `system` version intro text is unchanged** (v3 does not mention it). See the questions.

133. **A Run with an empty blank is not an attempt on the server either** (it runs nothing). This keeps decision 123
     true even for a request that does not come from our page.
134. **The end-to-end test uses `HINT_UNLOCK_SECONDS=50`** (a 2.5 s lock at scale 0.05). With 30 s (1.5 s) the test
     could be too slow to fill the blanks and click Run before the timer, and the attempt count would be flaky.
135. **`simulate.py`** fills the 3 new columns with invented values (system locks opened by attempt or timer, shorter
     gaps for learner). They are not analysed: v3 adds no statistical test.

Step E2:

136. **Where the protection applies:** on the problem screens (tutorial, training, post-test), the only screens that
     show exercises, hints or solutions. The "timed step" of the full-screen rule means these screens: the break is
     timed too, but it is a rest with nothing to protect, so it has no banner. Leaving the window is logged on every
     step (`focus_lost` / `focus_back` replace v1's `visibility_changed`), but only training and post-test problems
     count in `blocks.csv`.
137. **Copy blocking covers the whole problem screen** (title, statement, example, code, Run output, hints, chat), not
     only the statement, the hints and the chat replies: one rule is simpler, and nothing on that screen needs to be
     copied. The participant's own inputs (the blanks, the chat box) stay selectable. `copy_attempt` payload:
     `action` (`copy`, `cut`, `context_menu`, `drag`) and `area` (`problem`, `hints`, `chat`).
138. **Paste and drop in a blank** do nothing; `paste_blocked` payload: the blank `index` and `action` (`paste` or
     `drop`). The message stays 3 s.
139. **Leaving the window:**
     - **When:** the window is lost on `blur` or when the page is hidden, and back on `focus` (or when the page is
       visible again with the focus).
     - **Payloads:** `focus_lost {reason: blur | hidden}`, `focus_back {away_ms}` (browser clock).
     - **Which step:** both events are logged on the step where the window was lost. A time away is never split, and
       an absence that goes on after the problem ended (the timer submitted it) counts for that problem.
     - **The cover:** it stays after the participant is back, until they click ("Click to continue"). It covers the
       whole window, not only the two panels, so scrolling cannot show anything. It shows the timer, which keeps
       running. A focused Continue button makes it usable with the keyboard.
140. **Nothing is logged when a page opens without the focus:** only changes are tracked, so a page opened in the
     background does not count as an absence.
141. **PrintScreen:** on `keyup` (Windows does not always send `keydown`). Emptying the clipboard often fails: over
     plain HTTP on the local network the page has no clipboard access at all. The failure is ignored. During the
     2 seconds the screen says "Content hidden. Please do not take screenshots of the exercises." (`texts.json`).
142. **Full screen:**
     - **Requested by** the consent's "I agree" button (v3 says "Start"; "I agree" is the consent screen's only button).
     - **The banner** shows whenever a problem screen is not in full screen, also when full screen was never entered
       (refused, or after a refresh, which always leaves full screen).
     - **`fullscreen_exit`** is logged only when a problem screen actually leaves full screen.
     - **Without the Fullscreen API** (`document.fullscreenEnabled` false) there is no banner.
     - **The browser's own full screen (F11)** is not the page's full screen: the banner shows, and its button
       switches.
143. **Watermark:** the state now includes `participant_code`. The code is an SVG text tiled as a CSS background
     (rotated, 6% opacity, `pointer-events: none`) over the whole problem layout: the problem and the tutor.
144. **Metrics:**
     - **Counts:** `focus_lost_count_*` count `focus_lost` by the step's type. `time_away_s_*` add up the `away_ms`
       of `focus_back`; a missing or invalid value adds nothing, and so does a window lost and never got back (page
       closed).
     - **Block events:** `screenshot_key_count`, `paste_blocked_count` and `fullscreen_exit_count` count the block's
       events (in practice its training and post-test problems).
     - **Order:** the 7 columns come after `time_post_s`, as in the SPEC §11 table, before `needs_review`.
     - **Copy attempts** are only in `events.csv` (v3 lists no column for them).
145. **Experimenter page:**
     - **Counters:** the session's `blocks.csv` columns added up over the 3 blocks (the tutorial does not count).
     - **Warning:** when the longest time away during **one** post-test problem is above `INTEGRITY_AWAY_LIMIT_S` ×
       the session's time scale. Like every duration of a session, the limit follows `TIME_SCALE`: pilots at 0.1
       are flagged after 2 s.
     - **Where:** the sessions list has a "Protection" column (a few words and the red flag), and the session detail
       a line with the same.
146. **Consent:** the sentence is a new paragraph after the one that describes the problems. The consent is still a
     draft (`_review`).
147. **Texts:** a new `texts.json` section `protection` (5 texts). The validator requires it, with non-empty texts.
148. **End-to-end test:**
     - **Leaving the window:** simulated with window `blur` / `focus` events (a headless browser never loses the focus).
     - **PrintScreen:** the keyboard key.
     - **Paste:** the real clipboard and Ctrl+V.
     - **Full screen:** it works in headless Edge, so the test leaves it, returns with the banner's button, and
       leaves again (the rest of the session then shows the banner, which must not get in the way).
149. **`simulate.py`** fills the 7 columns with rare invented values. They are not analysed.
150. **The UI of the protection** (cover, message, banner) uses the current look; E3 restyles it.

Step E3:

151. **Plain CSS, no framework.** `tokens.css` holds the variables; `styles.css` uses only them. No CSS rule is
     written for a single version, except the chat's message list, which has no equivalent elsewhere.
     `test_design_tokens.py` reads the colours from `tokens.css` and checks every text/background pair for 4.5:1.
152. **Fonts:** no web font is bundled (no external services, and the app works offline). "JetBrains Mono" is used
     when installed; otherwise Consolas, then the system monospace font.
153. **One countdown, in the header.** `useStepCountdown` lives in `ParticipantApp`; the problem screen gets the
     remaining time and submits at 0. Before, each screen had its own timer. The break's timer is in the header too,
     but always neutral, since a break should not feel urgent.
154. **The header's part:** "Part n of 3" on the steps of a block; "Getting started" before the first block; "End" for
     the debriefing and the end; nothing on the break, which is between parts. The step names are in `texts.json`
     (`header.steps`, one per step type): the prediction and the questionnaire both say "Questions", as the spec asks.
155. **The progress bar** counts steps (step n of 27), not time. It is simple and the same for everyone.
156. **Timer levels** use the seconds shown: amber below 30 s, red below 10 s. The announcements ("1 minute left",
     "10 seconds left") are in a separate `aria-live` region next to the `role="timer"`, so they are read once. The timer
     on the "window left" cover does not announce, so they are not read twice.
157. **The Submit confirmation is in the page** (`role="alertdialog"`, "Keep working" focused), not `window.confirm`:
     a browser pop-up blurs the window, which the protection would log as leaving it.
158. **Ctrl+Enter** runs from any blank (Cmd+Enter on a Mac). Run with an empty blank does not call the server and
     shows "Fill in all 4 blanks before running." in the output panel, as before.
159. **Answer buttons are native radio inputs** (invisible, covering the button), not `<button>`s. The keyboard (Tab,
     arrows), screen readers and Playwright's `check()` work without any extra code. The old `ChoiceTable` and
     `RadioGroup` are gone; the techniques question is one row of buttons per technique.
160. **Hint panel height:** the AI Tutor panel is exactly the screen's height below the header, at the same place in
     all versions. Its cards or messages scroll inside it, under a dividing line. Below 1100 px wide it goes under the
     problem, at 70% of the screen's height.
161. **The newest hint card** is highlighted and scrolled into view (`scrollIntoView`, without smooth scrolling under
     `prefers-reduced-motion`). In `learner`, an opened level turns grey with "✓ Shown"; all levels otherwise look the
     same, so the look does not push towards a level.
162. **Chat replies:** a small Markdown renderer in `RichText.tsx` (paragraphs, lists, headings as bold lines, bold,
     inline code, code blocks), with no library and no HTML. The tutor's bubbles use the panel's full width and 14 px code, so
     the solution code does not wrap at 1366×768. "Tutor is typing…" stays until the reply is complete: the
     end-to-end test uses it to know that the reply is finished.
163. **Version intro pictures** are plain HTML/CSS miniatures of the panel (no image files), `aria-hidden`, 320×300 px
     in all three versions.
164. **Toasts** (3 s, bottom centre, `role="status"`, no clicks) for "Answers submitted", "Time is up: your answers
     were submitted" and the blocked paste, which had its own small message on the problem card in E2.
165. **Interface texts** are in `texts.json` (`ui`, `header`, `tutor`). The validator requires them, non-empty, with
     their placeholders. The tutorial note now mentions Ctrl+Enter and the timer at the top.
166. **Screenshots:** `scripts/take_screenshots.py` (also `make screenshots`) runs one real session with real timers
     and the fake chatbot, on a throw-away database. It moves the browser's clock forward with Playwright's `clock`
     for the amber and red timer, and hides toasts except in one screenshot. It saves 25 screens × 2 sizes
     (2.6 MB, committed in `docs/screenshots/`).

### v3 questions
None blocking. For the team:
- On Windows 11 the PrintScreen key opens the Snipping Tool by default, and the browser may then not see the key.
  The window still loses the focus, so it is logged as an absence, but the capture is taken before the screen is
  hidden. Participants use their own laptops, so we cannot change this setting. The consent sentence and the
  watermark are the real deterrents.
- The `system` version intro does not mention that each hint must be tried first; the locked button explains it.
  You may want to add a sentence to `version_intro.system` in `texts.json` (for example "After each hint, try it in
  your code before asking for the next one.").

### v3 step E1 report
- **Server (`sessions.py`):**
  - The lock is rebuilt from the events, like the hints: `closed_lock`, `check_unlock` (timer first, then attempt),
    `lock_state` (what the browser needs) and `note_run`.
  - `request_help` stores the blanks in `help_requested`, refuses a locked request with `HintLocked`
    (`help_request_blocked` is logged and saved) and logs `hint_locked` after levels 1–3.
  - `submit_problem` logs a timer unlock that happened before the problem ended.
  - The state's `tutor` has a `lock` (restored after a refresh).
- **Routes:**
  - `POST .../help` takes the blanks and returns `lock`; a locked request gets 409 `{"code": "HINT_LOCKED", "lock"}`.
  - `POST .../run` returns `hint_lock` and logs under the session lock (the code still runs outside it).
- **Settings:** `HINT_UNLOCK_SECONDS` (30, × `TIME_SCALE`) and `HINT_UNLOCK_REQUIRES_RUN` (true), in `config.py`,
  `.env.example` and the README. The validator checks the lock texts and that 3 locks fit in a training problem.
- **`blocks.csv`:** `unlock_by_attempt_count`, `unlock_by_timer_count`, `mean_time_between_hints_s` after
  `time_to_first_help_s` (system and learner; empty for `answer_first`).
- **Browser:**
  - `TutorPanel.tsx`: the locked button "Try this hint first", the helper text with a live countdown and a progress
    ring, then a short highlight and an `aria-live` "Next hint available" when it unlocks.
  - `ProblemStep.tsx` keeps the lock, because both a Run and the tutor panel change it. With
    `HINT_UNLOCK_REQUIRES_RUN=false` the browser unlocks as soon as a blank changes.
  - The texts are in `texts.json` (`tutor.locked_*`, `tutor.unlocked`).
- **Tests:** **220 passed** (`pytest`, including the browser test), up from 198.
  - **New `test_hint_lock.py` (20 tests):** first hint at once; 409 + `help_request_blocked`; retrying a shown level;
    unlock by attempt; a Run without a change, a Run with an empty blank and a change without Run do not unlock;
    `HINT_UNLOCK_REQUIRES_RUN=false`; unlock by timer; the timer wins when it came first; timer unlock logged at the
    submission, but not after the deadline; lock restored after a refresh; no lock after level 4; level 4 reachable
    in time at scales 1 and 0.1; lock reset for the next problem; learner and `answer_first` never lock; blanks
    stored in `help_requested`; the 3 metrics through the real export.
  - **Updated:** `test_tutor` (waits between system levels, `lock` in the state), `test_metrics` (system and learner
    rows with locks and gaps), `test_participant_api` (`hint_lock` in the Run response), `test_content` (2 new
    validator tests), and the end-to-end test, which opens one lock by trying the hint and one by waiting, then
    checks the new columns in the real `blocks.csv`.
- **Validator:** 0 errors, 18 warnings (the drafts, unchanged). **Frontend:** `tsc` 0 errors, build OK.
- **Checked in a screenshot:** the locked button, the helper text with the countdown and the ring, in the system
  block of the end-to-end test.
- **Not checked:** the 30-second wait with a real participant, and the "Next hint available" announcement with a real
  screen reader. The disabled button's grey text is faint; the E3 redesign handles the visual design.

### v3 step E2 report
- **Browser (`frontend/src/protection.tsx`, new):**
  - `useWindowActive` logs `focus_lost` / `focus_back` on every step.
  - `copyBlockers` turns off copy, cut, drag and the right-click menu on the problem screen, except in the blanks and
    the chat box. Text selection is off in CSS (`.protected`).
  - `usePrintScreen` hides the screen for 2 s, tries to empty the clipboard and logs `screenshot_key`.
  - `useFullscreen` watches full screen. `requestFullscreen` is called by the consent's "I agree".
  - `Watermark` tiles the participant code.
- **Problem screen (`ProblemStep.tsx`):**
  - The cover while the window is not active (until the participant clicks Continue) and for 2 s after PrintScreen.
  - The full-screen banner with its button, the "Pasting is disabled" message, and the watermark.
  - `CodeWithBlanks.tsx` blocks paste and drop in the blanks.
- **Server:**
  - **Events:** the browser may send the 6 protection events (`visibility_changed` is gone), and the state includes
    `participant_code`.
  - **`blocks.csv`:** 7 new columns after `time_post_s`.
  - **Experimenter page:** the counters, and the warning above `INTEGRITY_AWAY_LIMIT_S` (new setting, 20 s ×
    `TIME_SCALE`) in the sessions list and the session detail.
- **Texts:** the `protection` section, and the consent sentence. The validator checks the section.
- **Tests:** **228 passed** (`pytest`, including the browser test), up from 220.
  - **New `test_integrity.py` (5 tests):** the browser's protection events are stored and `visibility_changed` is
    ignored; `participant_code` in the state; the counters and the warning on the experimenter page (list and
    detail); the new columns in `blocks.csv`.
  - **Updated:**
    - `test_metrics`: protection events in block 2, the session summary and its warning (with `TIME_SCALE`), and
      invalid away times ignored.
    - `test_participant_api`, and `test_content` (the validator checks the `protection` texts).
    - **The end-to-end test** now includes:
      - in the tutorial: text selection off, a logged right-click, the watermark, leaving full screen and returning
        with the banner's button, PrintScreen;
      - in a post-test problem: leaving the window (cover, then Continue) and a blocked Ctrl+V paste;
      - at the end: the new columns, the protection events in `events.csv`, and the counters on the experimenter page.
    - The browser test passed 5 times in a row.
- **Validator:** 0 errors, 18 warnings (the drafts, unchanged). **Frontend:** `tsc` 0 errors, build OK.
- **Checked in screenshots:** the watermark on a training problem, the cover with the timer, and the banner.
- **Not checked:**
  - A real window switch (Alt+Tab), PrintScreen and the Snipping Tool on a real Windows laptop (the test simulates
    them).
  - Other browsers than Edge (Chrome, Firefox, Safari on participants' laptops).
  - A real participant's reaction to the full-screen request.

### v3 step E3 report
- **Design system:** `frontend/src/tokens.css` (new) holds the colours, 4/8 px spacing, radii, font sizes, shadows and
  layout sizes. `styles.css` was rewritten to use only the tokens. The admin page keeps its layout with the new
  colours.
- **New components:**
  - `Header.tsx`: part, step, timer, progress bar.
  - `Timer.tsx`, rewritten: `useStepCountdown`, `mm:ss`, levels with words, announcements.
  - `Toast.tsx`; `icons.tsx` (6 SVG icons and the spinner).
  - `RichText.tsx`: hint text, plus the Markdown renderer for chat replies.
  - `VersionIntroStep.tsx`: the intro text with its picture of the panel.
- **Rewritten screens:**
  - `ParticipantApp`: the header, one countdown, toasts.
  - `ProblemStep`: 60/40 or centred layout, "No help in this part", the shortcut hint, the in-page Submit
    confirmation, Run output blocks.
  - `CodeWithBlanks`: "…", Ctrl+Enter.
  - `TutorPanel`: the learner list, the newest card highlighted and scrolled to, empty states.
  - `ChatPanel`: bubbles, Markdown, typing dots, a growing input.
  - `form.tsx`: answer buttons, Likert rows, required questions, Continue with a spinner. Background, questionnaire,
    prediction and break use them.
- **Texts:** new keys in `ui`, `tutor` and a new `header` section. The validator requires them (with placeholders).
- **Docs:** `DESIGN.md` (new) gives the rationale for each choice, with Nielsen's heuristics and the "identical
  versions" rule, and a table of all screenshots at both sizes. Also README (status, design section, commands,
  content, code map), SPEC §13 (the script), `make screenshots`.
- **Tests:** **255 passed** (`pytest`, including the browser test), up from 228.
  - **New `test_design_tokens.py` (26 tests):** the contrast formula, and 25 text/background pairs at 4.5:1 or more
    (lowest: 5.7:1).
  - **`test_content`:** one new validator test for the interface texts (empty text, missing key, missing `{n}` /
    `{total}`, incomplete `header.steps`, missing `header` section).
  - **The end-to-end test now also checks:** the timer in the header, Ctrl+Enter instead of the Run button,
    "Part n of 3" on each intro, the timeout toast after the tutorial, and the "1 blank is empty. Submit anyway?"
    question (then "Submit anyway") for the block 3 post-test with an empty blank.
  - The browser test passed 4 times in a row.
- **Validator:** 0 errors, 18 warnings (the drafts, unchanged). **Frontend:** `tsc` 0 errors, build OK.
- **Screenshots:** 25 screens × 2 sizes in `docs/screenshots/`. All 50 were looked at. Fixed after looking:
  - At 1366×768 the problem page scrolled by 29 px. The panel's height did not count the progress bar, and the page
    had 48 px of bottom padding.
  - In `learner`, an older card seemed to slide under the level buttons when the newest card scrolled into view. Now
    a dividing line separates the controls from the cards, and the title from the messages in the chat.
  - The solution code in a chat reply wrapped. The tutor's bubbles now use the full width, with 14 px code.
  - The consent page scrolled by 30 px at 1366×768 (narrow cards had a 32 px top margin).
  - Left as is, and described in `DESIGN.md` §10: at 1366×768 the two 11-line skeletons still make the page about
    30 px taller than the screen. Run and Submit stay visible.
- **Not checked:**
  - A real screen reader (NVDA or Narrator) on the announcements.
  - Browsers other than Edge.
  - **Windows display scaling:** a 1920×1080 laptop at 125% or 150% shows the app at 1536×864 or 1280×720 CSS pixels.
    The layout keeps two columns down to 1100 px, but the page scrolls more at 720 px high. Worth a look on the
    participants' laptops during the pilot.

## v2 – SPEC_CHANGES_v2.md

`SPEC_CHANGES_v2.md` updates the app for the final paper. `SPEC.md` now includes it (v2, then v3); where they
differ, `SPEC_CHANGES_v2.md` wins over v1 and `SPEC_CHANGES_v3.md` wins over both. Everything below the v2 section
describes v1 and stays as history.

**What changes:**
- **Measures (final paper):** no pre-test (27 steps, ~45 min), the outcome is the post-test score, the prediction is
  a number of problems (0–2) with `gap = predicted − post_solved`, and the questionnaire uses the paper's 3
  perceived-control statements. The manipulation check stays behind a flag, `ASK_MANIP_CHECK`.
- **Version 1 (`answer_first`):** becomes a free chatbot backed by OpenAI GPT-4o mini. It has a streaming chat, a
  question limit, an API key asked by `run.py` and never stored, full logging, a cost estimate and an LLM status on
  the admin page.
- **Unchanged:** `system` and `learner` (stored hints, buttons, no LLM), counterbalancing, scoring, timers, the
  sandbox and the Windows workarounds.
- **Local network:** participants use their own browser. `run.py` listens on `0.0.0.0`, the admin page shows the LAN
  URL, and `/admin` is localhost-only by default.

### v2 steps (stop and report after each one)
- [x] **A. Flow and measures without the LLM** (Changes 1, 2, 3, 7): plan without pre-test, prediction 0/1/2,
      perceived-control statements with `reversed` flags, `ASK_MANIP_CHECK`, consent, version intro and prediction texts.
- [x] **B. LLM and network** (Changes 4, 5): `backend/llm.py` (OpenAI-compatible + fake), `content/llm_prompts.json`,
      `run.py`, streaming chat panel, question limit, logging, `contains_solution`, cost, admin LLM status, LAN URL,
      localhost-only admin.
- [x] **C. Metrics, exports, analysis** (Change 6): final `blocks.csv` columns, `answer_first` help metrics, `llm_*`
      columns, `analyze.py` (RQ1 on `post_score`, RQ1.2 in all 3 versions, RQ2, perceived control, conditional
      manipulation check), `simulate.py`, report and figures.
- [ ] **D. Tests:** update the existing ones and add the tests listed in SPEC §14 (chat with the fake provider, limit,
      `contains_solution`, `answer_first` metrics, admin localhost restriction, API key never in logs/exports, e2e with
      one chat message). Everything green, plus the validator.

### v2 decisions (numbering continues from v1)

77. **The v2 work is on a git branch `v2`.** The repository already existed with everything committed, so step 0 only
    committed `SPEC_CHANGES_v2.md` on `main`. Every later commit is on `v2`; merge it into `main` when the team is
    happy (`git checkout main; git merge v2`). Nothing is pushed.
78. **SPEC.md keeps its section numbers** (the code comments cite "SPEC §11", "§9"…). The v2 material is added as
    §3.1 (launcher, network), §6.2 (chatbot) and §11.1 (analysis), or inside the existing sections.
79. **The test suite stays green after every step.** The tests a step breaks are updated in that step. Step D adds the
    new tests it lists and reviews coverage.
80. **`blocks.csv` between steps A and C.**
    - **Step A** already applies the columns that Changes 2 and 3 define, so an export is never wrong in between:
      - `gap = predicted − post_solved`, with a new `post_solved` column;
      - `perceived_control` replaces `imi_choice`;
      - `manip_check` is empty when the question is off.
    - **Step C** does the rest of Change 6: it removes `pre_score`, `gain` and `time_pre_s` (always empty after step A),
      adds the `llm_*` columns and the `answer_first` help metrics, and changes the analysis.
    - **Only change made to the analysis in step A:** `imi_choice` is renamed to `perceived_control` in `analyze.py`
      and `simulate.py`, so they keep running.
81. **The `pre` problems stay required.** `EXPECTED_PROBLEM_IDS` is unchanged, and the validator and the app still check
    the 3 `pre` problems; the plan just doesn't use them. The `pre_test` step type is gone from the plan, its time
    limit and the frontend.
82. **`post_solved`** = number of the block's post-test problems with final score 100 (after any override). It is
    empty unless both post-test problems were submitted: a skipped problem would otherwise count as unsolved. `gap` is
    empty when `predicted` or `post_solved` is.
83. **Prediction screen:** 3 radio buttons labelled 0, 1, 2 (plain numbers; the question is in `texts.json`).
    Nothing is pre-selected and Continue stays disabled until a choice is made, as with the old slider.
84. **Perceived-control items.**
    - **Format:** `texts.json` → `questionnaire.items` is a list of `{"id", "text", "reversed"}`. Answers are stored
      under each item's `id` (`pc_1`, `pc_2`, `pc_3`).
    - **Checks:** the server checks the answers against the current `texts.json`. The validator checks that ids are
      unique and simple (lowercase letters, digits, `_`, not `manip_check`), that texts are not empty, and that flags
      are booleans.
    - **Score:** `perceived_control` = mean of the answered items, each reversed (8 − x) when its flag in the current
      `texts.json` says so.
    - **Rule:** don't change ids or flags once real sessions have started. Adding a new item is fine.
85. **`ASK_MANIP_CHECK`** is read like the other settings (`true`/`false`, also `1`/`0`, `yes`/`no`) and used at
    request time. The state tells the browser whether to show the question. When it is off, the server ignores any
    `manip_check` value.
86. **Consent (still a draft):** the duration is now about 45 minutes. A new paragraph says that one part uses
    OpenAI's GPT-4o mini, that chat messages are sent to OpenAI and recorded for the study, and that participants must
    not write personal information in the chat.
87. **Debrief (still a draft) is updated too.** It described the old answer-first version and said the hints were the
    same in all three parts, which is no longer true. It now describes the chatbot and says the hints of the other two
    parts were prepared in advance.
88. **Between steps A and B, `answer_first` is inconsistent.** Its intro already says "chat with the AI tutor", but the
    panel is still the old one-button tutor until step B. Don't run pilots before step B.
89. **Start v2 with a fresh database.** A v1 database has 30-step plans with `pre_test` steps, which the v2 frontend no
    longer renders. This laptop has no `data/study.db`, and the tests always use a fresh one.

Step B:

90. **One lock per session instead of one global lock.** Several participants now run at once. With a global lock, one
    participant's slow scoring (up to ~10 s with infinite loops) could delay another's submit past the 5-second grace.
    Creating a session has its own lock, so participant numbers stay unique.
91. **The chat endpoint is a POST that streams server-sent events.** The browser reads them with `fetch` (EventSource
    cannot POST). The session lock is held only for the checks. The reply streams without it, and the exchange is
    logged when it ends.
92. **What counts towards the question limit:**
    - **Counted:** every message except failed calls (an error doesn't use up a question). Cancelled ones count.
    - **Reaching it:** when the 10th message is logged, `llm_limit_reached` is logged once, and the reply's `done`
      event tells the panel to lock.
    - **After the limit:** a message gets a `limit` event, and nothing is sent to the LLM.
    - **Simultaneous messages:** the server has no "already waiting" guard; the Send button is disabled while a reply
      comes. Two simultaneous requests could at most exceed the limit by one.
93. **Chat history:**
    - **What is kept:** only completed exchanges (no errors, no cancelled ones). They are sent back to the LLM and
      restored after a refresh.
    - **Scope:** one problem (one step), so the history resets for the next problem.
94. **Prompt filling:**
    - `{statement}` = title + statement + the example as shown.
    - `{skeleton}` = the skeleton in a Python code block, with the blanks shown as `____1____` … `____4____`.
    - `{blanks}` = `Blank 1: …` lines, with `(empty)` for an empty blank.

    The default prompt is the spec's text, with line breaks instead of " / ". `content/llm_prompts.json` (version "v1")
    is read on every message.
95. **Logged measures:**
    - **`latency_ms`:** from the request to the end of the reply (or the failure).
    - **Tokens:** from OpenAI's usage (`stream_options.include_usage`). The fake provider counts words.
    - **`model`:** `gpt-4o-mini`, or `fake`. The event also records `provider`.
96. **Retries and errors:**
    - **Retried:** only HTTP 429 and 5xx, 3 times (after 1, 2 and 4 s).
    - **Not retried:** network errors and timeouts fail at once, because retrying a 60 s timeout would eat the
      3-minute problem timer.
    - **Error messages:** only the HTTP status and OpenAI's error code (e.g. `HTTP 401 (invalid_api_key)`). OpenAI's
      own messages can quote part of the key, so they are never kept, and a scrub also removes the key from any text.
97. **Cancellation:** the reply stops when the problem's deadline + 5 s grace passes (checked by the server), or when
    the browser closes the connection. The chat panel aborts its request when the problem ends: Submit, timer, or
    leaving the page. Either way, an `llm_message` is logged with `cancelled: true` and the partial reply.
98. **`contains_solution`:**
    - **Which blocks:** fenced blocks marked `python`/`py`, or unmarked.
    - **The check:** each block runs in the existing sandbox against the hidden tests, in a background thread.
    - **Its value:** `null` until the check is done; `false` at once when the reply has no code block.
    - **Which replies:** any reply with code is checked, including cancelled (partial) ones.
99. **Fake provider:**
    - **The rule:** a question with "solution", "code" or "answer" gets the full reference solution in a code block;
      one with `FAKE_ERROR` fails; any other question gets a fixed hint.
    - **Where the solution comes from:** the reference code is passed as `solution_code`, which the real provider
      ignores (it is never sent).
100. **API key:**
     - **Environment:** `llm.py` removes `LLM_API_KEY` from `os.environ` at import, and `config.py` ignores it in
       `.env` (with a warning).
     - **Sandbox:** it gets an environment without the key. Defence in depth: participant code could otherwise print
       it with Run.
     - **No key typed:** the app still starts, and the LLM status box says the key is missing.
101. **Admin LLM status:**
     - **When it's tested:** automatically when the admin page opens, and with "Test LLM" (a tiny prompt, a fraction of
       a cent).
     - **The warning:** the New session card warns when the last test failed, without blocking creation.
     - **Cost:** tokens × the configured prices, per session in the list's chat column, and in total in the status box.
102. **LAN URL:** the server asks the operating system which network card leads out (a UDP socket, nothing is sent)
     and uses the port the admin page was opened on. The URL is shown in New session and in the session detail, and
     `create_session.py` prints it too.
103. **`/admin` is localhost-only.** The admin API (login included) and the `/admin` page answer 403 to other computers
     unless `ALLOW_REMOTE_ADMIN=true`. With `make dev`, requests come through Vite's proxy from 127.0.0.1, so they
     count as local. In tests, the TestClient now uses the address 127.0.0.1.
104. **What the state sends for `answer_first`:** `state.chat` (messages + `limit_reached`) replaces `state.tutor`.
     The help endpoint refuses every level for `answer_first`: there is never a fallback to the stored hints.
105. **Chat rendering:**
     - **Format:** replies use the hint mini-format (code blocks, inline code) plus `**bold**`. Bold is enabled only for
       chat replies, so the system/learner hints render exactly as before.
     - **Input:** Enter sends, Shift+Enter makes a new line, and the text box is limited to 1000 characters.
106. **Tests in step B:** only the tests B breaks were updated: the `answer_first` tutor rules, the fixtures (fake
     provider, local client address) and the end-to-end chat. Everything else was checked with a throwaway script
     (47 checks); step D turns those checks into real tests.
107. **`run.py` serves the app object directly** (no `--reload`), so the key typed in memory reaches the app.
     `make serve` runs it. `make dev` uses `uvicorn --reload`, so in development use `LLM_PROVIDER=fake`, or set
     `LLM_API_KEY` in that terminal.

Step C:

108. **`blocks.csv` column order** follows the SPEC §11 table: assignment, scores, help measures, prediction,
     questionnaire, `llm_*`, times, `needs_review`.
109. **`answer_first` help measures:**
     - **`help_requests` and `llm_messages`:** both count every message sent, failed or cancelled ones too (the
       participant did ask for help), so they are equal. `llm_messages` is kept because the spec lists it in the
       `llm_*` group.
     - **Not the limit's count:** the question limit ignores failed calls (decision 92), so the limit's count can be
       lower.
110. **"First reply" for `jumped_to_solution_count`:** the first message on that problem that did not fail. A failed
     message got no reply.
111. **`time_to_first_help_s` for the chat:**
     - **Start and end:** from `problem_shown` to the moment the first message was sent.
     - **Clock:** the browser time sent with the message (`ts_client`).
     - **Without a browser time:** the server time of the event minus its latency, because `llm_message` is logged
       when the reply ends.
112. **`contains_solution` in the metrics:** only `true` counts. `null` (check not finished yet, or failed) counts as
     "no solution". The check takes a few seconds after a reply, so this only matters for an export taken right
     after a chat.
113. **`llm_mean_latency_ms`:** mean over complete replies only; failed and cancelled ones are left out, because
     their time is not a reply time.
114. **`llm_cost_usd`:** the sum over all of the block's messages, rounded to 6 decimals. Failed and cancelled calls
     report no tokens, so they count as 0; the real cost of a cancelled reply is slightly underestimated.
115. **Empty `llm_*` columns:** for `system` and `learner` blocks they are empty. An `answer_first` block without any
     message has `llm_messages` 0, `llm_cost_usd` 0 and an empty `llm_mean_latency_ms`.
116. **Analysis:**
     - **Test order in `tests.csv`:** RQ1, RQ1.2 (3 versions), RQ2, perceived control, then the manipulation check.
       The check is skipped, with a sentence in the report, when `manip_check` has no data.
     - **Version 1's label** in the report and figures is "Free chatbot".
     - **Figures:** post-test score, predicted vs solved (it replaces the old pre/post figure), gap (in problems,
       −2 to 2), perceived control + manipulation check, and RQ1.2 with one panel per version.
     - **Report:** it also gives the mean chat use and the estimated total cost.
     - **Old exports:** a missing column is read as empty instead of crashing.
117. **`simulate.py`:** the invented effects now include chat use for version 1, two post-test problem scores per
     block (`post_solved` = scores of 100), and a prediction of 0–2. The data are still fake, with codes `SIM…`.

### v2 questions
None blocking. For the team, before the study:
- The consent wording about OpenAI (what is sent, how long OpenAI keeps it) needs the team's and the supervisor's approval.

### v2 step A report
- **Plan:** `plan.py` builds 27 steps with no `pre_test`. The `pre` problems stay in `problems.json`, validated but unused.
- **Prediction:**
  - `questionnaires.py` accepts 0, 1 or 2.
  - The screen shows 3 radio buttons instead of the slider; nothing is pre-selected and Continue is disabled until a choice.
- **Perceived control:**
  - `texts.json` has the 3 paper statements as `{"id", "text", "reversed"}` (pc_2 reversed).
  - The server validates answers against them, and `metrics.perceived_control` reverses by the flag.
  - The validator checks the items: unique simple ids, non-empty texts, boolean flags.
- **`ASK_MANIP_CHECK`:** in `config.py` and `.env.example`. The state sends `ask_manip_check`, the screen hides the
  question when it is false, and the server then drops any `manip_check`.
- **`blocks.csv`:** new `post_solved`; `gap = predicted − post_solved`; `perceived_control` replaces `imi_choice`;
  `manip_check` is empty when not asked (decision 80). The admin session detail shows the same.
- **Texts (Change 7):**
  - consent: 45 minutes, plus the GPT-4o mini paragraph;
  - the `answer_first` version intro;
  - the prediction question;
  - the debrief, updated to describe v2.

  Consent and debrief are still drafts.
- **Tests:** **197 passed** (`pytest`, ~105 s with the browser test), up from 194.
  - **Updated:** plan (27 steps, pre problems unused), questionnaires, metrics (a rewritten hand-made session), the
    participant and admin APIs, models, tutor, content/validator, and the end-to-end test.
  - **New:** prediction 0–2, items read from `texts.json`, manipulation check off (in `check_answers` and through the
    API), `post_solved` (with an override, and with a skipped problem), reversed flags, and validator errors for bad items.
- **Validator:** 0 errors, 18 warnings (the 16 draft problems, plus consent and debrief). **Frontend:** `tsc` 0 errors,
  `vite build` OK.
- **Checked in the end-to-end screenshots:** the new consent paragraph, the prediction radio buttons, and the
  questionnaire with 3 statements plus the manipulation check.
- **Not yet consistent (step B):** `answer_first` training still uses the old button tutor, although its intro now
  talks about a chat. **Step C:** `pre_score`, `gain` and `time_pre_s` are still exported (always empty), and
  `analyze.py` still runs RQ1 on `gain`.

### v2 step B report
- **Backend:**
  - **New modules:**
    - `llm.py`: the OpenAI-compatible and fake providers, retries, the in-memory key, cost, and the admin test.
    - `chat.py`: checks, prompt, SSE stream, logging, `contains_solution`, and LLM use per participant.
    - `network.py`: the LAN address and the localhost check.
    - `content/llm_prompts.json`: the system prompt.
  - **Changed:**
    - `sessions.py`: per-session locks, no stored hints for `answer_first`, chat history and limit helpers,
      `state.chat`.
    - Participant route `POST /api/session/{token}/chat`.
    - Admin: localhost-only, `GET /api/admin/llm`, `POST /api/admin/llm/test`, LLM use and cost per session, and
      `participant_url` with the LAN address.
    - `runner.py`: the sandbox gets an environment without the key.
    - `config.py`: the LLM settings and `ALLOW_REMOTE_ADMIN`; the key is ignored in `.env`.
- **`run.py`:** asks for the key with `getpass` (or reads `LLM_API_KEY`), then starts uvicorn on `0.0.0.0:8000`
  (`--host`/`--port`). Started for real with the fake provider: it served `/api/health` and `/admin` and printed both
  addresses.
- **Frontend:**
  - `ChatPanel.tsx`: message list, streamed reply, "Tutor is typing…", the unavailable message, the limit message and
    a disabled input, Enter to send, and a cancelled request when the problem ends.
  - The admin page: the "LLM status" box with Test LLM and the total cost, a warning in New session, the participant
    URL with the LAN address, a chat (cost) column with an LLM-error flag, and LLM use in the session detail.
  - The chat texts are in `texts.json` (`tutor.chat`), and the validator checks them and `llm_prompts.json`.
- **Tests:** **197 passed** (`pytest`, including the browser test). The updated tests are the `answer_first` rules,
  the fixtures and the end-to-end test, which now sends 2 chat messages (fake provider) and checks the chat log in
  `events.csv`, including `contains_solution` = [false, true].
- **Throwaway check script, 47/47** (not committed; step D turns it into tests):
  - **Chat:** the SSE stream, history, prompt content (statement, skeleton, blanks; no participant code or token),
    the payload fields and `ts_client`.
  - **Measures:** `contains_solution`, the limit (`llm_limit_reached` logged once, then a `limit` event), and errors
    (`llm_error`, the admin flag, not counted).
  - **Cancellations:** after the deadline, and when the page is left mid-reply.
  - **Refusals:** 409 in a system block, 422 for an empty or too long message.
  - **Admin:** 403 for `/admin` and its API from another computer, and the LAN URL.
  - **The key:** never in exports, not readable in the sandbox, removed from the environment, and ignored in `.env`.
  - **The OpenAI provider against a mock server:** streamed pieces and usage, the request body and Bearer header,
    429 retries, 503 failing after 3 retries, a 401 reduced to its code, and no connection.
- **Validator:** 0 errors, 18 warnings (unchanged). **Frontend:** `tsc` 0 errors, `vite build` OK.
- **Checked in the screenshots:** the chat with a hint reply and with a full-solution code block; the admin page with
  the LLM status, the LAN URL and "2 ($0.0001)" in the sessions list.
- **Not checked:**
  - **The real OpenAI API:** there is no key on this laptop. The first real check is the admin "Test LLM" button with
    the team's key.
  - **Two participant laptops on a real network:** firewall, Wi-Fi isolation.
  - **The `getpass` prompt:** it needs a console.
- **Still for step C:** `blocks.csv` has no `llm_*` columns yet, and the `answer_first` help metrics still read the
  hint clicks, so they are 0.

### v2 step C report
- **`blocks.csv`:**
  - **Final columns:** `pre_score`, `gain` and `time_pre_s` are removed. `llm_messages`, `llm_mean_latency_ms` and
    `llm_cost_usd` are added (`post_solved`, `perceived_control`, `predicted` 0–2 and the new `gap` came in step A).
  - **`metrics.py`:** it now has `hint_metrics` (system/learner, unchanged definitions) and `chat_metrics`
    (`answer_first`, from the `llm_message` events). The export and the admin session detail use them.
- **Analysis:** `analyze.py` runs RQ1 on `post_score`, RQ1.2 within each of the 3 versions, RQ2 on `gap`, perceived
  control, and the manipulation check (only if asked). The report wording and the 5 figures are updated (checked by
  eye on simulated data: no label collisions, versions named, colours unchanged).
- **`simulate.py`:** v2 format, with invented chat use for version 1.
- **Tests:** **198 passed** (`pytest`, including the browser test).
  - **`test_metrics`:** block 1 is now a chat. It covers a failed first message, a cancelled reply, a message without
    a browser time, latency, cost, "first reply", and empty blocks of both kinds.
  - **`test_analyze`:** the new analyses, plus a new test for the skipped manipulation check.
  - **End-to-end:** it checks block 1's chat measures in the real export (share 0.5, 1 jump, 2 messages, cost > 0).
- **Validator:** 0 errors, 18 warnings (the drafts, unchanged). **Frontend:** `tsc` 0 errors, build OK.
- **On 24 simulated participants (invented effects, the numbers mean nothing):**
  - **Found, as built into the fake data:** RQ1 χ²(2) = 20.16, p < .001; RQ2 χ²(2) = 13.61, p = .001; perceived
    control χ²(2) = 28.08, p < .001; manipulation check p = .001.
  - **RQ1.2:** ρ from −0.12 to −0.46 across the 3 versions.

## What the app does (in my own words, v1)

A local web app that runs one participant at a time on the study laptop for a ~50-minute session.
Participants solve short Python problems by filling 4 inline blanks in a code skeleton. Each blank
is one step of an algorithmic technique (two pointers, sliding window, prefix sums), worth 25 points.

The session has 3 blocks. Each block uses one subtopic and one tutor version. A block goes:
pre-test (1 problem, no help), then version intro, then 2 training problems with the "AI Tutor" panel,
then a prediction of the post-test score, then post-test (2 problems, no help), then a short questionnaire.
The 4 hint levels are the same pre-written texts in every version. The only thing that changes is who decides
which level is shown:
- `answer_first`: the first click shows the full solution;
- `system`: each click reveals the next level, 1 → 4;
- `learner`: the participant opens any of the 4 levels in any order.

Which version and subtopic each block gets is counterbalanced from the participant number (6 orders × 3 rotations).

The server owns the session. It builds a fixed linear plan of steps when the session is created. The frontend
only asks "what is my current step?" and renders it. Timers are enforced from the server's start time, so a
refresh resumes exactly where the participant was, and going back is impossible. Answers are scored
automatically by blank substitution: blank *i* is correct if the reference program, with only blank *i* replaced
by the participant's answer, passes all hidden tests. Correctness is never shown to the participant. Every
action is logged. An experimenter page creates sessions, shows progress, lets the experimenter override
scores, and exports CSVs. The analysis compares learning gain (post − pre, RQ1), the effect of reaching the
full solution (RQ1.2), and prediction gap (RQ2) across the 3 versions.

## Architecture

```
browser (React + Vite + TS, Milestone 2+)
   │  GET state / POST submit, events, run       (JSON over /api)
   ▼
FastAPI (backend/main.py, routes/)            config.py  ← env vars / .env
   ├── routes/participant.py  state / submit / events / run / texts  (thin: calls sessions.py)
   ├── sessions.py        create session, start/advance steps, timers, forced timeouts, submissions
   ├── counterbalance.py  assign(n) → order, rotation, [(version, subtopic) ×3]
   ├── plan.py            build_plan(blocks, time_scale) → list of step dicts
   ├── content.py         Problem schema (pydantic), load_problems(), fill_skeleton()
   ├── runner.py          run_function(): runs code in a subprocess (python -I, temp dir, 2 s)
   │     └── harness.py   the script executed inside that subprocess
   ├── scoring.py         values_match(), find_failures(), score_answers() (blank substitution)
   ├── metrics.py/export.py  (Milestone 5) blocks.csv etc.
   └── db.py + models.py  SQLModel on SQLite (data/study.db)
content/problems.json, content/texts.json   ← editable without touching code
scripts/validate_content.py                  ← checks problems.json
```

**Tables** (`backend/models.py`):
- `Participant`: one row per participant, which is also the session. It holds the code (`P07`), the URL
  token, the assignment, the plan (JSON), the current step index, the current step start time and the status.
- `Attempt`: one row per submitted problem. It holds the raw answers, per-step results, score,
  full-program result, `needs_review`, `override_score` and the submit reason.
- `StepResponse`: answers to non-problem steps (background, prediction, questionnaire, debrief…), stored as JSON.
- `Event`: the log from SPEC §10.

**A plan step** is a dict:
`{index, type, block_index, version, subtopic, problem_id, time_limit_s}`.

## Decisions (things the spec left open; I took the simplest option)

1. **Repo root is this folder** (`Projet_HCI/`), not a nested `hci-tutor/` folder.
2. **One `Participant` row is one session.** There is no separate Session table. Events reference `participant_id` as in §10.
3. **`block_index` is 1-based** (1, 2, 3). It is `None` for steps outside blocks (consent, tutorial, break…).
4. **Time limits are scaled when the plan is built.** The plan stores `base × TIME_SCALE`, and the participant row stores
   the `time_scale` used. Restarting the server with a different `TIME_SCALE` therefore doesn't change a running session.
5. **Problem order inside a block is fixed:** train1 → train2, post1 → post2. Problem ids come from the subtopic
   (`tp_`, `sw_`, `ps_` + `pre`, `train1`, `train2`, `post1`, `post2`).
6. **Only problem steps have enforced timers.** The break countdown is soft: Continue is always available, and the
   step doesn't advance automatically at 0. The frontend knows this from the step type, so the plan has no extra field.
7. **Float comparison:** a problem can set an optional field `round_decimals` (e.g. `2` for "round to 2 decimals").
   When it is set, float results are rounded to that many decimals before comparing with `abs_tol=1e-6`.
   Otherwise floats are compared with `abs_tol=1e-6` directly. Ints and floats compare numerically (13 == 13.0).
   Booleans only match booleans (`True` ≠ `1`). Tuples and lists are equal if their elements match.
8. **`example` is a single object**, as in the §7.1 schema. For the two problems with two examples (`tp_train2`,
   `tp_post2`), the second example goes in the statement and the tests. Run uses the first one.
9. **The tutorial problem has `subtopic: null`.** It is scored and stored like any problem, but metrics ignore it.
10. **How the subprocess runs:** the runner sends `code + function name + args` as JSON on stdin to `backend/harness.py`,
    started as `python -I -X utf8` in a fresh temp dir. The harness `exec`s the code (it doesn't import it), captures what the
    participant prints, and returns results on one marked JSON line. The 2-second timeout covers the whole run (all tests
    in one process). A timeout means every test in that run fails. On Linux/macOS, `RLIMIT_CPU` and `RLIMIT_AS` (512 MB) are also set.
11. **Answers are stripped, and newlines are replaced by spaces** before being inserted into the skeleton (blanks are
    single-line inputs). An empty blank is incorrect and nothing is run for it. The full program is only run when all 4 blanks are filled.
12. **Run output** shows what the code printed, then `Returned: <repr>`. Errors appear as `Line N: Type: message`, where the
    line number refers to the participant's code. Output is truncated to 500 characters. The expected value is not shown and there
    is no ✓/✗, so Run gives no correctness feedback. If a blank is empty, Run says "Fill in all 4 blanks before running." and doesn't run.
13. **Extra modules not listed in §13:** `config.py` (settings), `content.py` (problem schema/loading) and `harness.py`
    (the subprocess script). Also `requirements.txt` (pinned versions) and `pytest.ini`.
14. **`.env` is read by a 10-line parser in `config.py`**, so there's no python-dotenv dependency. Real env vars win over `.env`.
    The default `ADMIN_PIN` is `1234`; change it in `.env` on the study laptop.
15. *(Superseded by 66: missing problems are now always errors, and `--strict` is gone.)*
    **The validator's missing problems are warnings for now.** Milestone 1 only has `sw_pre` and `tutorial`, so the 14 missing ids
    are warnings. `--strict` turns missing problems into errors; Milestone 6 must pass with `--strict`. The validator also checks
    that `id`, `subtopic` and `role` are consistent (e.g. `sw_pre` must be `sliding_window` / `pre`), that the function name
    appears in the skeleton, and that there are 4–6 tests.
16. **The frontend scaffold is deferred to Milestone 2**, because Milestone 1 is backend only. `make build` is a placeholder until then.
17. **Makefile:** written for GNU make (works on Linux/macOS and on Windows with Git-Bash make). This laptop has no `make`,
    so the README gives the equivalent plain commands. The virtual environment lives in `.venv/`.
18. **SQLAlchemy runs as pure Python on this dev machine.** Windows Smart App Control blocked SQLAlchemy 2.1's compiled
    extension DLLs. It was reinstalled with `DISABLE_SQLALCHEMY_CEXT=1 --no-binary sqlalchemy`, which has the same features and
    is fast enough for one participant at a time. The fix is documented in the README "Troubleshooting" section. `requirements.txt`
    is unchanged, so machines without that policy keep the normal wheel.

Milestone 2:

19. **Sessions are created with `scripts/create_session.py`** (`make session`) until the admin page exists (Milestone 5).
    It uses the same `sessions.create_participant()` the admin page will call.
20. **When a step's timer starts:** step 0 starts on the participant's first visit. Every later step starts when the
    previous one is submitted. The submit response already contains the next step's state, so there's no gap.
21. **Timeouts and the 5 s grace:**
    - A submission that arrives up to deadline + 5 s keeps the reason the browser sent.
    - A later one is stored as `timeout`, still with the answers it carried.
    - If the browser never submits (tab closed, crash), the next state request after deadline + 5 s submits the last
      typed answers as a `timeout`.
    - Only problem steps are ever forced. The break and untimed steps are not.
22. **Typed answers survive a refresh.** The state includes `draft_answers`, rebuilt from the `blank_changed` events
    (debounced 1 s). When the page is closed or refreshed, pending changes are flushed with `sendBeacon`. A hard crash
    can lose at most the last second of typing.
23. **Who logs what:**
    - The server logs everything it can see itself: `session_created`, `step_started`, `problem_submitted`, `code_run`,
      `consent_given`/`…_submitted`, `break_started`/`break_ended` and `session_completed`.
    - The browser may only send `problem_shown`, `blank_changed` and `visibility_changed`; other types are ignored.
    - `visibility_changed` is an extra event: it records when the participant leaves or returns to the page, which helps
      spot the use of other tools.
    - Events now have a `step_index` column, and the server fills `block_index`/`problem_id` from the plan.
24. **The browser never receives reference blanks, tests or hints.** The example is shown as `f(args) → result`, built
    from `example` with Python `repr`. JSON has no tuples, so a tuple result like `(5, 8)` would display as `[5, 8]`.
    Milestone 6 can add a display override for the two-pointer problems if the team wants.
25. *(Superseded by 66: placeholders were removed in Milestone 6.)* **Temporary placeholder problems.** Missing study problems are replaced in the app by labelled copies of the tutorial
    ("PLACEHOLDER (tp_pre not written yet)"), so the full session can be clicked through. The server logs a warning at
    startup. `validate_content.py --strict` fails while any placeholder is needed, and they disappear in Milestone 6.
26. **No double submissions.** One lock serialises `state`/`submit` (one participant at a time), and a submission for a
    step that is not current gets 409. The browser then just reloads the current step.
27. **When content is read:** problems are loaded once at server start (restart after editing). `texts.json` is read on every request.
28. **Frontend kept minimal:**
    - No router library (`/s/<token>` is parsed from the URL).
    - No React StrictMode, because it would double-log events in development.
    - No UI framework.
    - Visible texts come from `texts.json` (`ui` section). The exceptions are "Loading…", the connection fallback shown
      before the texts load, and the temporary developer placeholders.
29. **Rollup uses its WebAssembly build** (`overrides` in `frontend/package.json`), because Smart App Control blocks its
    native binary on this laptop. It works on every OS and is slightly slower (build < 1 s here).
30. **Retries:**
    - Network errors and 5xx are retried every 2 s, with a "Connection problem. Retrying..." banner.
    - 404 shows "This session link is not valid".
    - 409 reloads the current step.
    - Submissions retry until they succeed, so a timeout submit is never lost.
31. **Placeholder screens** for consent, background, prediction, questionnaire, break and debrief submit `{}`. Their real
    forms and answer validation come in Milestone 4. `version_intro` and `done` already show their real texts.

Milestone 3:

32. **The browser asks for one specific level** (`POST .../help {step_index, level}`), and the server checks it against
    the block's mode:
    - `answer_first`: only level 4.
    - `system`: only the next level, `len(shown) + 1`.
    - `learner`: any level 1–4.

    A level that isn't allowed gets 409; a level outside 1–4 gets 422. The rules are in one small function,
    `sessions.level_allowed`.
33. **Asking again for a level that is already shown returns the same hints and is not logged again.** Retries and double
    clicks can't create fake help clicks. A button is also disabled once its level is shown:
    - `learner`: that level's button.
    - `system`: the single button, after level 4.
    - `answer_first`: the single button, after its one click.

    So every `help_requested` event shows a new level, and `help_requests` in the metrics means "levels opened".
34. **Shown hints are listed in level order, each with its label** ("Small hint" … "Full solution"), even if a `learner`
    participant opened level 3 before level 1.
35. **Where opened hints come from:** they are rebuilt from the `help_requested` events of the step. So they survive a
    refresh, reset for each new problem, and are never sent to the browser before being asked for.
36. **What `help_requested` stores:** the payload `{mode, level_shown}` as in §10, plus the browser's `ts_client`. With
    that, Milestone 5 can compute `time_to_first_help_s` on the browser clock against `problem_shown`.
37. **Hint formatting:** level 4 is always shown as a code block. Levels 1–3 support `` `inline code` `` and fenced code
    blocks (README "Writing hints").
38. **All tutor buttons look the same**, with no special colour on "Full solution", so the layout doesn't push towards
    one level. The panel stays visible (sticky) while the problem scrolls.
39. **A network error on a help click** shows the connection message, and the participant can click again. There is no
    automatic retry, which could show the hint long after the click.
40. **Shared test fixtures:** the API tests now share fixtures (`conftest.py`) and helpers (`api_helpers.py`), and
    `backend/tests` is a package.

Milestone 4:

41. **What each screen sends** is defined in `backend/questionnaires.py`: flat keys and raw values.
    - consent: `agreed`
    - background: `years_programming`, `python_level`, `know_two_pointers` / `know_sliding_window` / `know_prefix_sums`
      (`never_heard` | `heard` | `used`), `ai_use` (`never` | `monthly` | `weekly` | `daily`)
    - prediction: `predicted`
    - questionnaire: `imi_1` … `imi_7`, `manip_check`
    - debrief: `comment`
42. **Allowed values live in code; labels live in `texts.json`.** The validator checks that the option keys in
    `texts.json` are exactly the server's values, in display order. It also checks that there are 7 IMI statements and
    that all sections exist. So a texts edit can't silently break the data.
43. **The server checks every screen's answers.** Missing or out-of-range answers get a 422 with a message, and the
    step doesn't change. Unknown fields are dropped. The cleaned answers are stored in `StepResponse.data` and in the
    `…_submitted` event payload.
44. **The browser checks the same rules.** Pressing Continue on an incomplete form shows "Please answer every question
    before continuing" and highlights the unanswered questions, instead of a button that is disabled with no
    explanation. The exception is the prediction slider (next decision).
45. **The prediction slider starts with no value:** the thumb is hidden and the value shows "–". Clicking anywhere on
    the track or using the arrow keys sets it, and Continue stays disabled until then. This avoids anchoring on a default
    position.
46. **Years of programming** is a text field that accepts decimals written with "." or "," (French keyboards), from 0 to 60.
    Python level is 5 radio buttons labelled "1 (beginner)" … "5 (expert)". Familiarity is a small table
    (techniques × 3 answers).
47. **IMI answers are stored raw (1–7)** as `imi_1..imi_7`, in the order of `texts.json`. The reverse-scored items are
    listed in `questionnaires.IMI_REVERSED_ITEMS`, ready for the metrics in Milestone 5.
48. **Consent is the text plus an "I agree" button.** There is no checkbox and no "decline" button; declining means
    telling the experimenter, as the text says. The debrief button says "Finish" and leads to the "done" screen.
49. **The consent and debrief texts are my drafts.** Each has a `_review` entry that is never displayed, and the
    validator warns until it is removed. They need the team's (and ethics) approval.
50. **The break countdown comes from the server,** so a refresh doesn't restart it. It doesn't turn red, shows "The break
    is over…" at 0, and never moves on by itself.
51. **The debrief comment is optional**, at most 2000 characters (limited in the browser and checked by the server),
    and stored trimmed.

Milestone 5:

52. **Admin login:** a PIN form sets an httpOnly, SameSite=Strict cookie with no expiry, so it's deleted when the
    browser closes. The cookie value is a SHA-256 of the PIN: it survives a server restart and stops working when the PIN
    changes. There is no rate limiting, since this is a local study laptop. Participants use the same browser, so the
    README says to **log out before handing over the laptop**.
53. **Assignment override:** the order/rotation is chosen in the "New session" form, before the session is created
    (that is "before start"). A non-default choice is logged. A session created by mistake can be deleted only while not
    started; this frees its number, so counterbalancing has no gaps.
54. **Every experimenter action is logged** as `admin_override` (the event type of §10), with `payload.action` being
    `set_assignment`, `set_score` or `skip_step`, plus the old and new values.
55. **"Skip current step" stores nothing** for that step (no Attempt / StepResponse). The metrics leave those cells
    empty. The participant's screen updates at their next action, or when the experimenter refreshes it.
56. **Score override:** `override_score` can be 0/25/50/75/100 or none, and exports use `final_score` (the override if set).
    An attempt counts as "to review" (in the list and in `needs_review` of `blocks.csv`) only while it has no override.
57. **How the `blocks.csv` metrics are computed** (top of `metrics.py`):
    - `pre_score` is the pre-test attempt's score; train/post are the mean of the available attempts (normally 2).
    - `gain` and `gap` are empty if a part is missing.
    - `full_solution_share` is out of the 2 training problems of the plan, and `help_requests` counts levels opened.
    - `time_to_first_help_s` uses the browser clock (`problem_shown` → `help_requested`, both with `ts_client`), and
      otherwise the server clock from `step_started`. It's the mean over the problems where help was asked.
    - Phase times are the sum of attempt durations.
    - Rounding: times to 2 decimals, `imi_choice` to 3.
58. **Who appears in which export:** `blocks.csv` has every participant whose session has started, 3 rows each, ordered
    by number. `participants.csv` has everyone, with `time_scale` (to filter out pilots), status, timestamps, background
    answers and the debrief comment.
59. **CSV format:** UTF-8 without BOM (pandas-friendly), comma-separated, a header row, empty = missing, booleans
    `True`/`False`, timestamps in ms, event payload as JSON text. `dump.json` holds every table plus the block metrics.
60. **Admin page:** its texts are hard-coded English, because they are for the experimenter (not in `texts.json`). The
    selected session is kept in the URL (`/admin?session=P07`), and the list and detail refresh every 5 s.

Milestone 6:

61. **The 14 missing problems are written** with the examples of the spec table, all marked `draft`. Each has 6 hidden tests, including edge cases:
    - k equal to the list length, and k = 1;
    - no pair → None, and a single-element list;
    - a case where `left <= right` would wrongly use the same element twice;
    - an even-length palindrome;
    - the best/lowest window first or last;
    - a single query, single-day ranges, and the last day included.
62. **Blanks follow the 4 steps of §7.2.** Specific choices:
    - **Pair problems:** the decision is `total < budget` and the move is `left += 1`; `else: right -= 1` is given.
    - **Palindrome problems:** blank 4 moves both indexes on one line.
    - **`sw_train2` (count):** totals are collected and counted at the end (`sum(1 for total in totals if total >= minimum)`).
      Checking the first window before the loop would have written the answer to blank 4 on screen.
    - **`ps_train2`:** `round(…, 2)` is given around blank 4.
    - **`ps_post2`:** the range formula sits in a small nested function `period_total(period)`, so it is written once;
      a second given line would have revealed it. Ties are excluded ("the two totals are never equal").
63. **Typical mistakes are caught.** I checked 60 of them (4 per study problem: off-by-one init, `left <= right`,
    reversed comparison, wrong pointer move, window init 0, wrong range, missing removal, wrong `max`/`min`/`>`,
    prefix array too short, missing running total, `prefix[j] - prefix[i]`, …). Each is detected and costs exactly 25
    points (a one-off script in the session scratchpad, not in the repo).
    - **Known limit:** a blank can be correct without the technique, e.g. `sum(sales[i:j + 1])` as a prefix-sum query.
      `left <= right` in the palindrome problems is genuinely correct. Scoring means "passes the tests" (§8.2), and the
      needs-review/override flow handles disputes.
64. **How the hints are built** (6 training problems × 4 levels):
    - level 1 gives the orientation;
    - level 2 is instrumental: it names the variables and the rule;
    - level 3 is a worked example on the visible example, plus partial code (first two steps written, the rest as comments);
    - level 4 is the complete code, checked by the validator.

    All of them are drafts for the team.
65. **`example_display` (optional field)** answers my Milestone 5 question. Without a reply I took the option I had
    proposed, so tuples display as in the spec table, e.g. `find_pair([2, 5, 8, 12, 15], 13) → (5, 8)`. The validator
    checks that the call and the result mean the same values as `example`.
66. **Placeholders removed.** The app raises an error if a problem is missing, the validator reports missing problems
    as errors, and `--strict` is gone.
67. **Hint code wraps long lines** instead of hiding them behind a horizontal scrollbar (found thanks to the end-to-end
    screenshots), and the level-3 comments are short.
68. **How the end-to-end test works:** it uses Python Playwright (runs with pytest) driving the **installed Edge**
    (`channel="msedge"`; Chrome elsewhere; `E2E_BROWSER_CHANNEL` overrides).
    - It starts its own server process with a fresh database, `TIME_SCALE=0.05` and its own PIN.
    - It plays the plan of P01 (order A, rotation 0).
    - It also exercises what screenshots could not: the missing-answer warning, the decimal comma, the slider click,
      the tutor buttons in each mode, and the tutorial's automatic submit at 0.
    - It checks `blocks.csv` (header = §11 columns, 3 rows, gains, help metrics, prediction, IMI), `attempts.csv`
      (16 attempts, tutorial = timeout) and `participants.csv`.
    - It's marked `e2e` and skipped when Playwright, a browser or `frontend/dist` is missing.
69. **`playwright==1.65.2` is in `requirements.txt`.** No browser download is needed, because it uses the installed Edge.

Milestone 7 (you didn't pick the options I listed, so I used my proposed defaults):

70. **Python, α = 0.05, and who is analysed:** unfinished sessions and pilots (`time_scale` ≠ 1) are excluded.
    `--include-incomplete`, `--include-pilots` and `--alpha` change this. A participant missing a value is left out of
    the tests that need it (listwise per test), and every test reports its n.
71. **No pandas.** Smart App Control blocked pandas' compiled `timezones` module on this laptop, the same way it blocked
    SQLAlchemy and Rollup. The script reads the CSVs with Python's `csv` module and computes with numpy/scipy, so only
    numpy, scipy and matplotlib are needed (pinned in `analysis/requirements.txt`, separate from the app's requirements).
72. **Tests as in §14, all two-sided:**
    - the Wilcoxon manipulation check (learner vs system);
    - Friedman on gain and on gap;
    - pairwise Wilcoxon tests with Holm correction for RQ1, and for RQ2 too, for symmetry, labelled "interpret only if
      the Friedman test is significant";
    - Spearman for RQ1.2 within system and within learner. Answer-first is left out: any help there shows the full
      solution, so `full_solution_share` only says whether help was used.
73. **Effect sizes:** Kendall's W = χ² / (n(k−1)) for Friedman, matched-pairs rank-biserial r for Wilcoxon (zeros dropped,
    as in scipy's default), and ρ for Spearman. When a test can't be computed (n too small, no variation), the report says
    so instead of crashing.
74. **The report** (`report.md`) covers:
    - the data and exclusions, plus a needs-review warning and a counterbalancing count;
    - descriptives as mean (SD), median [Q1–Q3];
    - each analysis in APA-like text (χ²(2) = …, p = …, W = …) with a plain-language verdict;
    - post-hoc tables;
    - a descriptive order check (mean gain by block position).

    `descriptives.csv` and `tests.csv` hold every number.
75. **Figures** follow the dataviz guidelines:
    - one fixed colour per version (blue / orange / aqua, validated colourblind-safe as a set, including all-pairs for the scatter);
    - text in neutral ink, the versions named in visible labels, thin marks, hairline grid, one axis per chart;
    - paired lines between each participant's versions.

    The five figures: gain, pre/post (small multiples), gap, manipulation check + IMI, and the RQ1.2 scatters.
76. **`analysis/simulate.py`** writes fake exports in the exact export format (codes `SIM…`, invented effects), so the
    script can be tried and tested before the study. `analysis/data/`, `analysis/output/` and `analysis/simulated/` are gitignored.

## Questions

None blocking. To check later:
- ~~Node.js not installed~~ Resolved: Node v26.13.1 is installed with fnm, and the frontend builds with it (npm 11).
- Should the tutorial be followed by a short "now the real study begins" screen? The spec has none, so none is planned.

## Milestones (SPEC §14)

- [x] **1. Core backend without UI:** repo scaffold, models, `counterbalance.assign` + tests, session plan builder + tests,
      `runner` + `scoring` + tests, content schema with `sw_pre` and `tutorial` fully written, `validate_content.py` passing.
- [x] **2. Participant flow:** API (`GET /api/session/{token}/state`, `POST .../submit`, `POST .../events`, `POST .../run`),
      frontend renderer for every step type, timers with resume after refresh, problem screen with inline blanks + Run + Submit.
- [x] **3. Tutor panel:** 3 modes exactly as in §6, with logging.
- [x] **4. Questionnaires & screens:** consent, background, prediction, IMI + manipulation check, break, debrief, with `texts.json`.
- [x] **5. Experimenter page & exports:** §11 and §12, metrics with unit tests on a hand-made fake session.
- [x] **6. Full content & end-to-end test:** all 15 problems + 24 draft hints passing the validator; Playwright test
      of a full session with `TIME_SCALE=0.05`, checking that `blocks.csv` has 3 rows with the right columns.
- [x] **7. Analysis:** `analysis/` statistics and plots.

## Status

**Milestone 7: done.** All milestones of SPEC §14 are complete.

### Milestone 7 report
- **Built:**
  - `analysis/analyze.py`: report, descriptives, tests, 5 figures.
  - `analysis/simulate.py`: fake data in the export format.
  - `analysis/test_analyze.py`.
  - `analysis/requirements.txt` (numpy 2.4.6, scipy 1.17.1, matplotlib 3.11.2), a `make analysis` target, and a README section.
- **Tests:** 9 new tests (Holm values, rank-biserial, Kendall's W = 1 for identical rankings, "not computable"
  cases, listwise exclusion, the whole run on 26 simulated participants with exclusions, the include flags, missing
  files, export format). They pass, and the full suite passes too (see below).
- **Run on 24 simulated participants:** every section is filled. The invented effects are found where they are
  large: the manipulation check, RQ1 and RQ2 are significant, and RQ1.2 is borderline in system. The figures were
  checked by eye: no label collisions, versions named, colours consistent.
- **When real data arrive:**
  1. Download `blocks.csv` and `participants.csv` into `analysis/data/`.
  2. Check the report's needs-review warning (override the flagged scores first on the admin page).
  3. Run `python analysis/analyze.py`.

---

**Milestone 6: done** (see "Milestone 6 report" below). The app is feature-complete for SPEC §1–§13.

### Milestone 6 report
- **Content:** `content/problems.json` now holds all 16 problems: the tutorial plus 5 per subtopic. That's 14 new ones
  with 6 tests each, and the 24 hints of the 6 training problems. Every problem is `draft`.
  - The validator reports **0 errors** and 18 warnings: 16 drafts, plus the consent and debrief drafts.
  - 60 typical mistakes (4 per study problem) are each detected and cost exactly 25 points.
- **Code:**
  - The optional `example_display` field, with its validator check, is used by the state.
  - Placeholders are removed, and a missing problem is an error in both the app and the validator (`--strict` is gone).
  - Hint code blocks wrap long lines.
  - `playwright` is in `requirements.txt`, and there's a `make e2e` target.
- **Tests:** **185 passed** (`pytest`, ~80 s including the browser test). The end-to-end test alone takes ~25 s.
  - New: the end-to-end test; all 16 problems present with 24 hints; unique titles; the validator catching missing
    problems and wrong `example_display` values; the app refusing to run with a missing problem; tuples shown in the state.
  - `test_reference_answers_score_100` and the validator test now cover all 16 problems.
- **Frontend build:** `tsc` reports **0 errors**, and `vite build` succeeds.
- **Seen in the end-to-end screenshots** (`E2E_SCREENSHOT_DIR`): the tuple examples, the hint mini-format (inline code
  and code blocks), and the full solution fitting in the panel after the wrapping fix.
- **To do by the team before the study:**
  1. Review every problem and hint (statements, difficulty in 120 s / 180 s, hint wording), then switch them to `"reviewed"`.
  2. Replace the consent and debrief drafts, and delete their `_review` lines.
  3. Set `ADMIN_PIN` in `.env` on the study laptop.
  4. Install Node LTS (or keep the built `frontend/dist`).
  5. Run a pilot with `TIME_SCALE=0.1`, then a full-length one with `TIME_SCALE=1`.

---

**Milestone 5: done** (see "Milestone 5 report" below).

### Milestone 5 report
- **Backend:**
  - `metrics.py`: a pure `block_rows()` computes every §11 column, and `participant_block_rows` / `all_block_rows` load from the database.
  - `export.py`: the 4 CSVs and the JSON dump.
  - `routes/admin.py`: PIN login/logout, next-session preview, create (with a logged override), list, detail, skip,
    delete unstarted, score override, exports.
  - `sessions.py` gained `next_number`, `skip_current_step` and `delete_unstarted`.
- **Frontend** (`frontend/src/admin/`):
  - PIN form, pilot banner, and "New session" (preview, override selects, create, participant URL with Copy).
  - Sessions list (5 s refresh, status, current step, pilot and to-review pills).
  - Session detail: answers with ✓/✗ per blank, final score, needs-review highlight, override menu, Skip current step,
    Delete (unstarted), block metrics table, questionnaire answers.
  - Export buttons.
- **Tests:** **181 passed** (`pytest`, ~31 s), 19 of them new.
  - `test_metrics.py` (7) checks every column of all 3 blocks of a hand-made session. It covers the 3 modes, an override
    used in `post_score`, `needs_review` cleared by an override, skipped steps giving empty cells, the browser vs server
    clock for time to first help, IMI reversal, and a block without help.
  - `test_admin_api.py` (12) covers PIN protection, the preview, numbering, a logged override, invalid overrides, delete
    rules, the list, score override with the event log, detail, skip, and all exports after a full session (`blocks.csv`
    header equals the §11 columns, 3 rows, an unstarted participant excluded).
- **Frontend build:** `tsc` reports **0 errors**, and `vite build` succeeds.
- **Checked in a real browser** (headless Edge, on a scratch server with the login check off, 3 sessions created through
  the admin API, `TIME_SCALE=0.1`): the pilot banner, the next-session preview, the sessions list with progress and
  review counts, and P01's details all render correctly. The tutorial attempt that used a different valid approach is
  highlighted as needs review.
- **Not checked in a browser:** the PIN form, the Copy button and the override menu, which all need clicks. The API
  behind them is tested.

---

**Milestone 4: done** (see "Milestone 4 report" below).

### Milestone 4 report
- **Backend:**
  - `questionnaires.py`: the answer formats, allowed values and checks for each screen.
  - `sessions.submit_other_step` now checks and cleans the answers (422 if invalid).
  - `validate_content.py` also checks `texts.json` (sections, option keys, 7 items, `_review` warnings), with a new `--texts` option.
- **Content:** `texts.json` now has every participant-facing text: consent, background, prediction, questionnaire,
  break and debrief, plus `ui.answer_all`. Consent and debrief are drafts to review.
- **Frontend:** one component per screen (`ConsentStep`, `BackgroundStep`, `PredictionStep`, `QuestionnaireStep`,
  `BreakStep`, `DebriefStep`) and shared pieces in `form.tsx` (radio group, question table, Continue button with the
  missing-answers warning). The Milestone 2 placeholder screen is gone.
- **Tests:** **162 passed** (`pytest`, ~23 s), 42 of them new:
  - valid answers kept and unknown fields dropped;
  - 25 invalid-answer cases (consent, years, Python level, familiarity, AI use, prediction steps of 5, IMI range,
    missing manipulation check, comment type and length);
  - through the API: 422 with the step unchanged, cleaned answers stored and logged, one prediction and one questionnaire per block;
  - the validator checking texts on the real file and on broken files.
- **Frontend build:** `tsc` reports **0 errors**, and `vite build` succeeds.
- **Checked in a real browser** (headless Edge screenshots of the built app on the real server, one participant placed on
  each screen through the API): all six screens render as intended. The slider has no thumb and Continue is disabled
  before a value is chosen. The break counts down from the server time. The `_review` markers don't appear.
- **Not checked in a browser:** the interactions (the missing-answer highlight after pressing Continue, clicking the
  slider). They need clicks, which the Milestone 6 Playwright test will do.

---

**Milestone 3: done** (see "Milestone 3 report" below).

### Milestone 3 report
- **Backend:** `sessions.py` gained `level_allowed` (the rules of the 3 modes), `revealed_levels`, `request_help`, and a
  `tutor` field in the state of training steps. There is a new route, `POST /api/session/{token}/help`.
- **Frontend:** `TutorPanel.tsx` replaces the placeholder on training screens.
  - It's titled "AI Tutor". `answer_first` and `system` have one "Ask the tutor for help" button; `learner` has 4 level buttons.
  - Shown hints stay stacked with their labels, and buttons are disabled once their level is shown.
  - Level 4 appears as a code block. There's a mini-format for levels 1–3, and the panel is sticky.
  - Texts come from `texts.json` (`tutor`).
- **Tests:** **120 passed** (`pytest`, ~22 s), 23 of them new tutor tests:
  - the rule table;
  - each mode end to end: answer_first only shows 4, system can't skip, learner opens any order;
  - a repeated level logged once, and the event fields (block, problem, `ts_client`);
  - an invalid level gives 422;
  - hints survive a refresh, are never sent before being asked for, and reset for the next problem;
  - each block uses its own mode, there's no tutor outside training, and an old step is refused.
- **Frontend build:** `tsc` reports **0 errors**, and `vite build` succeeds.
- **Checked in a real browser** (headless Microsoft Edge screenshots of the built app on the real server, one participant
  per mode with hints opened through the API):
  - answer_first shows the full solution as code, with the button disabled afterwards.
  - system shows the button with hints 1–2 stacked.
  - learner shows a 2×2 level grid with the opened levels greyed out, and hints 1 and 3 in level order.
  - The tutorial screen restored the typed answers after a reload, and the timer kept counting from the server's start time.
- **Not checked visually:** the fenced and inline code formatting of hints. The training problems are still placeholders
  with plain-text hints. It will show up once Milestone 6 writes the real hints.

---

**Milestone 2: done** (see "Milestone 2 report" below).

### Milestone 2 report
- **Backend:**
  - `sessions.py`: session creation, step start/advance, deadlines, the 5 s grace, forced timeouts with the last typed
    answers, submissions (Attempt / StepResponse), client events, and building the state.
  - `routes/participant.py`: `GET /api/texts`, `GET .../state`, `POST .../submit`, `POST .../events`, `POST .../run`.
  - `main.py` serves `frontend/dist` (every non-API URL gets `index.html`).
  - `scripts/create_session.py`.
- **Frontend** (`frontend/`, Vite + React + TS, plain CSS):
  - A renderer for every step type. The tutorial, pre-test, training and post-test use the problem screen.
    `version_intro` and `done` show their real texts. The Milestone 4 screens are placeholders.
  - The problem screen has inline blanks (Tab to move), Run (example only, no correctness shown), Submit, and a
    countdown from the server's remaining time that auto-submits at 0 and resumes after a refresh.
  - The training layout has a placeholder for the tutor panel. An event queue sends batches every 2 s and retries, with `sendBeacon` on page close.
- **Tests:** **97 passed** (`pytest`, ~20 s). That's the 70 from Milestone 1 plus 27 API tests with a fake clock: session
  creation and overrides, state, no solution leak, submit/409/422, a full 30-step session to `done`, timer resume, the grace
  period, a late submit stored as timeout, a forced timeout with the last typed answers, the break never forced, drafts after
  refresh, event whitelisting, Run, texts, and frontend file serving.
- **Frontend build:** `tsc` reports **0 TypeScript errors**, and `vite build` succeeds (150 kB JS, 49 kB gzipped).
- **Smoke test against the real server** (built frontend + uvicorn): the page and assets are served, a walk to the tutorial
  works, drafts and the timer survive a "refresh", Run shows the error with its line number, submit takes 0.3 s, and a double submit gets 409.
- **Not yet checked in a real browser:** the countdown display, Tab order, auto-submit at 0 and `sendBeacon` were not
  clicked through by hand. The Milestone 6 Playwright test covers this. A manual try with `TIME_SCALE=0.1` is recommended.

---

**Milestone 1: done** (see "Milestone 1 report" below).

### Milestone 1 report
- Built: scaffold (Makefile, `.env.example`, `.gitignore`, `requirements.txt`, `pytest.ini`, README), `config.py`, `db.py`,
  `models.py`, `counterbalance.py`, `plan.py`, `content.py`, `runner.py` + `harness.py`, `scoring.py`, minimal `main.py`
  (`/api/health`), `content/problems.json` (`sw_pre`, `tutorial`), `content/texts.json` (texts given verbatim in the spec only),
  `scripts/validate_content.py`.
- Tests: **70 passed** (`pytest`, ~20 s): counterbalance 15, plan 8, runner 17, scoring 20, content + validator 8,
  models 1, health endpoint 1. One warning: Starlette says that using `httpx` with its TestClient is deprecated and suggests
  `httpx2`. Harmless; revisit when we pin new versions.
- Validator: `python scripts/validate_content.py` gives **0 errors**, with 3 warnings (2 problems in draft, 14 study problems not written yet).
- No frontend yet, so "frontend builds with no TypeScript errors" doesn't apply until Milestone 2.

