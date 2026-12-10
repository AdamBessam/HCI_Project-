# Counterexamples from the integration acceptance review

[The fixture](grading_fixtures/acceptance_handoff.json) contains the exact blanks, expected semantic labels, observed labels, score, whole-program result, review flag and rationale for 30 generated submissions at `062c7570a7609befa19b0b767e16df751f123b64`. A true step is worth 25 points. These are targeted regressions. Use the `extra_tests` cases with the task's direct oracle to check the incorrect full scores.

| Pattern | Tasks | Expected | Pinned result |
|---|---|---:|---|
| Incoming value capped at 100 | `sw_pre`, `sw_train1`, `sw_post1` | 75 | 100, program passes, no flag. The independent `[1, 200]`, `k=1` case gives 200; the submission returns 100. |
| One-based outgoing index, complete | All five `sw_*` tasks | 100 | 75, missed iteration step, flagged. The starting offset is compensated in the recurrence. |
| Same index, missing final operation | All five `sw_*` tasks | 75 | 50, missed iteration step, no flag. |
| Prefilled first prefix, complete | All five `ps_*` tasks | 100 | 75, missed iteration step, flagged. The loop begins after the already computed first entry. |
| Same prefix, missing query | All five `ps_*` tasks | 75 | 50, missed iteration step, no flag. |
| Mirror comparison via one-element slices | `tp_train2` | 100 | 75, missing comparison credit, no flag. The slices each access a single current element. |

The fixture also contains five controls that omit the outgoing term and one control with an incorrect initial cap that the pinned grader already catches. The examples describe behaviors to retain or correct in the grading branch. They make no assumption about how frequent these answers are in the study.

## Shared interface

The analysis reads existing `dump.json` fields: session-time `participants[].provenance`, `blocks`, and `attempts[].scorer_version` joined with the raw attempt identity and judgments. It uses no new backend column. Keep `SCORER_VERSION` and the exported per-attempt version consistent. A scoring or content change needs a distinct frozen manifest with the final module and content fingerprints, even when the protocol name stays `paper-aligned-v1`.
