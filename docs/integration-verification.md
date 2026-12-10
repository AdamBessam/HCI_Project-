# Integration verification

The integration branch includes the correction heads
`0b7d64e79c74f487a37c80f907e99be92d7971da` and `abf51fb8bec728db19987bdfbdf857bafbb81603`.
The rehearsal uses a fresh SQLite database, one scripted pilot, a real browser, and the same
time limits as the study. Use the same clean checkout for the backend and frontend.

```sh
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run build
.venv/bin/python -m pytest -q -m 'not e2e'
CODE_RUNNER=docker .venv/bin/python scripts/validate_content.py

rehearsal_dir="$(mktemp -d)"
E2E_FULL_DURATION=1 E2E_CODE_RUNNER=docker E2E_EXPORT_DIR="$rehearsal_dir" \
  .venv/bin/python -m pytest -m e2e -q
.venv/bin/python scripts/check_rehearsal.py "$rehearsal_dir"
rehearsal_key="$(.venv/bin/python -c 'import json,sys; print(json.load(open(sys.argv[1]))["participants"][0]["session_key"])' "$rehearsal_dir/dump.json")"
.venv/bin/python analysis/release.py --dump "$rehearsal_dir/dump.json" \
  --session-key "$rehearsal_key" --out "$rehearsal_dir/release.json"
.venv/bin/python analysis/analyze.py --data "$rehearsal_dir" --cohort pilot \
  --release "$rehearsal_dir/release.json" --score-mode automatic --out "$rehearsal_dir/analysis"
.venv/bin/python analysis/adjudicate.py prepare --dump "$rehearsal_dir/dump.json" --cohort pilot \
  --release "$rehearsal_dir/release.json" --out "$rehearsal_dir/review"
```

The long browser run completes all 30 steps and lets a tutorial, pre-test, training problem and
post-test expire at their actual deadlines. Other screens are completed as soon as the scripted
actions finish. The independent checker ties the six exports together and calculates each block
field directly from attempt, response and event records. It verifies the recorded build and
content digests against the recorded commit and built assets. It also checks each accepted
submission against the corresponding graded attempt. Archive the manifest outside the checkout
so the application commit it describes stays fixed. To verify after rebuilding, pass
`--frontend-dist` with the saved frontend directory from the rehearsal. The checker uses no
application database.

## Recorded pre-semantic rehearsal

Build `804c0d5df44036cdd5484fd7e5f720959953b879` used an unmodified checkout and frontend build from
the same commit. The participant session took 579.4 seconds. The tutorial, first pre-test, second
sliding-window training problem and first prefix-sums post-test ran to their respective 120, 120,
180 and 120 second deadlines. The analysis command included the session in the pilot cohort.

The six exports contained 16 attempts, 13 responses and 103 events. All 85 fields in each of the
three block rows agreed with the underlying records.

| Condition | Pre-test | Post-test | Gain | Prediction gap | Perceived Choice |
|---|---:|---:|---:|---:|---:|
| Answer-first | 25 | 100 | 75 | -10 | 4.571 |
| System | 100 | 100 | 0 | -10 | 4.571 |
| Learner | 100 | 87.5 | -12.5 | 2.5 | 4.571 |

The browser check for withdrawal verified that study sessions had no skip or bulk delete controls,
an incorrect confirmation was refused, and a confirmed withdrawal retired the display code.

## Docker boundary on the integration machine

Docker Desktop 29.9.3 ran the pinned `linux/arm64` image
`python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`.
The daemon resolved the pinned digest and container inspection matched the launched image.
Four exercises ran concurrently and returned separate results. The probe checked no host mounts
or socket, a read-only root, a small writeable temporary directory, uid 65534, no network,
zero effective capabilities, no-new-privileges, and active seccomp. It also checked the actual
PID, memory, CPU and output-file limits. A disposable host-only file was unavailable inside the
container. Both a container execution timeout and a forced Docker CLI response timeout recovered.
The next exercise succeeded and no probe container remained.

The runner relies on the Docker daemon, its Linux kernel and the supplied image. The application
process can access the daemon, so access to that process and its host remains privileged. Review
the boundary on the machine that would run the study. The evaluation harness and exercise code
still share an interpreter. Hidden test inputs and result integrity require separate review.
Untrusted submissions belong in the container mode. The local subprocess is for trusted inputs.
