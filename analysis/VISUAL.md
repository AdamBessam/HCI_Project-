# Visual study analysis

Verified against application `7a30ec31d0c3a6789f416d50daf9448642c200be` on the dependency branch. The corrected exporter supplies both required v3 identifiers and both familiarity fields. The earlier 41ebfbf exporter omitted the protocol map entry and supplied the historical measurement default. Its raw dumps still fail validation. Never edit a recorded dump to make it pass. No manifest or participant data ships here.

## Reproduce

From the repository root with the backend, test and analysis dependencies installed, run

```sh
python -m pytest -q analysis backend/tests/test_visual_protocol.py backend/tests/test_mcq_protocol.py
python -m analysis.allocation --protocol visual-mcq-v3 --seed 504 --cycles 1
```

The example seed is for tests. The test server uses a temporary SQLite database, controlled clock and miniature schema 3 banks. One synthetic session per cell plus an unfinished session exercise the HTTP endpoints. For the earlier exporter only, the synthetic fixture supplies the two expected header values. Negative cases inject the actual header failures separately. Synthetic IDs vary. Choices, assignments, elapsed intervals and outcomes are deterministic. For A0 image, eight B choices score 8 then 0, giving −100 points. Two 5 s pages then two 3 s pages save 4 s. Predicting 6 gives 75%, signed and absolute error 75 points. The seven keyed responses sum to 41, giving 41/7 with a separate check of 5. A different first page expires with one retained choice, giving three blanks and 125 s across both pages. A simulated grading interruption tests recovery of the original submission on reload and retry.

For a future approved manifest, verify archived materials separately, then analyse an unmodified directory containing dump.json. For example, with paths supplied by the release owner

```sh
python - "$MANIFEST" "$BANKS" "$TEXTS" <<'PY'
from pathlib import Path
import sys
from analysis import release
manifest, banks, texts = map(Path, sys.argv[1:])
release.validate_materials(release.load_manifest(manifest), banks, texts)
PY
python -m analysis.analyze --release "$MANIFEST" --data "$EXPORT" --cohort pilot --out "$NEW_OUTPUT"
```

Use a new private output directory each time. Use `--cohort real` only for an authorized study, or `synthetic` for rehearsal. Use `--completeness incomplete` separately to inspect unfinished or skipped records without paired tests. The analysis command compares embedded fingerprints to the selected manifest. The separate materials check recomputes keys, both banks, participant wording and asset digests from files. Archive the analysis checkout including backend dependencies, manifest, input hash and run.json. Equality checks cannot prove the authenticity of the archive.

## Selection and reconciliation

Require research-export-v2 JSON, visual-mcq-v3, session-provenance-mcq-v3, objective-mcq-v1 and visual-block-metrics-v3 at the top level, in the protocol map, in provenance and in blocks where applicable. Reject mixed protocols, changed releases and --exclude-other-releases for this protocol. Validate even other cohorts before separating recorded pilot, recorded study and synthetic rows. Earlier protocols retain their own selection paths. The shared count helpers also support interactive-mcq-v2. Never pool them.

Check clean matching frontend and application commit, artifact and scorer hashes, runtime, content including assets, keys and per-session plan hash. Rebuild domain, tutor and page order. For non-pilot assignments require a common seed, distinct positive slots and matching planned and observed cells. Check skipped slots against the independent recruitment ledger. Pilots permit explicit assignments. Reconcile session identifiers, activation and submission records, server intervals, item choices, grades, question IDs, response events and exported blocks against raw records. A malformed record is a validation failure. Investigate it at source. A valid missing observation is distinct from a contradictory export.

## Measurement

* The unit is a session key. Each block contains two four-item pages before and after practice and two two-decision exercises. Accuracy is 100 × hits/8. Submitted blanks count wrong. Post minus pre gives gain in percentage points. A missing page gives no phase score. Page duration is submitted minus started server milliseconds divided by 1000. Timeout saves the draft and caps duration at the deadline. Sum pages per phase. Pre minus post is time saved. Report blanks per eight and expired pages per two separately. The all-answered comparison retains filled timeouts. Neither comparison estimates uncensored speed.
* A prediction is exactly one integer predicted_correct from 0 through 8. Multiply by 12.5 without rounding. Signed gap is forecast minus post percentage. Absolute gap is its magnitude. Reverse IMI items 2, 3, 4, 5 and 7 with 8 − response, retain 1 and 6, average all seven. Keep manip_check separate. Missing secondary observations remove only the corresponding outcome pair. Never impute zero.
* exercise_help.csv counts accepted first reveals per exercise, distinct levels, maximum, ordered path, explicit revisits, seconds to first reveal from exercise start, level 4 access and time remaining after it. Direct level 4 applies only to free access. A repeat view is not another reveal. No reveal gives zero counts and no latency. Invalid exposure fields are unknown. The system path requires four reveals to reach level 4. Compare any help, highest level and solution share before interpreting request totals.
* participant_blocks.csv includes order, period, rotation, pre and post form, domain, familiarity, lesson seconds and reference opens and visible seconds by pre, train, post and other submitted stages. Merge overlapping opens using server receipt times, ignore unmatched closes and bound open intervals at submission. An unsubmitted stage supplies no interval. No observed open on a submitted stage gives zero recorded visibility. Lost events, background tabs and rendering delay limit this proxy. Neither this nor a hint reveal demonstrates reading.
* Keep conditional part1/part2 hint_reason or no_hint_reason by observed branch. A missing step, unknown branch and skipped choice differ. Count preference once. Check optional comment length up to 500 characters and leave free text in restricted raw data. Use raw step responses for familiarity, and compare them with the corrected participants CSV.
* Include completed pairs with two gains and no administrative skip, regardless of help uptake. Report flow and exclusions. Estimate sequential minus free mean differences with paired SD, two-sided paired t and marginal 95% intervals. Skip t inference for fewer than two pairs or constant differences. Primary gain at .05, exact sign sensitivity excluding ties. Holm across time, signed gap and perceived choice with p=1 placeholders for skipped tests. Absolute error, manipulation, usage and reasons are descriptive. Inspect period_summary, form_quality and allocation_sensitivity. The latter fits the paired gain difference to centered domain assignment, period and signed domain-specific form directions at 16+ pairs and full rank. No interval without residual variation. This cannot identify independent carryover. Exposure correlations are observational.

## Single-question presentation amendment

The original four-question screen required extensive scrolling. In the compact revision, personal review found the maps, terrain models and elevation profiles too small. One active item gives the figure more room while preserving two timed groups of four. The wire field page still identifies group 1 or 2. A group is one server step and one attempt. Switching questions, consulting the reference and editing selections do not restart or pause the 120 s clock. Expiry or submission closes the group. Keep eight in each accuracy denominator, including blanks on questions never displayed. Keep the two authoritative group durations in each time total. No visibility-derived times enter analysis.

Use one presentation build per analysis. The draft exporter now supplies both required measurement fields. A working snapshot can pass record reconciliation while still failing release provenance. A clean matching application and frontend and fresh exports remain required.

### What the records establish

The v3 assessment event question_viewed carries index (0–3 in the active group), question_id, from_index, trigger (initial, reload, next, prev, jump, review or keyboard), visit and answered. Match the ID against plan.question_ids[index]. Group 2 index 0 is assessment question 5. The client logs activation on entry or navigation, sometimes before an image has finished rendering. It does not certify attention. Group problem_shown alone says nothing about individual displays. Use event ID order within each session and step. Batches can share a timestamp. Check receipt within the accepted interval. Flag late batches, discontinuous transitions, restarted visit counts and choices without matching displays. A linked path only means no detected interruption. Loss at the end of a queue can be undetectable.

assessment_positions.csv reports one row per item of a submitted or expired group. Group fields repeat on four rows. Count groups once per session, block, phase and group. Separate phase, domain, form, period and policy before comparing default positions 1–4 with first_display_order. Direct jumps make these different.

- recorded means an in-window activation. With omitted=true this is a displayed but unanswered item by the logging definition. no_record means at least one other activation exists but this item lacks one. unknown means there were none for the group. Never infer confirmed non-display from silence. Report missing evidence separately and retain every accepted answer even when its activation record is missing.
- For linked traces, recorded_returns counts additional entries after leaving that question. A repeated initial event, broken visit sequence or late event suppresses order and return estimates. Consecutive identical blank_changed values are not revisions. Count transitions between distinct nonempty logged selections. Missing logs give no estimate. Compare the last logged choice with the final answer when available. Queued retries and missing edits can distort counts. The saved attempt always controls grading.
- Compare omissions by planned position and submission reason, separating observed display, missing display record and missing group telemetry. Report disrupted traces separately. display_sensitivity.csv compares the original paired differences with a descriptive subset having all 32 activations in linked groups. It retains displayed blanks. This differs from answered_timing.csv, which conditions on answers. Report n=0 as unavailable. Both subsets may be selected by treatment. Neither changes the primary result or adds a hypothesis test.

At the original dependency revision the synthetic fixture models the missing header. When the application accepts question_viewed the fixture instead requires the actual header and exercises a skip, return, revision and expiry through the server.

## Published build and pending amendments

Two disposable sessions A0 and C3 at full clock scale and one partial expiry session at 0.04 were marked recorded pilots by the application. Check the two files separately. The expiry file must fail selection against the full-scale runtime. A reload has no preceding index and may reset visit counters. Preserve its display evidence, flag an interrupted sequence and suppress inferred returns. Retain the pair in primary analysis. In these files both completed sessions reloaded the first group. The all-displays sensitivity therefore has no eligible pairs.

The durable pilot unit for the forecast gap is percentage points. At six predicted answers and two correct the gap is +50 points, equivalent to +4 items. The export has post_score and no post_solved_count field. Use the actual eight quiz items.

The magnifier is a viewing aid. At abbc40c the magnifier_used payload contains trigger (hover, pin or keyboard) and question_index (local 0–3 for assessment, null for a whole step). Collapse repeats across remounts on session, step and local index. No event means no recorded activation. No pointer paths, dwell, zoom history or coordinates are required. If a distinct diagnostic is warranted, count at most the first activation per question or practice exercise for legibility review. A control activation cannot establish attention or difficulty. Opening or closing a lens must not create another question display, tutor reveal or reference open. Keep navigation actions independent of answer edits and retain authoritative clocks through navigation and magnification.

The existing halfway pause in 7a30ec3 sits within the first questionnaire. Its duration is unknown. Do not equate that response interval, the gap to the second lesson, or an assumed 120 seconds with a break. For the new optional countdown, preserve a single stable start on entering the break and the explicit continuation time. Record elapsed server seconds once per session, including zero and durations above 120. Missing boundaries stay missing. Keep the descriptive duration separate from timed outcomes. Reject negative spans. A reload must preserve the start. The published 26-step variant adds break at index 12 with a 120 × time_scale suggestion. Validate its position, runtime, break_started and break_ended against the break response. In session_flow.csv, break_status distinguishes embedded (old), unobserved, open and completed. break_s is (submitted_at_ms − started_at_ms) / 1000 only on completion. break_suggested_s is the planned suggestion. Reject inconsistent boundaries or payloads. Verified against the unmodified abbc40c full-clock dump and synthetic early, exact and late continuation. Never pool these plans. Do not substitute current participation data for missing historical boundaries.

The published base table has pre and post 120 s and training 180 s. Both 25-step and 26-step releases retain this declaration. The 120 s suggestion belongs only in the effective table of the latter. Reject the provisional development variant that added a global break to all protocols. Keep the entire runtime in the release comparison.

## Expanded bank rehearsal

For a7f6b29 the image JSON SHA-256 is da6826587187046657b2488e37868aaa7bafcb696edfc7405947e740be64a768 and the combined domain digest is 9db32111191ed5473bade7805e18872afa5493220135276662390c5310f1fc0d. These identify the checked candidate only. The previous bank has the same letter keys. An answer vector cannot establish release identity. Each full-clock dump was rejected under the other's provenance.

The two complete disposable pairs reproduce a sequential minus free gain difference of −6.25 points and time difference of +0.1885 s. In the separate accelerated dump the first block finishes after the first group expires. Retain its three blanks. The first block has a descriptive gain of −12.5 points and a 6.589 s break against a 4.8 s suggestion. The missing second gain prevents pairing. Timing values from automated exercises have no interpretation as student speed.

Two exhibits on one question can each emit a first activation. Collapse events by session, step and question before counting items with recorded use. Neither raw event count nor activation duration measures help exposure.
