# Automatic grading validation

**Candidate `semantic-context-v1`. Pending approval for the study's primary scores.** The paper's outcome stays the mean percentage of four predefined steps per problem. The [manual](SCORING_MANUAL.md) names the steps. The new automatic implementation uses the same scoring evidence that the session already stores: raw blanks, four step judgments, aggregate score, whole-program result and a separate review flag. It leaves the grading decision and original records visible for [blinded adjudication](ADJUDICATION.md).

## Why this approach

| Approach | Correctness and tradeoffs |
|---|---|
| Reference-relative blank substitution | Simple and repeatable. Isolates errors in common partial solutions, but can penalize a correct alternative index convention, or credit a shortcut that happens to pass. In the benchmark it requires up to five runner starts per attempt. |
| Whole-program result against direct oracles | Finds implementation errors and alternative valid pair outputs without comparing code strings. One runner start. Cannot identify steps in partial work, or distinguish a rolling update from equivalent output obtained by repeatedly summing the window. |
| AST-only recognition | Cheap, deterministic and useful for screening expression shape or whole-sequence shortcuts. Syntax patterns alone miss algebraic equivalents and provide weak evidence of semantic correctness. |
| Alternative reference scaffolds and dependency-aware substitution | Lets a coordinated group run in its own convention and recovers independently correct steps when another step is missing or wrong. A finite list of conventions leaves some valid implementations unresolved. Using coherence at the attempt level prevents assembling a score of 100 from four incompatible substitutions. |
| Observe intermediate behavior within those scaffolds | Captures initialization, visited indices, branch behavior, state updates and query values. Distinguishes steps that happen to yield the same final output on the test domain. Requires benchmarked, task-specific reference contexts and runner monitoring. Finite probes cannot prove equivalence. |

We combined the last three approaches with an independent, whole-program check. The grader runs the submitted scaffold against the frozen hidden cases and a deterministic input bank. The oracle computes maximum/mirror results directly, enumerates legal pairs, sums window slices, and computes range totals directly. The step probe records the values at the four blank sites. A small AST subset permits algebra and common Python expressions, and rules screen explicit whole-input and recomputation shortcuts in steps that require incremental computation. Unsupported syntax or conflicting results can trigger `needs_review`.

The dynamic pass first evaluates the supplied blanks together, completing missing or unsupported blanks from one context at a time. Recognized alternatives include negative right indices, empty and outgoing-index sliding windows, and inclusive prefix tables. A second check can recover an independently correct step when it is obscured by a broken neighbor. Each proposed score comes from one selected context. Full credit requires a coherent four-step trace and whole-program agreement. The reference variants and traces run in one batched runner call, separate from the whole-program call. The grader records the selected context and reasons in its return value. The current attempt schema stores four binary judgments, a score, `full_program_passed` and `needs_review`. The detailed reasons are available during reruns against the same frozen grader and content.

## Dataset and result

The executable benchmark covers all 16 exercises. It combines 16 references, labelled development cases, a 23-attempt holdout and 16 additional cases, one per exercise, constructed after the grading strategy was selected. Each authored label includes its semantic rationale. The recorded labels were hand-derived from the scaffold and intended algorithm. No second human rater validated them. One deliberately ambiguous step has no gold binary label and is excluded from accuracy denominators. These fixtures estimate behavior on the documented cases, with no inference about human task equivalence or grader performance on unseen participant data.

| Grader | All 247 labelled steps | False positives | False negatives | Flagged attempts out of 62 | Local median / p95 |
|---|---:|---:|---:|---:|---:|
| Pinned reference substitution and pinned tests | 217/247 (87.85%) | 9 | 21 | 9 | 196 / 276 ms |
| Reference substitution and expanded static tests | 219/247 (88.66%) | 7 | 21 | 9 | 197 / 235 ms |
| Semantic contexts, expanded tests and oracle probes | 245/247 (99.19%) | 0 | 2 | 14 | 81 / 236 ms |

On the 23-attempt holdout, pinned and semantic agreement were 77/91 and 90/91 step judgments. On the additional 16 cases, agreement was 55/64 and 63/64. Both semantic false negatives were flagged. One uses explicit `__getitem__` in a mirror comparison, and one scans a maximum in reverse. The step subset or reference contexts leave those attempts at a provisional 75. The one ambiguous gold step was also flagged. Remaining flags include otherwise correct steps awarded after a different step disrupted the trace. The flag is a request to review evidence, not a finding of invalid work.

| Regression | Pinned | Proposed automatic | Whole-program check with new tests |
|---|---:|---:|---|
| Empty-seed sliding window | 50 | 100 | Pass |
| Negative-right-index palindrome | 75 | 100 | Pass |
| Inclusive prefix representation | 25 | 100 | Pass |
| Sliding-window initializer silently fails for `k > 3` | 100 | 75 | Fail |

Latency is wall time per attempt on the local macOS ARM64 Python 3.13 subprocess, including launches and program/probe execution. The slow tail includes terminating nonconvergent input. Deployment latency depends on the container runtime, image and host. The integrated Docker runner completed all 62 candidate benchmark invocations without trace transport failures, and all 16 references scored 100 there. For a six-attempt Docker spot check covering two references and all four regression cases, median latency dropped from 1.36 s (range 1.28–1.48 s) to 0.53 s (range 0.49–0.56 s). Check timing on the actual study laptop in the full-duration pilot.

## Reproduction

```sh
python scripts/validate_content.py
python analysis/audit_scoring.py
python analysis/grade_benchmark.py --out /tmp/grade-benchmark
python -m pytest -q backend/tests/test_scoring.py backend/tests/test_grading_oracles.py backend/tests/test_content.py analysis
python analysis/adjudication_demo.py --release /restricted/release.json --out /tmp/scoring-demo
```

The candidate static suites hold 173 rows with no copy of a public example. A disposable overlay on integration commit `7a85f2d` ran `pytest -q --tb=short` with the local runner and the integrated frontend build: 309 tests passed, including the browser flow. The sole failure was the historic admin review fixture described below. The recommended replacement passed that test in a disposable copy. Development and independent challenge cases are checked in with synthetic data only. The oracle tests also use a second fixed seed to check supported contexts. The 18-session review demo covers 162 attempts, two sets of four-step judgments, 23 injected disagreements, a separate resolution file and the same 18 paired sessions in the two scoring sensitivities.

## Integration and remaining decisions

- Adopt the grader only with an explicit scoring release decision. Decide whether blinded semantic judgments are the approved primary scores for unaided pre/post attempts, with automatic scores reported alongside, or authorize a different primary policy in writing before collecting. Preserve the historic grader and its original files for older exports. The new semantics are not interchangeable with the earlier substitution scores.
- The app currently calls `backend.scoring.score_answers` and should keep storing the established fields. Agent A's `backend/provenance.py` needs `SCORER_VERSION` from `backend/scoring.py` and fingerprints covering `backend/grading_profiles.py`, `backend/semantic_grading.py` and `backend/grading_oracles.py`, in addition to the current scoring, content and runner fingerprints. Treat the combined build as a separate frozen scoring release. The grading branch does not update session or export schemas.
- Replace the integrated admin test's tutorial review fixture in `backend/tests/test_admin_api.py` with the valid yet unmodelled reverse scan `['values[0]', 'range(len(values)-1, -1, -1)', 'values[i] > best', 'values[i]']`, expecting a flagged 75. The current fixture uses the explicitly prohibited whole-list `max` with no loop and was only flagged by the old substitution rule. Keep the tests of the absent override endpoint and the visible review count.
- The new grader recognizes the documented representations. It can miss legitimate variants, infer a partial step incorrectly outside the tested domain, or confuse output equivalence with a step invariant in a rare construction. Keep the independent human review and use reviewer disagreement to improve the manual. Participant code executes via the existing app runner. Use the local runner only for trusted fixtures.
- Review the [content approval and pilot plan](CONTENT_APPROVAL.md) before deploying. It includes candidate less-revealing hints, empirical checks for floor and ceiling, criteria for reviewing participant workload and difficulty, and an experimenter checklist. Neither the content nor consent is marked approved here.
