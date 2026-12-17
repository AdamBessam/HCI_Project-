# Two-domain tutor study

Each participant completes two blocks, one with each tutor. We use 16 cells to cross tutor order, domain order and the direction of forms X and Y independently for each domain. Orders A and B start with genetics, and C and D start with transmissions. A and C start with the sequential tutor. The form rotation values 0–3 encode which domain starts with Y. The admin preview shows the actual order and forms, and any override is logged.

Each block opens with an untimed topic reference. Explicit confirmation starts the eight-question pre-test, then tutor instructions, two practice exercises, a percentage prediction, an eight-question post-test and a questionnaire. The domain reference is available throughout its block, including both assessments. Assessments have no tutor or correctness feedback. Each four-question page has its own two-minute timer and is submitted before the next page opens. Each practice exercise has three minutes. The system tutor reveals the next hint in order. The learner tutor gives access to all four levels immediately. Both include the full solution. The seven IMI items and the manipulation check are scored as before. After both questionnaires, the app asks optional questions about each part and an overall preference before debriefing. The event log records reference opens and closes, and explicit revisits using the numbered controls. These indicate interaction with the reference or tutor. They cannot establish reading time.

## Run locally

1. The draft banks are included at `content/dual-domain/genetics.json` and `content/dual-domain/transmissions.json`. To use another reviewed pair, set `STUDY_CONTENT_DIR` to their directory. The interface and exports load without them, but creating a session requires both.
2. Run `python scripts/validate_content.py --dual-domain <bank-directory>`, then `make build` and `make serve` from the project checkout. The default database is `data/dual-domain-mcq-v1.db`.
3. Visit `/admin`, check the two assignments and open the participant link. Study sessions automatically draw the next concealed cell from shuffled cycles of 16. Set `ALLOCATION_SEED` before the first study assignment or let the app generate a seed. SQLite retains the seed and slot across restarts and withdrawals. Pilots use a separate sequence with optional overrides. Each study creation event records the seed, slot and planned and actual assignments. Reproduce the sequence with `python analysis/allocation.py --seed <seed> --cycles <count>`.

Keep standard timings at `TIME_SCALE=1`. Rehearsals with synthetic banks set `STUDY_SYNTHETIC=true` and use a disposable database. Run `python -m pytest -m e2e backend/tests/test_mcq_e2e.py` after building to rehearse both tutor orders in Chrome with the included banks. Set `E2E_FULL_DURATION=1` for standard page and practice clocks.

A domain file uses `schemaVersion: 1` and contains an ID, title, reference, forms X and Y with eight items each, and two training exercises. Items have stable IDs, four options with stable IDs A–D and one correct option ID. A training exercise has its own item count and four ordered hint levels. Keep bank IDs and option IDs stable once a pilot release is frozen. Restart after changing content.

## Exports and release

`quiz_items.csv` joins each submitted item to its attempt and contains the item ID, selected option ID and correctness. `attempts.csv` also carries the full answer and correctness arrays. Block scores use the proportion of correct items across the whole phase, so the two practice exercises can have different lengths. Learning gain is post-test percentage minus pre-test percentage. Time gain is pre-test duration minus post-test duration in seconds. Each duration sums the two page times. Expired pages count as the full allotted time and are identified in the export. Prediction error is predicted percent minus actual post-test percent. Hint events capture each distinct revealed level and the choices present at that point.

A release needs a clean build and a completed, full-duration recorded pilot. Freeze it with `python analysis/release.py --dump <dump.json> --session-key <key> --out <release.json> --content <bank-directory>`. Analyse it with `python analysis/analyze.py --data <export-directory> --release <release.json> --cohort pilot --out <output-directory>`. Analysis checks item keys, page timing and block metrics against the raw export. A mixed export requires explicit selection with `--exclude-other-releases`.

Use `STUDY_PROTOCOL=paper-aligned-v1` for the older protocol and the original checkout for any in-progress historical session pinned to that build. The old database is separate by default. Existing historical exports and release manifests still use their original protocol and scoring rules.

## Human pilot decisions

Check whether the two forms in each domain measure the same skills at comparable difficulty, and whether people can answer each page within two minutes using the reference. Check whether three minutes per practice exercise gives enough opportunity to use the hints. Review the final banks, wording, recruitment and consent before fixing the scientific release.
