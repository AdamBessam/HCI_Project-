# Content and rendering contract for visual study topics

Draft 3, 17 Dec 2026, branch `feat/interactive-learning-experience`. Updates Draft 2 with the approved decisions for
digital image processing (`image-processing`) and topographic map interpretation (`topography`), the implemented
`image` and `terrain` renderers, and the `visual-mcq-v3` development protocol.

The default protocol on this branch remains `dual-domain-mcq-v1`. Both `interactive-mcq-v2` and `visual-mcq-v3` are
opt-in (`STUDY_PROTOCOL=visual-mcq-v3` with `STUDY_CONTENT_DIR`). Historical protocols (`paper-aligned-v1`,
`dual-domain-mcq-v1`, `interactive-mcq-v2`) and `analysis/` are unchanged.

## 1. Fixed study structure and protocol identifiers

| Setting | Value (`visual-mcq-v3`) |
|---|---|
| `protocol_version` | `visual-mcq-v3` |
| `measurement_version` | `visual-block-metrics-v3` |
| Provenance schema | `session-provenance-mcq-v3` |
| Domain ids (`subtopic`) | `image-processing`, `topography` |
| Default database | `data/visual-mcq-v3.db` |
| Background familiarity keys | `know_image-processing`, `know_topography` |

- Two counterbalanced parts (16-cell order A to D x form rotation 0 to 3), one topic and one tutor condition per part.
- Each part runs: untimed lesson, first check (2 forward pages of 4 items, 2 min per page, provisional), tutor intro,
  2 guided practice exercises (3 min each, provisional), prediction via 0 to 8 selectable tiles, final check (2 pages of
  4), and ratings (original 7 IMI Perceived Choice items and scoring plus separate manipulation check).
- Two tutor conditions: `system` (levels open sequentially, 1 to 4) and `learner` (any level at any time). Identical
  educational content and visual presentation in both conditions. No cooldown, no live generation, and no correctness
  feedback.
- Reference scope in `visual-mcq-v3`: the lesson is untimed and replayable; during checks and practice, the reference
  drawer shows the topic's rule sections only (no "Lesson steps" tab, no replays, no worked outputs). The backend
  rejects `lesson_replay` events with `context: "reference"` in `visual-mcq-v3`.
- Exact tutor level labels (owned by `content/visual-texts.json`, stationary and always visible while a hint scrolls):
  1. `Help me get started`
  2. `Show me the method`
  3. `Walk me through a similar example`
  4. `Show me the solution`

| Level | Permitted content | Visual |
|---|---|---|
| 1 | Where to look. No method, no derived values. | Highlights parts of the exercise stimulus (`focus`, optional `play: "spot"`) or a spotlight sequence (`visual` with `play: "sequence"`). |
| 2 | Numbered method steps without the exercise answer. | Optional general animated method diagram (`visual` + `play`), labelled `"The method, in general · not this exercise"`. Never uses exercise or example values. |
| 3 | Worked example on a separate situation. | Its own scene (`visual` + `play`), labelled `"Example · not this exercise"`. |
| 4 | Full working for this exercise. | Either animates the exercise scene (`play`) or displays a server-held solution `visual` (e.g. a multi-frame strip sent only after level 4 is revealed). |

## 2. Bank file (schemaVersion 3)

One JSON file per topic (`image-processing.json`, `topography.json`), validated by `backend/scenes.py` (`Domain3`) and
`scripts/validate_content.py --interactive <path>`. Every object is closed (`extra="forbid"`).

```json
{
  "schemaVersion": 3,
  "id": "image-processing",
  "title": "Restoring a photograph",
  "accent": "teal",
  "reference": { "title": "Quick reference", "sections": [{ "title": "Mean", "body": "..." }] },
  "lesson": [LessonStep],
  "forms": { "X": [Item, "... 8 items"], "Y": [Item, "... 8 items"] },
  "training": [Exercise, Exercise]
}
```

- `accent`: one of `teal`, `amber`, `violet`, `rose` (mapped to WCAG AA tokens in `frontend/src/tokens.css`).
- `LessonStep`: `id` (unique slug), `title`, `text` (plain text with inline `` `code` `` and `[[target|words]]` linked
  highlighting), optional `visual`, optional `play`, optional `options`, optional author-only `action` (stripped before
  sending to the browser). Unknown link targets fail validation.
- `Item`: `id`, `prompt`, `options` (4 strings or `{ "id"?: "A".."D", "text"?: "...", "visual"?: Scene }` objects for
  visual answer options rendered in a 2 x 2 grid), `answer` (or `correctOptionId`, `"A"` to `"D"`), optional `visual`.
  Answer keys stay server-side and are never sent to the browser.
- `Exercise`: `id`, `title`, `statement` (or `prompt`), optional `visual` (situation scene), `questions` (`Item[]`),
  and `hints` (object keyed `"1"` to `"4"` or list of 4 hints). Unrevealed hints stay server-side.

### Assets and provenance

Bitmap assets (PNG, JPEG, WebP, max 1.5 MB each) live beside the bank in `assets/<bank id>/` and are referenced by file
name only (`"asset": "tetons.jpg"`). File names must match `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(png|jpg|jpeg|webp)$` and
must never hint at answers.

- In live sessions (`visual-mcq-v3`), assets are served read-only at `GET /api/assets/<domain>/<filename>` with domain
  allowlisting, filename validation, size checks, and path-traversal guards.
- `backend/provenance.py` hashes every file under `assets/<domain>/` into `content.assets_sha256` inside
  `session-provenance-mcq-v3`, so an asset-only edit invalidates the content snapshot.

## 3. Shared rendering architecture and scene kinds

Both new kinds live in `frontend/src/visuals/kinds/` behind `SceneView` (`frontend/src/visuals/Scene.tsx`) and share
`useTimeline`, `PlayerControls` (Play, Pause, Replay, Step, Show the result), `useMotion` (reduced motion starts at the
end beat and steps through stills), and `HighlightContext` (`LinkedText` <-> picture).

### `image` (`frontend/src/visuals/kinds/image.tsx`, `imageModel.ts`)

Supports real photographs, pixel-level zoom, numeric patches, A/B comparisons, multi-stage pipelines, static neutral
PNG exhibits, and ordered multi-frame sequences:

- Numeric grid fields: `values` (0 to 255 row-major), `width` (default 3), `other` (second patch for A/B), `marks`
  (zero-based marked cells), `change` (before/after demo value), `stages` (list of `"mean"` / `"median"` passes).
- Photo / bitmap fields: `asset` (filename), `crop` (`[sx, sy, sw, sh]`), `size` (`[w, h]`), `dust` (`{ seed, rate }`),
  `frames` (ordered filenames for `play: "sequence"`, forbidden on situation scenes), `regions` (optional normalized
  `{ id, label?, x, y, w, h }` boxes for highlight/focus overlays), `alt`.
- Plays: `zoom`, `pool`, `sort`, `slide`, `wipe`, `spot`, `strategy`, `rank`, `compare`, `sequence`, `pipeline`.
- Link / focus targets: `p:r,c` (one-based row and column), `r:N`, `col:N`, `patch:A`, `patch:B`, `patch:C`,
  `region:<id>`.

### `terrain` (`frontend/src/visuals/kinds/terrain.tsx`, `terrainMath.ts`, `terrainCanvas.ts`)

Procedurally generates terrain from an analytic height specification so contours, lakes, profiles, contour crossings
(using the symmetric touch/endpoint-safe rule), and steepest-descent water flow stay geometrically consistent.

- Spec fields: `size` (`[W, H]` in metres), `interval` (default 50), `features` (or `relief: { base?, gx?, gy?, features }`)
  with feature types `plane` / `tilt`, `hill`, `basin`, `ridge`, `valley`, `noise`; `lakes`; `marks` (`points`,
  `segments`, `routes`); `view` (`map`, `relief`, `split`, `section`, `map+profile`, `relief+map`, `profile`, `recon`,
  `method-climb`, `method-flow`); `profile` (for visual profile options); `recon` (`{ flip, to, clay? }` for 3D
  diagnostic items); `lessonMarks`; `start`; `limit`; `tint` / `shade` (explain mode only).
- Plays: `turn`, `rise`, `flatten`, `section`, `trace`, `sync`, `flow`, `flowsolve`, `routes`, `method-climb`,
  `method-flow`.
- Link / focus targets: `pt:<id>`, `line:<level>`, `route:<id>`, `seg:<id>`, `lake:<id>`, `feature:<id>`, `path:<id>`,
  plus L1 focus helpers `area:above:<level>`, `ring:<id>`, `around:<id>`.
- Contrast guarantees (checked automatically by `backend/tests/test_design_tokens.py`):
  - Tinted explain maps mix relief tints with `--map-paper` (`0.45 * tint + 0.55 * paper`) and keep hillshade <= 1.0.
  - Thin contour lines over all 9 muted relief stops achieve >= 3.1:1 contrast; index contour lines achieve >= 4.2:1.

## 4. Situation mode anti-leakage rules

In `situation` mode (all assessment items, visual answer options, and practice exercise stems):

1. No animation controls, no motion, no linked highlighting.
2. `image` scenes reject `frames` at validation time and render only the given values or neutral bitmap (no filtered
   output copy, no sorted row, no computed mean). Solution strips belong exclusively on hint `"4"` (or `"1"`..`"3"`).
3. `terrain` scenes reject `tint: true` or `shade: true` at validation time and the renderer independently ignores both
   in `situation` mode: check and practice maps show contour lines only, with no relief tint, no hillshade, no streams,
   and no derived profile on map stems.

## 5. Assessment presentation and navigation telemetry (`visual-mcq-v3`)

- Assessments keep the two timed groups of four questions (shared two-minute server-authoritative timer per group; no
  per-question timers).
- Within each group, `visual-mcq-v3` displays **one question at a time** (~55–65% visual stage on the left, ~35–45%
  prompt and options on the right), with a 4-question group navigator (`1`–`4` or `5`–`8`), `Previous` / `Next question`
  buttons, free skipping/revisiting, no auto-advance on selection, and an inline unanswered-question review confirmation
  that never pauses the clock.
- Checkmarks on question pills indicate answered status only, never correctness.
- Diagnostic client event `question_viewed` is validated server-side for `visual-mcq-v3` assessment steps with payload
  `{index, question_id, from_index, trigger, visit, answered}` (`index` local `0..3` within the group, `trigger` in
  `initial`, `reload`, `next`, `prev`, `jump`, `review`, `keyboard`). It records UI display transitions only and must
  not be interpreted as reading time or cognitive effort.

## 6. Content preview (`/kit`) and validation

- Open `http://localhost:8765/kit` (local only, nothing sent to the server).
- Load any schema 2 or 3 bank JSON with "Open a bank file…". For topics with bitmap assets, select the image files with
  "Load assets…" to bind them in-memory via object URLs.
- Preview the Lesson, Check groups (Form X/Y, Group 1/2, one question at a time for schema 3), Tutor intro, Practice in
  both conditions ("Hints in order" and "Any level"), and automated Content checks (including `image`/`terrain` link
  resolution and situation anti-leakage).
- CLI validation: `python scripts/validate_content.py --interactive content/visual [--domain-verifier <script> ...]`.
  Checks schema 3 rules, asset presence/headers/zero orphans, balanced 8-item form key counts, monotonic profile
  samples, and optional external domain mathematical verifiers.
