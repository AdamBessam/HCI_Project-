# Visual study analysis

This adapter depends on the application schema at `41ebfbf05591419f5057ffd6d26b380ca8844d49`. That revision writes the wrong dump header. Two disposable Chrome sessions yielded `block-metrics-v1` and no visual entry in the measurement map. Both were rejected. A corrected exporter and fresh rehearsal are required. Never edit a recorded dump to make it pass. No manifest or participant data ships here.

## Reproduce

From the repository root with the backend, test and analysis dependencies installed, run

```sh
python -m pytest -q analysis backend/tests/test_visual_protocol.py backend/tests/test_mcq_protocol.py
python -m analysis.allocation --protocol visual-mcq-v3 --seed 504 --cycles 1
```

The example seed is for tests. The test server uses a temporary SQLite database, controlled clock and miniature schema 3 banks. One synthetic session per cell plus an unfinished session exercise the HTTP endpoints. Only the test fixture supplies the two expected header values. Negative cases inject the actual header failures separately. Synthetic IDs vary. Choices, assignments, elapsed intervals and outcomes are deterministic. For A0 image, eight B choices score 8 then 0, giving −100 points. Two 5 s pages then two 3 s pages save 4 s. Predicting 6 gives 75%, signed and absolute error 75 points. The seven keyed responses sum to 41, giving 41/7 with a separate check of 5. A different first page expires with one retained choice, giving three blanks and 125 s across both pages. A simulated grading interruption tests recovery of the original submission on reload and retry.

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
* Keep conditional part1/part2 hint_reason or no_hint_reason by observed branch. A missing step, unknown branch and skipped choice differ. Count preference once. Check optional comment length up to 500 characters and leave free text in restricted raw data. Use raw step responses for familiarity, since the base participants CSV lacks these domain fields.
* Include completed pairs with two gains and no administrative skip, regardless of help uptake. Report flow and exclusions. Estimate sequential minus free mean differences with paired SD, two-sided paired t and marginal 95% intervals. Skip t inference for fewer than two pairs or constant differences. Primary gain at .05, exact sign sensitivity excluding ties. Holm across time, signed gap and perceived choice with p=1 placeholders for skipped tests. Absolute error, manipulation, usage and reasons are descriptive. Inspect period_summary, form_quality and allocation_sensitivity. The latter fits the paired gain difference to centered domain assignment, period and signed domain-specific form directions at 16+ pairs and full rank. No interval without residual variation. This cannot identify independent carryover. Exposure correlations are observational.
