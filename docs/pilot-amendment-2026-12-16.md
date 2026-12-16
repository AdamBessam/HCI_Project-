# Pilot amendment of 16 December 2026

A team member ran a full test session on 16 December 2026 (internal test, not a pilot: the tester knew the answers).
The team voted on the remarks the same day; the instructor confirms on 17 December. This amendment implements
the team's choices. **It changes the measures, so a new pilot with volunteers who have not seen the problems is needed
before the build is frozen.**

| Remark from the test session | Team decision | What changed |
|---|---|---|
| The session is too long (about 65–75 min); boredom in Part 3 | Keep one post-test per part | `backend/plan.py`: 7 steps per part, 27 steps per session (was 30). Learning gain = post-test − pre-test. Sessions recorded with two post-tests still analyse correctly (metrics and analysis read the plan). |
| Pre-test and post-tests too similar: memory helps | Remove exact copies | Post-test 2 is gone, which removes `sw_post2` (a copy of `sw_pre`). The new two-pointers post-test `tp_post1` "Best pair within budget" has a different goal from the pre-test (highest total within budget instead of an exact sum). |
| Code looks like LeetCode | Easier, shorter answers; quizzes allowed | Every code scaffold rewritten: one short step per blank, no tuple updates, generator expressions or inline conditionals. The prefix-sums pre-test and post-test are now quizzes: four multiple-choice questions, 25 points each, matched in content, with the correct answers in different positions. Practice problems stay code with the tutor. |
| No feeling of achievement | Encouraging messages between parts | Identical texts for every tutor: questionnaire intro, Part 1 pause, break, post-test transition. No score is shown before the debrief. |
| Extra time when time runs out | +1 minute, practice only, recorded | In the last minute of a practice problem a "+1 minute" button appears, once per problem (`POST /api/session/{token}/extend`). The server moves the deadline and logs `time_extended`; `blocks.csv` has `train_extension_count`. Tests keep exactly 3 minutes. |
| Compare time used in pre vs post | No new measure | — |

## Scoring

- **Quizzes** (`ps_pre`, `ps_post1`): scored by the answer key (`grading_context = "quiz"`), never reviewed. The
  adjudication bundle keeps them out of the reviewers' packet and copies the automatic steps as the adjudicated steps.
- **Code problems** with the new scaffolds have no semantic profile: they are scored by reference substitution
  (`grading_context = "reference substitution"`). An attempted pre-test or post-test that is not reference-equivalent
  is flagged for the blind review, which is the primary score. The semantic grader is kept, tested on
  `backend/tests/fixtures/problems-before-16dec.json`, for the tutorial and for earlier data.
- **Scoring manual** `analysis/SCORING_MANUAL.md` is now `semantic-rubric-draft-v3` (one row per new scaffold);
  v1 and v2 are archived in `analysis/grading_fixtures/`.

## Before participant 1

1. Team review of the new problems, hints and quiz questions (all `review_status: draft`).
2. Pilot with 2–3 volunteers who have not seen the problems: difficulty of `tp_post1` / `sw_post1` against their
   pre-tests, and of the two quizzes against each other; total session length.
3. Full-duration rehearsal on the study laptop, then freeze the release; fill in the pre-registration (§2 lists the
   new choices).
