# Study day on the Windows study laptop (R04, R08)

This is the one page to follow on a session day. Everything else in `docs/` explains why. Commands are for
Windows PowerShell, from the repository folder. Use the frozen release commit (`git switch --detach study-v1`).

## Once, before the pilot (about 1 hour)

1. **Docker Desktop.** In an administrator PowerShell run `wsl --install` and restart. Install Docker Desktop
   (WSL 2 backend, Linux containers) and start it. Check that Smart App Control lets it run.
2. **Check Docker.** In a normal PowerShell:
   ```powershell
   docker info --format "{{.OSType}}/{{.Architecture}}"   # must print linux/amd64 (or linux/arm64)
   docker pull python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
   ```
3. **Install the app** (README "Setup"), then `copy .env.example .env` and set in `.env`:
   `ADMIN_PIN` (a new PIN), `CODE_RUNNER=docker`, `HINT_COOLDOWN_CONDITIONS` (the team's R01 decision).
4. **Check the runner and the content on this laptop:**
   ```powershell
   $env:CODE_RUNNER = "docker"; .venv\Scripts\python.exe scripts\validate_content.py   # 0 errors
   ```
5. **Full-duration rehearsal and release** (65 min, unattended): follow `docs/integration-verification.md` with
   `E2E_FULL_DURATION=1 E2E_CODE_RUNNER=docker`, then `scripts\check_rehearsal.py` (add `--hint-cooldown` with
   the R01 setting) and `analysis\release.py`. Copy `release.json` outside the repository, to the team's
   restricted storage. If Docker cannot run on this laptop, use a macOS or Linux laptop as the server instead.
   Do not use `CODE_RUNNER=local` with participants: participant code could then read the laptop's files.

## Each session day

1. Start Docker Desktop and wait until it says "running". Connect every laptop to the phone hotspot.
2. Start the app: `.venv\Scripts\python.exe run.py`. Keep this window open.
3. Open `http://localhost:8000/admin`, log in, and check that a test **Run** works on a pilot session
   (if not: Docker is not running).
4. For each participant: take the **next slot** of the allocation schedule from the custodian, choose that
   slot's order and rotation on **New session**, leave **Pilot session** unchecked for real participants,
   create the session and give the participant URL. Read the same welcome text every time.
5. During the session, only answer technical questions. Note any incident (time, participant code, what
   happened) in the session log.
6. After the last session of the day: click every **Export** button, check the six files, copy them to the
   restricted storage and to a second place. Stop the app with Ctrl+C.

## If something goes wrong

| Problem | What to do |
|---|---|
| A participant's laptop cannot open the URL | Same hotspot? Windows firewall rule for port 8000 (README "Local network setup"). |
| "Code runner unavailable" after Run or Submit | Docker Desktop stopped. Start it; the answers are kept and scored on retry. |
| A participant wants to stop | Stop. Follow the withdrawal steps in `docs/experimenter-instructions.md`. Never reuse the slot. |
| Port 8000 already in use | An earlier app window is still open: close it, or stop the process using port 8000. |
