# Pre-registration (R05) — to complete and date BEFORE participant 1

**Status:** template. Fill every `[ ]` field, then commit with the date in the message, before the first
real session. After that, change nothing; record any deviation in a dated "Deviations" section.

- Date: `[ ]` · Release ID (`release.json`): `[ ]` · Allocation seed (kept by the custodian): recorded `[yes/no]`

## 1. Hypotheses

- **H1 (central, RQ1).** System-controlled vs learner-controlled help changes the learning gain.
  Direction chosen by the team: `[ ] system > learner` · `[ ] learner > system` · `[ ] two-sided, no direction`
- **H2 (RQ1.2, exploratory).** Within each progressive condition, reaching the full solution more often is
  associated with `[ ] lower` · `[ ] higher` learning gain.
- **H3 (RQ2).** Prediction gap differs between conditions: `[ ]` (state direction or two-sided).

## 2. Design decisions frozen here

| Decision | Choice |
|---|---|
| Hint pacing (R01) | `[ ] system only` · `[ ] system and learner` · `[ ] none` |
| Hint wait length | `HINT_COOLDOWN_SECONDS = ____` (default 30) |
| Post-tests | `[ ] one post-test per part (16 Dec 2026 amendment): learning gain = post-test − pre-test` · `[ ] two post-tests (earlier build; R17/R18 apply)` |
| Problem format | `[ ] simpler code scaffolds; prefix-sums pre-test and post-test as 4-question quizzes (16 Dec 2026)` · `[ ] earlier scaffolds` |
| Primary unaided scores | `[ ] blinded adjudication of code problems, answer key for quizzes (automatic reported alongside)` · `[ ] automatic` |
| Hint wording (R07) | `[ ] rewritten levels 2–3` · `[ ] original` |
| Extra time | `[ ] optional +1 minute on practice problems only, once per problem, logged (train_extension_count)` · `[ ] none` |
| Motivation messages | `[ ] identical encouraging messages between parts` · `[ ] none` |

## 3. Sample and stopping rule

- Target N = 18 complete participants (all 18 order × rotation cells), minimum 12. Recruitment stops on
  `[date]` or at 18 complete participants, whichever comes first. No look at outcomes before stopping.
- Minimum detectable effect for the central paired contrast (80 % power, α = .05 two-sided):
  d<sub>z</sub> ≈ 0.70 with 18 participants, ≈ 0.89 with 12 (noncentral-t; signed-rank power checked by
  simulation in the technical report v1.0). Smaller effects may be missed: a non-significant result will be
  reported as "not detected", with its confidence interval.

## 4. Analysis (commands are fixed here)

```sh
python analysis/analyze.py --data /restricted/study --cohort real --release /restricted/release.json \
  --score-mode [adjudicated|automatic] [--judgments …] --primary-gain [mean_post|post1] --out /restricted/primary
python analysis/model_sensitivity.py --dump /restricted/study/dump.json      # sensitivity (R15)
python analysis/step_errors.py --dump /restricted/study/dump.json --out step_errors.csv   # exploratory (R16)
```

- Central test: exact Wilcoxon signed-rank, system minus learner, on the primary gain. Effect size:
  matched-pairs rank-biserial r with the median-difference interval. No multiplicity correction (one test).
- Secondary (Holm within each family): answer-first contrasts; prediction gap; perceived choice.
- Exploratory: RQ1.2 associations, model sensitivity, step errors, clean-session sensitivity.

## 5. Exclusions (decided now)

Pilots and synthetic sessions; sessions not `paper-aligned-v1` or from another release; blocks not complete;
sessions with any administrative skip; withdrawn sessions. Integrity flags do **not** exclude from the primary
analysis; they define the clean-session sensitivity analysis. Every exclusion is listed in `session_flow.csv`.

## Deviations

(none yet)
