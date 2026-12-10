# Offline adjudication workflow

**Proposed primary scoring policy, pending team approval.** Give both reviewers the frozen scoring manual and blind packet. The coordinator retains originals, assignment, automatic scores and the review-ID map. The original export remains the source record. [Scoring manual](SCORING_MANUAL.md)

## Prepare and distribute

1. Archive the restricted `dump.json` with the selected experimental release manifest and matching material. The tool checks recorded session-time provenance, each attempt's scorer version and the local task, hint, test, questionnaire and rubric files against the frozen release. [Release validation](RESEARCH_RELEASE.md)
2. From the repository root, prepare the chosen cohort in a new private directory. Use `--cohort pilot` or `--cohort synthetic` for their own packages. The packet includes every submitted unaided pre- and post-test attempt in the selected cohort, including partial work and attempts from sessions that did not finish.

```sh
python analysis/adjudicate.py prepare --dump /restricted/dump.json --cohort real \
  --release /restricted/release.json --out /restricted/review-v1
```

3. The coordinator inspects the full reviewer packet for accidentally entered identifying text, especially IDs flagged in `custody/key.json`. The tool removes comments and known exported identifiers, and uses random review IDs in random order. It does not disclose condition, participant code, session key, position, role, time, help, validity flags, scores or tips in the reviewer copies. Original typed strings can themselves disclose someone. Handle flagged or suspicious cases under the approved privacy procedure and keep the original immutable. If redaction would affect a grading judgment, use a documented controlled review and discuss the case with the supervisor. Task wording and scaffolds can reveal the form to a reviewer who knows the study, so condition/identity masking is stronger than phase masking.
4. Share `reviewers/packet.md`, `reviewers/rating_template.csv` and the frozen manual only after this check. `packet.json` is the canonical text record used for the packet hash. Keep it with the restricted bundle for verification. Reviewers work independently, choose a short reviewer ID, and fill one CSV covering every review case. Use `0`, `1`, or `?` for each step, with a reason when undecided. Do not let reviewers browse original sessions, files in `custody/`, content version databases or automatic flags.

## Resolve and compare

Run `resolve` with both frozen rated sheets. It leaves disputed steps and double-`?` decisions unresolved. The private output contains both independent judgments, original automatic fields and the eventual resolution, all keyed by review ID and digest. Share only `blind_disputes.csv` and `resolution_template.csv` plus relevant blind submissions with a third team member who did not grade the case. Require a step decision and a brief reason. Repeat into a new output directory to apply the frozen resolution file.

```sh
python analysis/adjudicate.py resolve --key /restricted/review-v1/custody/key.json \
  --packet /restricted/review-v1/reviewers/packet.json \
  --first /restricted/ratings-a.csv --second /restricted/ratings-b.csv \
  --out /restricted/disputes-v1
python analysis/adjudicate.py resolve --key /restricted/review-v1/custody/key.json \
  --packet /restricted/review-v1/reviewers/packet.json \
  --first /restricted/ratings-a.csv --second /restricted/ratings-b.csv \
  --resolutions /restricted/resolutions.csv --out /restricted/resolved-v1
```

Run both modes with the same result bundle to compare methods on the same sessions. See `session_flow.csv` for attrition. File digests identify the source, rubric, packet, ratings and resolutions. Keep the reviewer sign-off record with the sealed inputs.

```sh
python analysis/analyze.py --data /restricted --cohort real --release /restricted/release.json \
  --score-mode adjudicated --judgments /restricted/resolved-v1/results_PRIVATE.json --out /restricted/adjudicated
python analysis/analyze.py --data /restricted --cohort real --release /restricted/release.json \
  --score-mode automatic --judgments /restricted/resolved-v1/results_PRIVATE.json --out /restricted/automatic-matched
```

The adjudicated run requires a fully resolved pre-test and both post-tests for each condition. This updates learning gain, the exploratory exposure associations and baseline adjustment, signed and absolute prediction errors, and the secondary matched-form analysis. Both runs use the recorded automatic training scores, predictions, exposure logs and questionnaire responses. For the full-eligible automatic cohort, run `--score-mode automatic` with a different output directory and omit `--judgments`.

## Workload for 18 complete participants

Nine unaided submissions per participant give 162 records. Two independent reviews mean 324 reviews and 1,296 binary or uncertain step judgments. At 2–3 minutes per submission that is 10.8–16.2 person-hours, or 5.4–8.1 hours each for two reviewers. Split it into six batches of 27 and review one batch per sitting. If 20–30% of attempts need 2–3 minutes of adjudicator time, budget another 1.1–2.5 person-hours plus calibration and custody. These are planning estimates. Measure real review time during the human pilot. One custodian, two reviewers and one resolver fit within a six-person team, leaving two people for experimenter and data check duties. Keep the reviewers away from participant assignment where feasible.

Reviewing every unaided submission is feasible if the team reserves two half-days per reviewer. Restricting review to existing automatic flags would exclude unflagged false positives and valid partial work. If the pilot shows the plan is too expensive, seek approval for a frozen stratified double-coded sample that covers each phase, task and flag status, and keep it an explicitly sampled sensitivity analysis.

## Generated demonstration

```sh
CODE_RUNNER=local python analysis/adjudication_demo.py --release /restricted/release.json --out /tmp/scoring-demo
```

The demonstration produces 162 invented attempts and 648 jointly rated steps. Two generated reviewers agree on 625 steps and disagree on 23 intentionally altered judgments. The generated resolver clears the 23 disagreements and each analysis retains 18 matched sessions. Use the human pilot to measure review time and agreement.
