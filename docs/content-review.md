> **Historical (written for the 120 s timers).** The current timers and protocol are in [SPEC.md](../SPEC.md); open content decisions are in [approvals.md](approvals.md).

> **Historical (before the pilot amendment of 16 Dec 2026).** This review describes the earlier problems; see `docs/pilot-amendment-2026-12-16.md` for the current content.

# Content and pilot review

We read the statements, code skeletons, reference blanks, examples and hidden tests of all 16
problems. We also checked all 24 hints against the steps in the six training problems. The exercises
and hints are the existing drafts. The consent and debrief still need approval.

| Problem | Review before approval |
|---|---|
| `tutorial` | Tests cover single values, negatives, duplicates and a maximum at either end. Agree how to handle code that returns the right answer using the prohibited built-in shortcut. |
| `tp_pre` | The pair-sum skeleton is nearly identical to `tp_train1` and `tp_post1`. Specify whether equally valid pairs are possible and which to accept if they are. Add an empty-list case if empty input is intended. |
| `tp_train1` | Same pair-sum issue. Level 2 already explains initialization, loop and movement. Level 3 includes a partial skeleton and the actual visible example. Check that the added help is distinct enough. |
| `tp_train2` | Tests include matching and mismatching odd/even words. Decide whether empty words, case and punctuation are in scope. Level 2 explains all four steps in prose. |
| `tp_post1` | Same pair-sum structure and almost the same blanks as the pre-test. Existing cases test both pointer directions, singleton and no solution. Review ambiguity when there are multiple valid pairs. |
| `tp_post2` | Transfers symmetry from words to number lists. The matching item type has no pre-test counterpart, so the baseline covers only pair sum. |
| `sw_pre` | Has five cases including `k=1`, `k=len(steps)`, and late and early optima. Specify the valid range for `k` across the window exercises. |
| `sw_train1` | Average and rounding are supplied by the skeleton. Hints cover the first window and update. Levels 2 and 3 both give these steps. Confirm the desired gap in specificity. |
| `sw_train2` | Tests include the equality threshold. The skeleton stores window totals for the count, so “single pass” should mean a single traversal of the input. Counting uses extra Python syntax compared with max/min. |
| `sw_post1` | Near-identical skeleton to `sw_pre`. Tests include zero rainfall and boundary window sizes. Decide whether a second matched baseline or other calibration is needed. |
| `sw_post2` | Same update as `sw_pre`, with a minimum in place of a maximum. Check whether switching the objective changes difficulty. |
| `ps_pre` | Tests cover full, boundary and one-day queries. Decide whether empty input or query lists are in scope. Three of the four blanks repeat across the prefix-sum items. |
| `ps_train1` | Level 2 gives the prefix size, update and exact query formula. Level 3 shows a worked example but leaves the update as a comment. Check that the levels represent increasing help. |
| `ps_train2` | Level 2 states the inclusive range length and level 3 works an average. The skeleton supplies rounding. Check ordering of help and difficulty compared with the sum item. |
| `ps_post1` | Near-identical skeleton and range subtraction to `ps_pre` and `ps_train1`. Tests include boundaries, zeros and singletons. |
| `ps_post2` | Comparison of two ranges uses a nested helper. The statement says totals are always different and tests stay within that domain. Check difficulty relative to the pre-test. |

For matched difficulty, a 120-second limit and four scored blanks give a common scale. There is still
one baseline problem against two outcome problems per topic. In each topic, `post1` shares a skeleton
with the pre-test, and `post2` measures a broader variation. The gain can therefore reflect task
difficulty, recall of a skeleton, or prior exposure to a pre-test item as well as learning. Pilot at full
duration with separate pilot metadata. Compare blank-level success, completed attempts, floor and
ceiling effects and time remaining by task and topic. Decide whether to add a parallel second pre-test
or revise task forms before collecting study data. Counterbalancing helps distribute topic and order
effects but does not establish equivalence.

The validator checks examples, reference code, scoring and the exact level-4 solutions. The semantic grader candidate expands the hidden tests and separates them from the public example. See the [grading validation report](../analysis/GRADING_VALIDATION.md) for coverage. Review the rubric for
alternative correct programs, the handling of partly correct answers, the strict cutoff during network
delays, and the distinctness of levels 2 and 3 across all six training problems. Record the provenance
of stored hints before describing how they were produced.

Approve the consent/debrief wording and timing estimate. Agree on who can access the records,
how long they are kept, withdrawal and contact details, and how the optional-help questionnaire is
interpreted for participants who never asked for help. Record the final decisions before recruitment.

## Execution

The older subprocess inherited the host's filesystem and network access. Removing a key from the
environment and setting a temporary working directory do not isolate Python. The corrected default
uses per-run containers without network or host mounts. The local subprocess mode is reserved for
trusted fixtures. Before recruitment, review the Docker daemon and host boundary on the intended
machine, pin and approve the image, measure concurrency and scoring latencies, and agree how to
handle a runner failure mid-session. The evaluation harness still runs in the same interpreter as the
exercise code. Its result channel and hidden inputs need a stronger trust boundary for adversarial
grading. Browser integrity indicators are study logs and require contextual review.
