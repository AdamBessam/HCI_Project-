# Semantic grading manual

**Version `semantic-rubric-draft-v3` (pilot amendment of 16 Dec 2026: simpler scaffolds, one post-test per block, prefix-sums tests as quizzes). Pending team approval.** Each task has four equally weighted steps. Award 25 points for each satisfied step. Record `1` for correct, `0` for incorrect or absent, and `?` when the evidence is genuinely ambiguous. A submitted empty attempt has four zeros. A missing attempt has no judgments or score. A resolved 100 requires evidence for all four steps.

Read the task and the completed scaffold first. Interpret the four blanks together, including Python indexing, loop ranges, and the behavior of the surrounding fixed code. Record which representation the submission uses if that affects your judgment. Credit an independently understandable step even when another step prevents execution. For example, a correct running-window update can earn credit with a missing loop bound. Use the meaning apparent in the submitted code and scaffold when assessing that isolated step. Use `?` if choosing one interpretation over another would change the score and the attempt gives insufficient evidence.

Each step has one judgment. A mathematically correct idea that is unambiguously malformed Python in that blank earns 0 for that step. A downstream `NameError` caused by an earlier missing or incorrect blank does not by itself invalidate an otherwise correct update. Interpret a valid negative or shifted index in its own coordinate system. Credit commuting terms, equivalent comparisons, and harmless extra work such as inspecting a center element against itself. Reject an output shortcut for the step it bypasses. A single mistake should cost additional steps only when it also changes those steps' own semantics. Add a brief reason for a `?` and for any changed decision during resolution.

## Four steps per task

Task IDs are for the custodian. Reviewers receive the statement and scaffold with the submission. Since 16 Dec 2026 each blank holds one short step, so step *n* is normally judged on blank *n*, read in the context of the fixed code. The prefix-sums pre-test (`ps_pre`) and post-test (`ps_post1`) are multiple-choice quizzes: the answer key scores them and they are not sent to reviewers.

| Task | 1. First blank | 2. Second blank | 3. Third blank | 4. Fourth blank |
|---|---|---|---|---|
| `tutorial` Largest value | Seed the running maximum from an input value with suitable subsequent coverage, or from a valid lower sentinel. | Scan every remaining candidate once in a linear indexed pass. Revisiting the seed once is fine. | Test whether the current entry improves the maximum. Equal values may be accepted or skipped. | Assign the current maximum on the accepted branch. `values[i]` and `max(best, values[i])` both work here. |
| `tp_pre` Prices within budget | Start `right` on the last position (`len(prices) - 1`, or `-1` only if blank 2 uses the matching negative-index stop). | Search while the two indexes are different positions in order (`left < right`). `<=` lets one price pair with itself: 0. | When the sum is too small, move `left` one step right (`left += 1` or `left = left + 1`). | Otherwise move `right` one step left. |
| `tp_train1` Pair with a given sum | As `tp_pre` blank 1, for `numbers`. | As `tp_pre` blank 2. | As `tp_pre` blank 3. | As `tp_pre` blank 4. |
| `tp_train2` Palindrome word | Keep comparing while `left < right` (stopping at the middle; `<=` also correct, it only compares the centre letter with itself). | Detect a mismatch of the two current letters (`!=`). | Move `left` one step right. | Move `right` one step left. |
| `tp_post1` Best pair within budget | Continue while the indexes are different positions in order. | Recognise that the pair fits: total at most `budget` (`<=`). `<` loses exact fits: 0. | When the pair fits, move `left` right (the best partner of this `right` value has been seen). | When it does not fit, move `right` left. |
| `sw_pre` Highest total steps | Total of the first `k` values (`sum(steps[:k])` or an equivalent loop result). | Add the value entering the window, `steps[i]`. | Subtract the value leaving the window, `steps[i - k]`. | Keep the larger total: `total > best` (or `>=`). |
| `sw_train1` Busiest hours on average | As `sw_pre` blank 1, for `visits`. | As `sw_pre` blank 2. | As `sw_pre` blank 3. | As `sw_pre` blank 4, with `window`. |
| `sw_train2` Busy windows | As `sw_pre` blank 1. | Add the entering hour. | Subtract the leaving hour. | Count the window when its total is at least `minimum` (`>=`; `>` loses exact totals: 0). |
| `sw_post1` Rainiest stretch | The entering day is rainy: `rain[i] > 0`. `>= 0` counts dry days: 0. | The leaving day was rainy: `rain[i - k] > 0`. | The new count beats the best (`count > best` or `>=`). | Store it: `best = count` (or `best = max(best, count)`). |
| `ps_train1` Expenses between two months | Next running total: last running total plus the current amount (`prefix[-1] + amount`, or the same with an explicit index). | Running total through month `b`: `prefix[b + 1]`. | Running total before month `a`: `prefix[a]`. | The range total: `end - start`. |
| `ps_train2` Average score in a range | As `ps_train1` blank 1, for `scores`. | Range total by one prefix difference: `prefix[j + 1] - prefix[i]`. | Number of scores in the range: `j - i + 1`. | The average `total / count`; the scaffold rounds it. |

## Calibration examples

| Submission pattern | Judgment |
|---|---|
| Tutorial uses `float('-inf')` and scans all positions, or seeds from first and uses `>=` in its guard. | Both are valid when the other steps are correct. A loop containing harmless equal-value updates still implements the intended comparison. |
| Tutorial starts with `max(values)` and gives the conventional remaining steps. | `[0, 1, 1, 1]`. It has already found the full answer outside the required incremental step. |
| `tp_pre` blank 2 is `left <= right`. | `[1, 0, 1, 1]` with the reference elsewhere: one price could pair with itself. |
| `tp_post1` blank 2 is `total < budget`. | `[1, 0, 1, 1]`: a pair that costs exactly the budget is missed. |
| `tp_post1` swaps blanks 3 and 4 (moves `right` when the pair fits). | `[1, 1, 0, 0]`: both moves skip pairs that could still be better. |
| `sw_pre` blank 1 is `0`. | `[0, 1, 1, 1]`: the first window is never counted, but the sliding steps are right. |
| `sw_pre` blank 3 is `steps[i - k + 1]`. | `[1, 1, 0, 1]`: removes the wrong day. |
| `sw_post1` blank 1 is `rain[i] >= 0`. | `[0, 1, 1, 1]`: every day counts as rainy. |
| `ps_train1` blank 2 is `prefix[b]` with `start = prefix[a]`. | `[1, 0, 1, 1]`: the last month is left out (both ends are included). |
| An answer recomputes the range with `sum(expenses[a:b + 1])` in blank 4. | `[1, 1, 1, 0]`: correct value, but no use of the running totals. |

For grading calibration, independently score a small fixed set of synthetic or approved pilot submissions, then discuss the reason for each disagreement. Agree on any wording change, assign a new manual version and freeze it before either reviewer receives the actual packet. Keep the final written reasons separate from the participant's source code and automatic step results.
