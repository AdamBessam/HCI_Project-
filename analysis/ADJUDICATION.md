# Offline adjudication workflow

**Pending team approval as a scoring policy.** Give the two reviewers the same frozen [scoring manual](SCORING_MANUAL.md) and blind packet. The coordinator retains originals, assignment, automatic scores and the review-ID map. Existing exports remain the source records. The review outputs provide a parallel adjudicated score and an automatic-versus-adjudicated sensitivity on the same matched participants.

## Prepare and distribute

1. Freeze the restricted `dump.json`, matching task file and grader revision. Record the source hash. The dump must contain the planned step indices and the explicit protocol and cohort fields. The tool checks the task file against the export-time content hash when present. Confirm session-time versions using the study release records.
2. From the repository root, prepare the chosen cohort in a new private directory. Use `--cohort pilot` or `--cohort synthetic` for their own packages. It includes all submitted unaided pre and post attempts in that cohort, including partial work and attempts from sessions that did not finish. Training and tutorial are excluded from this review workload.

```sh
python analysis/adjudicate.py prepare --dump /restricted/dump.json --cohort real --out /restricted/review-v1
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
python analysis/adjudicate.py sensitivity --results /restricted/resolved-v1/results_PRIVATE.json \
  --out /restricted/sensitivity-v1
```

Both methods use the same protocol-complete sessions and require an adjudicated pre and two adjudicated post scores in every condition. The output shows attrition due to unresolved judgments or incomplete metadata. It estimates the central system-minus-learner contrast, three-condition omnibus and matched `post1` secondary results using recorded automatic scores and independently adjudicated scores. The main automatic analysis can still include its own full eligible cohort. Compare sample sizes before interpreting changes. File digests identify the exact source, rubric, packet, two ratings and resolution sheets. They do not authenticate who performed the review, so keep the sign-off record and restrict write access to sealed inputs.

## Workload for 18 complete participants

Nine unaided submissions per participant give 162 records. Two independent reviews mean 324 reviews and 1,296 binary or uncertain step judgments. At 2–3 minutes per submission that is 10.8–16.2 person-hours, or 5.4–8.1 hours each for two reviewers. Split it into six batches of 27 and review one batch per sitting. If 20–30% of attempts need 2–3 minutes of adjudicator time, budget another 1.1–2.5 person-hours plus calibration and custody. These are planning estimates. Measure real review time during the human pilot. One custodian, two reviewers and one resolver fit within a six-person team, leaving two people for experimenter and data check duties. Keep the reviewers away from participant assignment where feasible.

Reviewing every unaided submission is feasible if the team reserves two half-days per reviewer. Restricting review to existing automatic flags would exclude unflagged false positives and valid partial work. If the pilot shows the plan is too expensive, seek approval for a frozen stratified double-coded sample that covers each phase, task and flag status, and keep it an explicitly sampled sensitivity analysis.

## Generated demonstration

```sh
python analysis/adjudication_demo.py --out /tmp/scoring-demo
```

This produces 162 invented unaided attempts, two synthetic rating files with injected disagreements, a separate resolution file and automatic-versus-adjudicated sensitivity tables. The demo has 648 joint binary step ratings, with 625 initial agreements and 23 disagreements. All 23 are resolved by the synthetic resolution file. The sensitivity retains 18 matched sessions. This validates data routing and provenance of judgments. It cannot estimate human agreement, reviewer time or study outcomes.
