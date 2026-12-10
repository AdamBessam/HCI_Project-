# Design of the participant interface

> **Historical.** This file and its original screenshots describe the earlier interface. See [SPEC.md](SPEC.md) for the corrected participant flow and [README.md](README.md) for updated captures.

This file explains why the participant screens look the way they do (SPEC §3.2, v3 Change 3). Each choice is linked
to an HCI principle, mostly Nielsen's ten usability heuristics, written **H1–H10** below:

| | Heuristic | | Heuristic |
|---|---|---|---|
| H1 | Visibility of system status | H6 | Recognition rather than recall |
| H2 | Match between the system and the real world | H7 | Flexibility and efficiency of use |
| H3 | User control and freedom | H8 | Aesthetic and minimalist design |
| H4 | Consistency and standards | H9 | Help users recognise, diagnose and recover from errors |
| H5 | Error prevention | H10 | Help and documentation |

The screenshots at the end show every screen. They are made by `scripts/take_screenshots.py` at the two study
screen sizes.

---

## 1. The study's rule: one interface, three behaviours

The study compares three tutors: a chatbot (`answer_first`), a tutor that shows the hints in order (`system`) and a
tutor where the participant picks the level (`learner`). Only the tutor's **behaviour** may differ between conditions.
If one version looked nicer, calmer or more "serious" than another, the look would become a second difference between
conditions, and we could not tell which one caused an effect. So:

- **All three versions use the same rules.** No CSS rule is written for one version only. The only exception is the
  chat's message list, which has no equivalent in the hint versions.
- **The "AI Tutor" panel has the same title, size and position in every version.** It always takes about 40% of the
  width on the right. Its height is fixed to the screen, so it looks the same whether it is empty or full; its cards or
  messages scroll inside it.
- **Version names are never shown.** The header says "Part 2 of 3 · Practice", never "system" or "learner". The
  screen before each part says what the help does in plain words (from `texts.json`).
- **The hint levels all look the same.** In the learner list, "Full solution" is not red and "Small hint" is not
  green: a colour would push participants towards or away from a level, and the choice of level is exactly what the
  study measures. The cards have the same style in `system` and `learner`.
- **The help never says "correct" or "incorrect"** (SPEC §8). The Run output shows what the code printed on the
  visible example. It is never green or red for right or wrong; red is only used for a Python error, labelled "Error".
- **The three intro pictures have the same size, frame and style.** They show how the panel is used, not how good the
  help is.

The rest of this file explains the shared design.

---

## 2. Design system (`frontend/src/tokens.css`)

Every colour, space, radius, font size and shadow is a CSS variable in `tokens.css`; `styles.css` uses only those
variables. A student changing the look changes one value in one place, and the whole app stays consistent (H4).

- **Dark theme: charcoal neutrals and one accent, a warm off-white** (`#f4f1ea`, with dark text on it). A dark
  theme is what students know from code editors and coding-practice sites, and it keeps long code readable without
  glare. The accent is deliberately not a hue, so it never reads as a "correct" green or an "error" red. It marks the main action of each
  screen (Submit, Continue, Ask the tutor), selected answers and the newest hint. Amber and red are reserved for the timer, warnings and
  errors (H8: one meaning per colour).
- **Contrast:** every text colour has at least 4.5:1 contrast on the backgrounds it is used on (WCAG AA).
  `backend/tests/test_design_tokens.py` checks all 25 pairs, so a colour change that breaks this fails the tests.
  The lowest ratio today is 4.9:1 (disabled text on the disabled background).
- **Spacing on a 4/8 px scale** (4, 8, 12, 16, 24, 32, 48 px) and **three radii** (3, 6, 10 px): the same gaps
  everywhere make the screens calm and easy to scan (H8).
- **Type:** Segoe UI (the system font) for text (16 px, line height 1.5) and, slightly tightened, for titles;
  "JetBrains Mono", then Consolas, for code, at 15 px.
  The code is never smaller than 15 px except in a chat bubble (14 px, so that lines do not wrap).
- **Syntax colours:** Python code is coloured like in a code editor (keywords, function names, built-ins, strings,
  numbers, comments; `frontend/src/highlight.tsx`), wherever code appears: the problem, the example, the hints and the
  chat. The same colours in all three versions; plain names stay in the normal text colour. Every syntax colour is in
  the contrast test, on each background code is shown on.
- **Motion:** only short movements (150–300 ms) that explain a change: a new card appears, the button flashes when it
  unlocks. With `prefers-reduced-motion`, all animation stops. The spinner only turns slowly, and the unlock flash
  becomes a still outline.

---

## 3. The header: where am I, how much time is left (H1, H2)

Every participant screen starts with the same header:

- **Left: "Part 1 of 3 · Practice".** Participants always know which part they are in and what kind of step this is.
  The step names are the participant's words ("Practice", "Test", "Questions", "Short break"), not the study's words
  ("training", "post-test") (H2). Before the first part the header says "Getting started", after the last part "End".
- **Right: the timer** on every timed step.
- **Under it: a thin progress bar** for the whole session (step n of 27). It also has `role="progressbar"` with
  "Step n of 27" for screen readers.

**The timer** (H1) shows `mm:ss` with tabular figures, so the digits do not move. It is neutral above 30 s, amber with
the words "Less than 30 s" below 30 s, and red with "Less than 10 s" below 10 s. The words say the same as the colour,
so nobody depends on seeing colours (WCAG 1.4.1). Screen readers hear "1 minute left" and "10 seconds left" once, through
an `aria-live` region, not every second. On the break, the timer stays neutral: a break should not feel urgent.

There is **one** countdown for the whole app, in the header (`useStepCountdown` in `Timer.tsx`). The problem screen
submits when it reaches zero, and a toast says "Time is up: your answers were submitted" (H1).

---

## 4. The problem screen

### Layout (H4)

- **Training: problem 60% on the left, AI Tutor 40% on the right**, the same in all three versions.
- **Tutorial and post-test: the same problem column, centred, without the tutor.** The post-test shows a clear
  "No help in this part" label next to the title, so nobody looks for the panel or wonders whether it is broken (H1).
- **Below 1100 px wide, the tutor goes under the problem** instead of squeezing both columns.
- The problem card always has the same order: kind of step ("Test"), title, statement, the example call with its
  result, the code, then the buttons. The participant learns the screen once, in the tutorial (H4, H6).

### Code with blanks (H6, H7)

- The code is shown in full, with each blank as an **inline input inside the code**, so the participant sees where an
  answer goes without remembering the rest of the function (H6). The inputs grow with their content.
- Empty blanks show "…" and have a yellow background; the focused blank has a thick blue focus ring.
- **Tab / Shift+Tab** move between blanks in reading order. **Ctrl+Enter runs the code** from any blank (H7). The
  shortcut is written next to the buttons ("Ctrl+Enter runs your code") so it does not have to be remembered.
  Enter alone does nothing, since a blank is one line.

### Run and its output (H1, H9)

- **Run** is a secondary button. While it runs, it shows a spinner and "Running…" (H1).
- **The output** appears under the code, in monospace. "Output on the example" has a terminal icon on a grey bar. An
  "Error" has a warning icon, a red bar and red text. The two differ by icon, colour **and** label (H9, WCAG 1.4.1).
  Run with an empty blank shows "Fill in all 4 blanks before running." instead of a Python error that a beginner might
  not understand (H9).

### Submit (H5, H3)

- **Submit** is the only primary (blue) button on the problem card.
- With empty blanks, Submit asks first: "1 blank is empty. Submit anyway?", with **Keep working** (focused, so
  pressing Enter keeps working) and **Submit anyway** (H5, H3). The question appears **inside the page**, in place of
  the buttons, not as a browser pop-up. A pop-up would take the focus away from the window, and the protection
  (SPEC §4.1) would count that as leaving the window.
- After a submission, a short toast confirms it ("Answers submitted").

---

## 5. The AI Tutor panel

The panel is one white card with the title "AI Tutor". The same rules apply in all versions:

- **Empty state:** before the first request, a dashed box says what to do, in one sentence per version from
  `texts.json`, e.g. "Ask the tutor when you need help. Each time, it shows the next hint." (H10).
- **Hint cards:** each card says "LEVEL 2 · Hint" (number and label), then the text, with code in monospace boxes.
  Long code lines wrap instead of hiding behind a scrollbar the participant might miss. **The newest card is
  highlighted** (blue border and background) and **scrolled into view**, so a new hint is always noticed, even when the
  list is long (H1).
- **A line separates the buttons from the cards** (in the chat: the title from the messages). What scrolls goes under
  the line, never under a button.
- A spinner appears in the button while a hint loads. If the server cannot be reached, a short red message says so
  (H1, H9).

### `system`: one button, and the "try this hint first" lock (H1, H5)

- **One primary button**, "Ask the tutor", always shows the next level.
- After a hint, the button is **disabled but readable**: a lock icon and "Try this hint first". Under it, a ring that
  fills up and a sentence that says how to unlock it and how long to wait: "Change your code and click Run to unlock
  the next hint, or wait 0:30." The participant always knows why the button is disabled and what to do (H1). The
  sentence is linked to the button with `aria-describedby`.
- When the button unlocks, it flashes once and screen readers hear "Next hint available". Below the button there is a
  fixed space for this sentence, so the cards do not jump when it appears or goes away.

### `learner`: the four levels as a list (H6)

- The four levels are a **vertical list of buttons**, each with its number and label. The participant picks from what
  is visible instead of remembering what exists (H6).
- An opened level turns grey with "✓ Shown", so the participant sees what they have already used (H1). All levels look
  the same otherwise (see §1).

### `answer_first`: the chat (H4, H7)

- It looks like the chat tools participants already know (H4): their messages are blue bubbles on the right, the
  tutor's replies grey bubbles on the left that use the full width of the panel. The replies are shown as Markdown:
  paragraphs, lists, bold, inline code and code blocks.
- While the tutor writes, three dots and "Tutor is typing…" are shown until the reply is complete, and Send is
  disabled (H1).
- The text box grows up to about 6 lines. **Enter sends, Shift+Enter starts a new line** (H7).
- The messages scroll inside the panel and the list jumps to the newest message.

---

## 6. The other screens

- **Before each part (version intro):** one sentence about the help in this part, a small static picture of the AI
  Tutor panel as it works in this part, and "Start" (H10, H6). The pictures are decorative (`aria-hidden`), because the
  sentence says the same thing.
- **Questions (background, questionnaires, prediction):** the answers are large buttons, at least 44 × 44 px. Behind
  each one is a native radio input, so Tab reaches the question, the arrow keys change the answer, and screen readers
  read it as a choice. The 1–7 statements show their meaning at both ends ("not at all true" … "very true"); screen
  readers hear "1 = not at all true, 7 = very true".
- **Required answers (H5, H9):** "All questions are required." at the top and a red "*" after each question. If
  Continue is pressed too early, every missing question gets a red bar **and** "Please answer this question." (colour
  plus words), and a summary appears next to the button. The prediction has no answer selected in advance (SPEC §9);
  its Continue button stays disabled until one is picked.
- **Loading:** every button that waits for the server shows a spinner and is disabled until the next screen, so a
  double click cannot send twice (H1, H5). The first screen shows "Loading…" with a spinner.
- **Toasts** (bottom centre, 3 s, `role="status"`) confirm actions that have no other visible result: a submission, a
  blocked paste. They never catch clicks.

---

## 7. The protection elements stay calm (SPEC §4.1)

The protection must not look like an accusation, and it looks the same in all versions:

- **Leaving the window** hides the screen behind a blurred cover with one sentence, **the timer** (time keeps running,
  so it must stay visible, H1) and a Continue button (H3).
- **PrintScreen** shows the same cover for 2 seconds, with "Please do not take screenshots of the exercises."
- **Leaving full screen** shows a thin amber banner with a "Return to full screen" button. It does not block anything.
- **The watermark** (the participant code, tiled in white at 4.5% opacity) stays light enough not to hurt reading.

---

## 8. Accessibility

- Every control can be reached with the keyboard, in reading order, and the focus is always visible (a 3 px blue
  outline from `:focus-visible`).
- Every input and button has a name: "Blank 1"… "Blank 4", each 1–7 radio "statement: n", the chat box. The tutor
  panel is a named region (`aside` "AI Tutor").
- Live regions announce what changes without moving the focus: the timer at 1 minute and at 10 seconds, the run
  output, new hints and chat messages, the unlock, the toasts.
- Colour is never the only signal: the timer, errors, missing answers and opened levels all have words or icons too.

## 9. Microcopy

Plain, short English, with the same verbs everywhere (H4): **Run**, **Submit**, **Ask the tutor**, **Continue**,
**Start**. Messages say what to do, not what went wrong ("Fill in all 4 blanks before running.", "Please answer this
question."). All texts are in `content/texts.json`. `scripts/validate_content.py` checks that every interface text
exists, is not empty and keeps its placeholders (`{n}`, `{total}`, `{time}`).

## 10. Known limits

- At 1366×768 the two longest code skeletons (11 lines: the chat problem and the first two-pointers test) make the
  page about 30 px taller than the screen. Run and Submit stay visible without scrolling; only the bottom of the card
  is below the edge. The long forms (background, tutorial with its output) scroll as expected. At 1920×1080 every
  screen fits.
- The tutor panel takes the screen's height. Below 1100 px wide it goes under the problem, at 70% of the screen's
  height.

---

## Screenshots

Made with `make screenshots`, or `python scripts/take_screenshots.py` after `make build`. The script uses one real
session: order A, so the chat comes first, then `system`, then `learner`. It runs with real timers and the fake chatbot,
on a throw-away database. The timer colours are shown by moving the browser's clock forward. Toasts are hidden, except
in the one screenshot that shows a toast (11). Full-page images: when a screenshot is taller than the screen size, the
page scrolls at that size.

| # | Screen | 1366×768 | 1920×1080 |
|---|---|---|---|
| 01 | Consent | <img src="docs/screenshots/1366x768/01_consent.png" width="360"> | <img src="docs/screenshots/1920x1080/01_consent.png" width="360"> |
| 02 | Background: Continue pressed too early | <img src="docs/screenshots/1366x768/02_background_missing_answers.png" width="360"> | <img src="docs/screenshots/1920x1080/02_background_missing_answers.png" width="360"> |
| 03 | Background: answered | <img src="docs/screenshots/1366x768/03_background.png" width="360"> | <img src="docs/screenshots/1920x1080/03_background.png" width="360"> |
| 04 | Tutorial, after Ctrl+Enter | <img src="docs/screenshots/1366x768/04_tutorial_run_output.png" width="360"> | <img src="docs/screenshots/1920x1080/04_tutorial_run_output.png" width="360"> |
| 05 | Intro: chat (`answer_first`) | <img src="docs/screenshots/1366x768/05_intro_answer_first.png" width="360"> | <img src="docs/screenshots/1920x1080/05_intro_answer_first.png" width="360"> |
| 06 | Practice, chat: empty | <img src="docs/screenshots/1366x768/06_training_answer_first_start.png" width="360"> | <img src="docs/screenshots/1920x1080/06_training_answer_first_start.png" width="360"> |
| 07 | Practice, chat: two questions, code in a reply | <img src="docs/screenshots/1366x768/07_training_answer_first_chat.png" width="360"> | <img src="docs/screenshots/1920x1080/07_training_answer_first_chat.png" width="360"> |
| 08 | Prediction | <img src="docs/screenshots/1366x768/08_prediction.png" width="360"> | <img src="docs/screenshots/1920x1080/08_prediction.png" width="360"> |
| 09 | Test ("No help in this part") | <img src="docs/screenshots/1366x768/09_post_test.png" width="360"> | <img src="docs/screenshots/1920x1080/09_post_test.png" width="360"> |
| 10 | Test: window left (cover with timer) | <img src="docs/screenshots/1366x768/10_post_test_window_left.png" width="360"> | <img src="docs/screenshots/1920x1080/10_post_test_window_left.png" width="360"> |
| 11 | Test: paste blocked (toast) | <img src="docs/screenshots/1366x768/11_post_test_paste_blocked.png" width="360"> | <img src="docs/screenshots/1920x1080/11_post_test_paste_blocked.png" width="360"> |
| 12 | Test: Submit with an empty blank | <img src="docs/screenshots/1366x768/12_post_test_submit_confirm.png" width="360"> | <img src="docs/screenshots/1920x1080/12_post_test_submit_confirm.png" width="360"> |
| 13 | Test: less than 30 s | <img src="docs/screenshots/1366x768/13_post_test_timer_warning.png" width="360"> | <img src="docs/screenshots/1920x1080/13_post_test_timer_warning.png" width="360"> |
| 14 | Test: less than 10 s | <img src="docs/screenshots/1366x768/14_post_test_timer_danger.png" width="360"> | <img src="docs/screenshots/1920x1080/14_post_test_timer_danger.png" width="360"> |
| 15 | Questionnaire | <img src="docs/screenshots/1366x768/15_questionnaire.png" width="360"> | <img src="docs/screenshots/1920x1080/15_questionnaire.png" width="360"> |
| 16 | Intro: `system` | <img src="docs/screenshots/1366x768/16_intro_system.png" width="360"> | <img src="docs/screenshots/1920x1080/16_intro_system.png" width="360"> |
| 17 | Practice, `system`: empty | <img src="docs/screenshots/1366x768/17_training_system_start.png" width="360"> | <img src="docs/screenshots/1920x1080/17_training_system_start.png" width="360"> |
| 18 | Practice, `system`: locked after level 1 | <img src="docs/screenshots/1366x768/18_training_system_locked.png" width="360"> | <img src="docs/screenshots/1920x1080/18_training_system_locked.png" width="360"> |
| 19 | Practice, `system`: two hints, Run output | <img src="docs/screenshots/1366x768/19_training_system_two_hints.png" width="360"> | <img src="docs/screenshots/1920x1080/19_training_system_two_hints.png" width="360"> |
| 20 | Short break | <img src="docs/screenshots/1366x768/20_break.png" width="360"> | <img src="docs/screenshots/1920x1080/20_break.png" width="360"> |
| 21 | Intro: `learner` | <img src="docs/screenshots/1366x768/21_intro_learner.png" width="360"> | <img src="docs/screenshots/1920x1080/21_intro_learner.png" width="360"> |
| 22 | Practice, `learner`: empty | <img src="docs/screenshots/1366x768/22_training_learner_start.png" width="360"> | <img src="docs/screenshots/1920x1080/22_training_learner_start.png" width="360"> |
| 23 | Practice, `learner`: levels 1 and 3 opened | <img src="docs/screenshots/1366x768/23_training_learner_two_hints.png" width="360"> | <img src="docs/screenshots/1920x1080/23_training_learner_two_hints.png" width="360"> |
| 24 | Debriefing | <img src="docs/screenshots/1366x768/24_debrief.png" width="360"> | <img src="docs/screenshots/1920x1080/24_debrief.png" width="360"> |
| 25 | Finished | <img src="docs/screenshots/1366x768/25_done.png" width="360"> | <img src="docs/screenshots/1920x1080/25_done.png" width="360"> |

Compare rows 06, 17 and 22 (the three empty panels) and rows 07, 19 and 23 (the panels in use): the problem card,
the panel's frame, title, size and position are identical; only the panel's contents differ.
