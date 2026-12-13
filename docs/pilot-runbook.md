# Run the corrected pilot

Use a clean checkout of the reviewed integration commit. The current build is for team review and
technical testing. Follow the [draft experimenter instructions](experimenter-instructions.md) once
the team approves the human pilot. Keep the 16 exercises, three conditions and full timers.

## Install

Install Python 3.11 or later, Node.js 22, and Docker. On macOS use Docker Desktop. On the Windows
study laptop use Docker Desktop in Linux-container mode with WSL 2. On a Linux study laptop use the
local Docker Engine. Start Docker and check that its daemon reports Linux. The Python image is pinned
by a registry digest that supports both ARM64 and x86-64. Pull it before the pilot so the runner can
start it locally.

On macOS or Linux, from the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r analysis/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
docker info --format '{{.OSType}}/{{.Architecture}}'
docker pull python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
CODE_RUNNER=docker .venv/bin/python scripts/validate_content.py
```

On Windows PowerShell, from the repository root:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r analysis\requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
docker info --format '{{.OSType}}/{{.Architecture}}'
docker pull python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
$env:CODE_RUNNER = "docker"
.venv\Scripts\python.exe scripts\validate_content.py
```

## Start the pilot

Set a new experimenter PIN in the local `.env` file, using `.env.example` as a reference. Use a new
database for this release. Keep `ALLOW_REMOTE_ADMIN=false`. For a rehearsal on one machine:

```sh
DB_PATH="$(mktemp -d)/pilot.db" CODE_RUNNER=docker TIME_SCALE=1 .venv/bin/python run.py --host 127.0.0.1
```

On Windows PowerShell:

```powershell
$env:DB_PATH = Join-Path ([System.IO.Path]::GetTempPath()) ("hci-pilot-" + [guid]::NewGuid() + ".db")
$env:CODE_RUNNER = "docker"
$env:TIME_SCALE = "1"
.venv\Scripts\python.exe run.py --host 127.0.0.1
```

1. On the server laptop open **http://localhost:8000/admin** and enter the PIN.
2. Keep **Pilot session** checked and create the session. A full-duration pilot has `is_pilot=true`
   and `time_scale=1`.
3. With the loopback server, open `http://localhost:8000/s/<token>` using the path shown on the
   dashboard. For an approved pilot on another laptop, bind to the server's private LAN address or
   use `--host 0.0.0.0` on an isolated local study network. Open the **Participant URL** shown on the
   dashboard from that laptop. Keep the dashboard and exports on the server laptop.
4. After the pilot, verify the session is marked completed. In its provenance, check
   `paper-aligned-v1`, the build commit, and `semantic-context-v3` with its module and content hashes.
   Check the attempt rows for provisional scores and recorded review reasons.

For the amendment, check `session-provenance-v2` and that `runtime.hint_cooldown.conditions` is
`["system"]`. In system-controlled practice, ask for a first hint, then check that the next request is
available after 30 seconds and that the exercise timer keeps running. In learner-controlled practice,
check that any level can be opened at any time, with no wait. Check that problems last 180 seconds
(240 for practice). Verify that the completion page shows the participant code and withdrawal
reference from the dashboard.

## Export and analyse

When the sessions are finished, use the dashboard's **Export** section. Save the six files together
in approved restricted storage. Freeze the raw `dump.json` with the matching checkout and built
frontend. Select the matching manifest for every pilot or recorded-cohort analysis and blind review.
The manifest is a separate artifact because it records the exact application commit. Freeze it
from a clean full-duration rehearsal on the study machine and archive it outside the checkout.
Host OS, architecture, Python version and frontend artifact are part of the release fingerprint.
[Freeze and verify a release](integration-verification.md)

```sh
.venv/bin/python analysis/analyze.py --data /restricted/pilot --cohort pilot \
  --release /restricted/release.json --score-mode automatic --out /restricted/pilot-automatic
```

On Windows use `.venv\Scripts\python.exe` and paths under the approved directory.

## Blind review

First run the synthetic demonstration in a new directory:

```sh
.venv/bin/python analysis/adjudication_demo.py --release /restricted/release.json --out /path/to/disposable-demo
```

For an approved pilot, the custodian can prepare the unaided pre-test and post-test packet:

```sh
.venv/bin/python analysis/adjudicate.py prepare --dump /restricted/pilot/dump.json \
  --cohort pilot --release /restricted/release.json --out /restricted/pilot-review
```

Check the packet for identifying text before releasing it. Give the two reviewers the blind packet
and the frozen manual. Keep the custody key, original answers, automatic scores and review reasons
restricted. Follow the [adjudication instructions](../analysis/ADJUDICATION.md) to resolve disputed
steps. Use the same private results bundle for the two runs so they compare the same fully reviewed
sessions. Adjudicated unaided scoring is the proposed primary policy, pending team approval.

```sh
.venv/bin/python analysis/analyze.py --data /restricted/pilot --cohort pilot \
  --release /restricted/release.json --score-mode adjudicated \
  --judgments /restricted/resolved/results_PRIVATE.json --out /restricted/pilot-adjudicated
.venv/bin/python analysis/analyze.py --data /restricted/pilot --cohort pilot \
  --release /restricted/release.json --score-mode automatic \
  --judgments /restricted/resolved/results_PRIVATE.json --out /restricted/pilot-automatic-matched
```
