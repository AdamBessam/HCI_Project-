# Experimental release and score provenance

[`release_manifest.json`](release_manifest.json) is a candidate frozen from the pinned PR #7 full-duration automated rehearsal at commit `062c7570a7609befa19b0b767e16df751f123b64`. It is suitable for checking that rehearsal and the synthetic fixtures. Freeze a new release after the submission and grading updates and after the team settles the tasks, materials and rubric.

| Frozen component | Required match |
| --- | --- |
| Protocol and instruments | Session-time provenance schema, protocol, exported measurement version, questionnaire and prediction wording, and the manipulation check setting |
| Runtime build | Clean application commit and frontend artifact, scorer identifier, scorer modules, runner and harness |
| Experimental material | Separate canonical digests for exercises and references, hidden test cases, hints, and participant-facing texts |
| Timing and execution | Base and effective step timers, time scale, away threshold, external tutor setting, host and Python, runner image and execution limits |
| Adjudication | Scoring manual version and file digest, shared by both reviewers and the resolver |

Condition order, topic rotation, timestamps, session identifiers and pilot status vary by session. Each plan is checked against its own stored digest and the selected timing policy. Each attempt must match its recorded plan step, task, role and scorer version. The analyzer checks the measurement label on the export and block rows, and reconciles eligible score aggregates with the raw attempts before applying judgments. The session build commit fixes the source for that measurement implementation. Historical protocols, pilots and synthetic sessions have separate dispositions. A corrected historical release can be analyzed with its own archived manifest and materials. Legacy measures retain their original definitions and require the tools from that release.

## Freeze the candidate

Build the clean candidate application and frontend and run a complete synthetic technical rehearsal through it at the intended study settings, with the session explicitly marked as a pilot. Keep the rehearsal dump restricted. Choose its session key explicitly. Run this from the checkout containing the matching task and rubric sources, or supply archived files using `--content`, `--texts` and `--rubric`.

```sh
python analysis/release.py --dump /restricted/rehearsal/dump.json \
  --session-key "$REHEARSAL_KEY" --out /restricted/release.json
```

The command prints the canonical SHA-256 release ID. Archive the manifest, application commit, participant materials and scoring manual. Have the team sign off on that release ID and scoring policy before using them for collection. A deliberate measurement change merits a new release and separate reporting. Export-time hashes describe the exporter. The checker uses the provenance written when the session was created.

## Select and analyse

Keep one unedited `dump.json` in the input directory. Use the same file for adjudication and analysis. Select an explicit `--release` for recorded or pilot data. Synthetic runs can use the checked-in candidate by default. Keep each run in a new output directory.

Both tools fail the run by default when the selected cohort includes another release, absent or malformed session provenance, or incompatible attempt evidence. They report the session key and reason. Use `--release FILE --exclude-other-releases` only when intentionally splitting a mixed export into separately documented analyses. This option excludes only sessions that describe a different internally consistent release. Missing, malformed or conflicting evidence still stops the run. There is no majority-release fallback. See `session_flow.csv` for analysis and the restricted custody key or `release_flow.json` for preparation.

Use `--score-mode automatic` for the recorded scorer and `--score-mode adjudicated --judgments FILE` for resolved unaided scores. Supplying the same file to automatic mode restricts the comparison to the same fully reviewed sessions. The analyzer reports missing and unresolved judgments separately and excludes the whole incomplete session from these paired analyses. The automatic-only run can report the full eligible cohort. `run.json` records the release, analysis scripts, raw dump and judgment digests, score sources and selection. [Adjudication workflow](ADJUDICATION.md)

Confirm the pinned application hashes and consent text with the team, agree on the pilot acceptance criteria, then freeze the final candidate. The technical rehearsal and generated review demonstrate the data path. Human review calibration, time requirements and task comparability still need a human pilot.

## Verification

```sh
CODE_RUNNER=local python -m pytest -q analysis
CODE_RUNNER=local python -m pytest -q -m 'not e2e'
CODE_RUNNER=local python analysis/adjudication_demo.py --out /tmp/research-release-demo
```

In a generated three-session replay, the pinned analyzer pooled the two scorer versions and included a third session carrying a provenance status label with no provenance object. The new analyzer stopped and listed both failures. The tests vary scorer, module, task, hidden test, hint, questionnaire, participant-text and timing fingerprints independently, then check explicit selection and refusal of missing or conflicting evidence. A homogeneous synthetic cohort passed with 18 distinct plans across all six orders and three rotations. The actual pinned technical rehearsal passed release validation and produced nine blind unaided records.

Both scoring modes below use the same 18 generated sessions after resolving 23 injected disputes across 162 unaided submissions. The values illustrate how rescoring propagates. They describe synthetic data.

| Output | Automatic | Adjudicated |
| --- | ---: | ---: |
| RQ1 central paired rank-biserial effect | 0.562 | 0.417 |
| RQ1 matched `post1` paired rank-biserial effect | 0.231 | 0.200 |
| RQ1.2 system exposure vs gain, Spearman rho | 0.037 | 0.163 |
| RQ1.2 learner exposure vs gain, Spearman rho | −0.049 | 0.063 |
| RQ2 median paired signed gap difference, system minus learner, percentage points | −7.75 | −7.00 |
| Mean absolute calibration error, system, percentage points | 14.22 | 14.39 |
