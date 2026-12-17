# Interactive measurement contract

Agreed interface for the application and analysis branches, based on fc7fe6b. Check it against a complete integrated export before freezing. This document specifies intended behaviour.

Use `content/interactive/{compression,transmissions}.json` with bank schema 2 and `content/interactive-texts.json` over the common texts. Keep `objective-mcq-v1` scoring. Use a separate `data/interactive-mcq-v2.db` and allocation sequence. Keep the v1 plan shape, including reference_intro, and include measurement_version in v2 provenance. Bank hashes cover scenes, lesson steps and hints. The artifact hash covers renderers and bundled assets. Include both content hashes, commit, clean checkout state, scorer hash, keys, time settings and plan hash. Keep the old v1 percentage field, open responses and paper scoring separate. A blank predicted_correct column is acceptable on old rows.

* Use a distinct protocol `interactive-mcq-v2`, measurement `interactive-block-metrics-v2`, provenance `session-provenance-mcq-v2`, database and release. Preserve the v1 validator and old checkout for replay. Never infer units from magnitude.
* After practice before opening post, ask “How many of the 8 questions on the next test do you expect to answer correctly?” Nine unselected integer choices 0 through 8. Require explicit selection in normal flow. Save raw `predicted_correct` in the prediction response and block. Server derives block `predicted` = 12.5 × predicted_correct, exact percentage. Keep `gap` = predicted − post_score and `absolute_gap` = abs(gap), both in percentage points. Export these numbers in dump and blocks.csv. Reject strings, booleans, fractions, defaults and out-of-range values. Missing count leaves all three null (blank CSV). Missing post leaves both errors null. Never convert old v1 percentage responses to counts.
* Keep questionnaire unchanged including the separate check. After BOTH questionnaires before scores, one optional single choice per part plus one optional preference and one optional comment. Label by actual part number and topic. Reuse explanations response and raw response export. Use stable codes below, no preselection. Omit unanswered keys. Resolve branch server-side by any accepted first reveal in either exercise in that part. Reject contradictory branches and unknown values. If logs are invalid skip that part's prompt and flag unknown coverage. Keep declined (eligible but absent), ineligible, missing step and invalid logs separate in analysis.

| Key (N = 1 or 2) | Prompt | Code = label, in order |
|---|---|---|
| partN_hint_reason | What was the main reason you first opened a hint? | start = To get started, stuck = I got stuck, check = To check my approach, curious = To see what was available, accidental = I opened it by accident, other = Another reason, unsure = I don't remember |
| partN_no_hint_reason | What was the main reason you didn't open a hint? | unnoticed = I didn't notice the hints, unclear = I wasn't sure how to open one, enough = I had enough information, independent = I wanted to work it out myself, time = I ran out of time, other = Another reason, unsure = I don't remember |
| interface_preference | Which would you prefer for another topic? | system = Open hints in order, learner = Choose any level, neither = Neither, equal = No preference, unsure = Unsure |
| comment | Anything else about the experience? | Plain text up to 500 characters. Ask participants to omit identifying details. |

Keep preference labels in experienced order with stable codes. Count each reason per eligible part by condition with skipped counts. Summarize preference per person. Report discrepancies with recall without recoding logs. This trades detail on usefulness for lower burden. Probe usefulness in pilot interviews.

* Retain step_started, problem_shown, submission, accepted help_requested (step, level_shown, choices), explicit revisits and reference opens/closes. Join by session_key, step_index and server time. For a required lesson use existing step boundaries for elapsed time. Log `lesson_replay` with step ID and context (lesson or reference) only for explicit Replay to flag repeat exposure. Save `ready=true` and `lesson_motion` by animated step ID at reference_intro confirmation. Use played (finished at least once), skipped (jumped or left before finishing), static (reduced motion). No frame, hover, cursor or gaze logs. Do not double-count automatic rendering, retries or restores as actions.
* Use existing page attempts, final choices, reason and timestamps. At timeout preserve selections, count blanks wrong and charge the full page limit. Missing attempt is missing, never a zero. Keep practice separate. See protocol for denominators and exclusions.

Store server-resolved `part1_branch` and `part2_branch` as opened, not_opened or unknown. Unknown suppresses both reason keys. Save an empty debrief object. The explanations comment is the sole comment. Use `step_responses[].data` in dump.json for typed values and responses.csv for inspection. Background retains prior_exposure (yes, no, unsure), know_compression and know_transmissions on the v1 familiarity scale. Use static given states for assessments and practice stems. Derived motion, output directions, run boundaries and solution overlays belong only in lessons and eligible hints.

## Integration checks

1. Confirm all 16 cells for both versions independently of the server default. Confirm old v1 dumps still reconcile. Compare active v2 keys and assets with both hashes. Change one key, predicted percentage, branch and content hash in separate copies of a synthetic dump and verify rejection.
2. Exercise 0, 5 and 8 forecasts (0, 62.5 and 100 percent), missing response, both access paths, no reveals, direct solution, revisit, timeout with partial answers, reload, static lesson, replay and omitted questions. Match the raw data to CSV. No forecast or branch should be inferred from free text.
3. On the integrated checkout use a fresh output directory and private data paths. A full-size recorded pilot witness is needed for freeze. Never relabel a rehearsal. Repeat for a new build.

```sh
python analysis/release.py --dump "$EXPORT/dump.json" --session-key "$PILOT_KEY" --out "$MANIFEST"
python analysis/analyze.py --data "$EXPORT" --release "$MANIFEST" --cohort pilot --out "$OUTPUT"
```

Use the same frozen manifest with the real cohort only after approval. Keep separate exports. If explicit release selection is needed, inspect session_flow.csv after using `--exclude-other-releases`. Do not pool across builds. Incomplete runs produce flow and diagnostics only. A pilot report exercises the pipeline. Ignore inferential results for pilots.

Read participant_blocks.csv by session and period. The reason code is conditional on hint_branch. A blank eligible reason means skipped, missing_step means no response record. Preference appears once on part 1. Lesson seconds include idle time. Use exercise_help.csv for server intervals. The historical time_to_first_help_s block measure may use browser timestamps. A blank direct_solution for system means structurally unavailable. Use quiz_items.csv to inspect individual item omissions. Keep unsolicited comments out of the analysis tables.

period_summary.csv gives the first-period check alongside the second. For each row divide blank counts by 8n and timeout counts by 2n. In explanation_counts.csv, group_total is the total within a route, including skips. The coverage group counts only missing or invalid routes. Use the complete set of part rows as the denominator for missing coverage. The preference group counts people once.
