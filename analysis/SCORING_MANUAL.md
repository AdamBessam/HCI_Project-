# Semantic grading manual

**Version `semantic-rubric-draft-v3` (pilot amendment of 16 Dec 2026: beginner topics loops, lists and strings; one post-test per part). Pending team approval.** Each task has four equally weighted steps. Award 25 points for each satisfied step. Record `1` for correct, `0` for incorrect or absent, and `?` when the evidence is genuinely ambiguous. A submitted empty attempt has four zeros. A missing attempt has no judgments or score. A resolved 100 requires evidence for all four steps.

Read the task and the completed scaffold first. Interpret the four blanks together, including Python indexing, loop ranges, and the behavior of the surrounding fixed code. Record which representation the submission uses if that affects your judgment. Credit an independently understandable step even when another step prevents execution. For example, a correct running-window update can earn credit with a missing loop bound. Use the meaning apparent in the submitted code and scaffold when assessing that isolated step. Use `?` if choosing one interpretation over another would change the score and the attempt gives insufficient evidence.

Each step has one judgment. A mathematically correct idea that is unambiguously malformed Python in that blank earns 0 for that step. A downstream `NameError` caused by an earlier missing or incorrect blank does not by itself invalidate an otherwise correct update. Interpret a valid negative or shifted index in its own coordinate system. Credit commuting terms, equivalent comparisons, and harmless extra work such as inspecting a center element against itself. Reject an output shortcut for the step it bypasses. A single mistake should cost additional steps only when it also changes those steps' own semantics. Add a brief reason for a `?` and for any changed decision during resolution.

## Four steps per task

Task IDs are for the custodian. Reviewers receive the statement and scaffold with the submission. Since 16 Dec 2026 each blank holds one short step, so step *n* is judged on blank *n*, read in the context of the fixed code. Equivalent Python is correct (`total + price` or `price + total`; `count + 1` or `1 + count`; `'a'` or `"a"`). If a quiz problem is ever used, the answer key scores it and it is not sent to reviewers.

| Task | 1. First blank | 2. Second blank | 3. Third blank | 4. Fourth blank |
|---|---|---|---|---|
| `tutorial` Largest value | Seed the running maximum from an input value with suitable subsequent coverage, or from a valid lower sentinel. | Scan every remaining candidate once in a linear indexed pass. Revisiting the seed once is fine. | Test whether the current entry improves the maximum. Equal values may be accepted or skipped. | Assign the current maximum on the accepted branch. `values[i]` and `max(best, values[i])` both work here. |
| `lp_pre` Total of a shopping list | Start the total at `0`. | Loop over the list `prices`. | New total: `total + price`. | Return the total. |
| `lp_train1` Count the passing grades | Start the counter at `0`. | Passing test: `grade >= 10` (`> 9` also correct; `> 10` misses 10: 0). | Add one: `count + 1`. | Return the counter. |
| `lp_train2` Add the numbers from 1 to n | Start the total at `0`. | Range covering 1 to n: `1, n + 1` (`n + 1` alone also correct, it adds 0). `1, n` misses n: 0. | New total: `total + i`. | Return the total. |
| `lp_post1` Minutes of long calls | Start the total at `0`. | Long-call test: `minutes > 5` (`>= 5` counts 5-minute calls: 0). | New total: `total + minutes`. | Return the total. |
| `ls_pre` Double every number | Start with an empty list `[]`. | Loop over `numbers`. | Append the doubled value: `n * 2` (or `2 * n`, `n + n`). | Return the new list. |
| `ls_train1` Keep the even numbers | Empty list `[]`. | Even test: `n % 2 == 0`. | Add the number: `result.append(n)`. | Return the list. |
| `ls_train2` Squares from 1 to n | Empty list `[]`. | Range 1 to n: `1, n + 1`. Starting at 0 adds a 0 square: 0. | Square: `i * i` (or `i ** 2`). | Return the list. |
| `ls_post1` Adults next year | Empty list `[]`. | Adult test: `age >= 18` (`> 18` misses 18: 0). | Add next year's age: `result.append(age + 1)`. Appending `age` alone: 0. | Return the list. |
| `st_pre` How many a's | Start the counter at `0`. | Loop over the letters of `word`. | Letter test: `letter == "a"`. | Add one: `count + 1`. |
| `st_train1` Count the vowels | Loop over `text`. | Vowel test: `letter in "aeiou"` (or five `==` tests joined by `or`). | Add one: `count + 1`. | Return the counter. |
| `st_train2` Remove the spaces | Start with an empty string `""`. | Loop over `text`. | Keep test: `letter != " "`. | Add the character at the end: `result + letter`. `letter + result` reverses the text: 0. |
| `st_post1` Hide the vowels | Start with an empty string `""`. | Vowel test: `letter in "aeiou"`. | Add a star: `result + "*"`. | Otherwise add the letter: `result + letter`. |

## Calibration examples

| Submission pattern | Judgment |
|---|---|
| Tutorial uses `float('-inf')` and scans all positions, or seeds from first and uses `>=` in its guard. | Both are valid when the other steps are correct. A loop containing harmless equal-value updates still implements the intended comparison. |
| Tutorial starts with `max(values)` and gives the conventional remaining steps. | `[0, 1, 1, 1]`. It has already found the full answer outside the required incremental step. |
| `lp_pre` blank 3 is `price`. | `[1, 1, 0, 1]`: the total is replaced instead of increased. |
| `lp_train2` blank 2 is `n`. | `[1, 0, 1, 1]`: `range(n)` gives 0 to n - 1, so n is missing. |
| `ls_pre` blank 3 is `numbers * 2`. | `[1, 1, 0, 1]`: appends a doubled copy of the whole list each time. |
| `ls_train1` blank 3 is `result = n`. | `[1, 1, 0, 1]`: the list is replaced by a number. |
| `st_train2` blank 4 is `letter`. | `[1, 1, 1, 0]`: keeps only the last character. |
| `st_post1` blanks 3 and 4 swapped. | `[1, 1, 0, 0]`: vowels are kept and the other letters hidden. |

For grading calibration, independently score a small fixed set of synthetic or approved pilot submissions, then discuss the reason for each disagreement. Agree on any wording change, assign a new manual version and freeze it before either reviewer receives the actual packet. Keep the final written reasons separate from the participant's source code and automatic step results.
