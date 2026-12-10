# SPEC changes v3 – "try the hint first", screenshot/copy protection, UI quality

> **Historical.** Change 1 is superseded. The agreed paper varies which hint level can be revealed and gives no attempt-or-wait rule. The common layout and browser integrity controls are carried forward. See [SPEC.md](SPEC.md) for the current protocol.

Apply this file **after** `SPEC_CHANGES_v2.md`. Where it conflicts with `SPEC.md` or `SPEC_CHANGES_v2.md`,
**this file wins**. Everything not mentioned here stays as it is.

---

## Change 1 – System-controlled version: try each hint before the next one

**Why:** in the system-controlled version, the tutor decides not only *which* level comes next but also *when*.
This prevents clicking through all hints in a few seconds ("gaming the system", Baker et al.) and follows the
recommendation to let learners try on their own before more AI help (Kosmyna et al.).

Rules (version `system`, training steps only):
- The first hint is available immediately.
- After level L (1, 2 or 3) is shown, the "Ask the tutor for help" button is **locked**.
- It **unlocks** as soon as **one** of these is true:
  - **attempt:** the participant changed at least one blank since level L was shown **and** clicked Run;
  - **timer:** `HINT_UNLOCK_SECONDS` (default **30**) have passed since level L was shown.
- No lock after level 4 (it is the last level).
- Config in `.env`: `HINT_UNLOCK_SECONDS=30`, `HINT_UNLOCK_REQUIRES_RUN=true`.
- The `learner` and `answer_first` versions are **unchanged** (no lock): free choice is the manipulation.

Locked-state UI:
- Button text: "Try this hint first". Helper text under it:
  "Change your code and click Run to unlock the next hint, or wait 0:24." (live countdown + small progress ring).
- When it unlocks: button enabled again, short highlight, and an `aria-live` announcement "Next hint available".

Enforcement and robustness:
- The **server** enforces the rule: a help request in `system` mode before unlock is rejected (HTTP 409) and logged.
- After a page refresh, the lock state and countdown are restored from server timestamps.
- Test that level 4 can always be reached within the 180-second training limit (worst case 3 × 30 s = 90 s).

Logging and metrics:
- Events: `hint_locked` (level), `hint_unlocked` (level, reason `attempt|timer`, seconds since shown),
  `help_request_blocked`.
- `blocks.csv` new columns: `unlock_by_attempt_count`, `unlock_by_timer_count`, `mean_time_between_hints_s`
  (computed for `system` and `learner` blocks; empty for `answer_first`).

---

## Change 2 – Screenshot and copy protection (deter, detect, protect the post-test)

**Important:** a web page **cannot** block screenshots (PrintScreen, Snipping Tool, phone camera).
The goal is to deter, detect and log, and above all to stop hint or solution content from reaching the post-test.

Copy and paste:
- Disable text selection, copy, cut, drag and the right-click menu on the problem statement, the hints and the
  chat replies, **in all three versions** (same rule everywhere, so it is not a difference between conditions).
  Log `copy_attempt`.
- Block **paste and drop in all blanks** (training and post-test): participants must type their answers.
  Show a small toast "Pasting is disabled in this study" and log `paste_blocked`.
  Paste stays allowed in the chat input.

Leaving the window:
- When the page is hidden or the window loses focus (`visibilitychange`, `blur`), cover the problem and the tutor
  panel with a blurred overlay: "Content hidden while this window is not active. Click to continue."
  The timer keeps running. Log `focus_lost` / `focus_back` with the duration.
- On keyup `PrintScreen`: hide the content for 2 seconds, try to clear the clipboard
  (`navigator.clipboard.writeText("")`, ignore failures), log `screenshot_key`.

Full screen:
- The consent screen's "Start" button requests full screen. If the participant leaves full screen during a timed
  step, show a banner "Please return to full screen" with a button, and log `fullscreen_exit`. Never block progress.

Watermark:
- A faint tiled watermark with the participant code (e.g. "P07", opacity about 6%, `pointer-events: none`) over the
  problem and tutor areas, so a leaked screenshot can be traced.

Experimenter page and exports:
- Per session: focus losses, total time away, screenshot keys, blocked pastes, full-screen exits, with a warning flag
  when time away during a post-test is above `INTEGRITY_AWAY_LIMIT_S` (default 20).
- `blocks.csv` new columns, for training and post-test separately: `focus_lost_count_train`, `time_away_s_train`,
  `focus_lost_count_post`, `time_away_s_post`, plus `screenshot_key_count`, `paste_blocked_count`,
  `fullscreen_exit_count`.

Texts:
- Add to the consent: "Please do not take screenshots, photos or copies of the exercises or the tutor's help, and
  stay in this window until the end of the session."

---

## Change 3 – UI quality (HCI)

**Principle:** clear, calm and **visually identical across the three versions**. Only the tutor's behaviour differs,
so the visual design must not become a second difference between conditions.

Design system:
- One CSS file of design tokens: colours, spacing on a 4/8 px scale, radius, font sizes, shadows.
- Light theme, neutral palette with one accent colour; text contrast at least 4.5:1 (WCAG AA).
- System UI font for text; monospace for code (e.g. "JetBrains Mono", fallback Consolas), at least 15 px.
- Respect `prefers-reduced-motion`.

Layout:
- Header on every screen: "Part 1 of 3", the step name ("Practice" / "Test" / "Questions"), the timer on the right,
  and a thin progress bar for the whole session. **Never show version names.**
- Training: problem and code on the left (about 60%), "AI Tutor" panel on the right (about 40%), same size and
  position in all versions; stacks vertically below 1100 px wide.
- Post-test: same layout without the tutor panel, code area centred, with a clear "No help in this part" label.

Timer:
- `mm:ss`; neutral → amber below 30 s → red below 10 s, always with text too (not colour only);
  `aria-live` announcements at 1 minute and 10 seconds.

Code skeleton:
- Blanks are inline inputs that grow with their content, with a clear focus ring and a "…" placeholder.
- Tab / Shift+Tab moves between blanks; Ctrl+Enter runs the code.
- Run output panel under the code: monospace, output and errors visually distinct (icon + colour + label);
  it never says correct or incorrect.
- Submit is the primary button. If blanks are empty: "2 blanks are empty. Submit anyway?" (error prevention).

Tutor panel:
- Hints are stacked cards showing the level number and label (Small hint, Hint, Detailed hint, Full solution),
  with code formatted; the newest card is highlighted and scrolled into view.
- `system`: one primary button, plus the locked state from Change 1.
- `learner`: the 4 levels as a vertical list of buttons showing which ones are already opened; same cards.
- `answer_first` chat: message bubbles, Markdown and code rendering, typing indicator, Send disabled while waiting,
  input that grows, Enter to send and Shift+Enter for a new line.
- An empty-state sentence per version, from `texts.json`.

Other screens:
- Version intro: a small static illustration of how the help panel works in this part, plus a "Start" button.
- Questionnaires: Likert items as large clickable 1–7 buttons with labels at both ends; required answers clearly
  marked; fully usable with the keyboard.
- Loading states for every network call; no layout jumps; short confirmation toasts.

Accessibility:
- Every control reachable with the keyboard, visible focus, labels and `aria` attributes on buttons and inputs.

Microcopy:
- Plain, short English; the same verbs everywhere (Run, Submit, Ask the tutor).

Documentation and verification:
- `DESIGN.md`: the rationale for each design choice, linked to HCI principles (Nielsen's heuristics such as
  visibility of system status, consistency, error prevention, recognition rather than recall) and to the study's
  need to keep the versions visually identical.
- Playwright screenshots of every screen type in each version at 1366×768 and 1920×1080, saved in
  `docs/screenshots/`. Look at them, fix any overlap, overflow or cut-off text, and include the final ones in `DESIGN.md`.

---

## Implementation order (stop and report after each step)

- **E1.** Change 1 (try first) + tests: unlock by attempt, unlock by timer, server rejection before unlock,
  restore after refresh, level 4 reachable within the time limit, new metrics.
- **E2.** Change 2 (protection) + tests: copy and paste blocking, focus-loss overlay and logs, PrintScreen handling,
  full-screen banner, watermark, admin counters, new columns. Update the end-to-end test.
- **E3.** Change 3 (UI) + screenshots + `DESIGN.md`.

All tests and the content validator must pass after each step. Commit after each step and update `PLAN.md`.
