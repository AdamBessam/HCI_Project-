# Content and rendering contract for topic prototypes

Draft 2, 17 Dec 2026, branch `feat/interactive-learning-experience`. Draft 1 went to B and D earlier today;
this one adds D's answers for topography and what B's image-processing prototype (`~/hci-image-studio`)
already does.

This contract is for the two candidate topics being prototyped now: digital image processing (Agent B) and
topographic map interpretation (Agent D). It describes what a topic has to provide so its lesson, diagrams,
animations, questions and hints drop into the participant app without a redesign. Nothing in here adds either
topic to the experiment. That only happens after Anas approves the prototypes. The running protocol
(`interactive-mcq-v2`, compression and transmissions) is unchanged.

## 1. What stays fixed, whatever the topic

These come from the study design. A topic cannot change them.

- Two parts, one topic each. Each part runs: untimed lesson, first check (2 pages of 4 questions, 2 min each),
  tutor intro, 2 practice exercises (3 min each, tutor beside them), estimate (0 to 8), final check (2 pages
  of 4), ratings (7 perceived-control items and the manipulation check, unchanged).
- Two tutor conditions: hints open in order (system) or any level at any time (learner). The content is
  identical in both. The condition only decides which cards can be opened. There is no cooldown, no live
  generation and no feedback on correctness anywhere.
- Checks are unaided: no tutor, no hints and no correctness feedback. The topic reference stays available in a
  side panel on every page of a part, checks included.
- The hint labels belong to the app (`content/interactive-texts.json`), not to a bank, so both topics read the
  same. Today they are the brief's labels, "Help me get started", "Show me the steps", "Walk me through a similar
  example", "Show me the solution". B's prototype says "Show me the method" for level 2: if we want that wording,
  Anas decides it for the whole study.
- Four hint levels per exercise, always with the same meaning and each more informative than the one before:

  | Level | What it may contain | Picture |
  |---|---|---|
  | 1 | Where to look. No method, no values. | Outlines parts of the exercise picture (`focus`). May play a highlight-only animation (`play`, e.g. B's `spot`) that adds no value. |
  | 2 | The method as numbered steps, without the answer. | Optional (NEW): a small general method diagram (`visual`), shown as "The method, in general · not this exercise". It uses neither the exercise's numbers nor the example's. If C objects, the app drops it and the text still stands. |
  | 3 | A worked example on a different situation. | Its own picture (`visual`, may play), shown as "Example · not this exercise". |
  | 4 | The full working for this exercise. | May animate the exercise picture (`play`), because the answer is shown anyway. |

## 2. Bank file (one JSON file per topic)

Same shape as today's `content/interactive/<topic>.json` (schemaVersion 2), with the additions marked NEW.

```json
{
  "schemaVersion": 3,
  "id": "image-processing",
  "title": "Restoring a photograph",
  "accent": "teal",
  "reference": { "title": "Quick reference", "sections": [{ "title": "Mean", "body": "..." }] },
  "lesson": [LessonStep, "..."],
  "forms": { "X": [Item, "... 8 items"], "Y": [Item, "... 8 items"] },
  "training": [Exercise, Exercise]
}
```

- `id` (NEW): lowercase, digits and hyphens. It becomes the domain id in the plan and in exports, so it must not
  change once real sessions exist.
- `accent` (NEW): one of `teal`, `amber`, `violet`, `rose`. The app maps it to contrast-tested tokens
  (`--topic`, `--topic-soft`). Topics never set raw colours for chrome.
- Forms X and Y are the two matched halves. Each participant gets one as the first check and the other as the
  final check, counterbalanced. Each form has 8 items, split by the plan into 2 pages of 4.
- Every object is closed: a field the contract doesn't name fails validation. Kind-specific numbers (B's
  `change: 56` on a level 3 hint, say) go inside the scene, where the kind's own model checks them.

### LessonStep

```json
{
  "id": "mean",
  "title": "Share the brightness",
  "text": "A mean filter replaces [[p:2,2|the centre]] with the average of all nine pixels.",
  "visual": Scene,
  "play": "pool",
  "options": { "...": "kind-specific, see section 3" }
}
```

- 1 to 12 steps. `id`: unique in the lesson, stable, because analysis records `lesson_motion[id]`.
- `text`: plain sentences. Two inline marks are allowed:
  - `` `code` `` for values and short formulas;
  - NEW linked highlighting: `[[target|words]]`, or `[[target]]` when the target's own label should be
    shown. Hovering or focusing the words outlines `target` in the step's picture, and pointing at that part of
    the picture marks the words. Targets are defined by the scene kind (section 3). Unknown targets fail
    validation. This is built and running for gears and pixels (try `/kit`).
- `play`: the name of an animation the kind offers. Leave it out for a still picture.
- `options` (NEW, replaces `flip`, `variant` and `inset` for new kinds): kind-specific parameters, validated
  by the kind.

### Item (one question)

```json
{ "id": "ix1", "prompt": "What will the median put in the centre?",
  "options": ["55", "60", "70", "230"], "answer": "B", "visual": Scene }
```

- 4 options, `answer` A to D. The key lives in the bank, next to the item, and the server never sends it to
  the browser. B keeps the keys in `research/answers.md` for now: they move into the bank before integration.
- NEW: an option may be an object `{ "text": "...", "visual": Scene }` when the choices are pictures, such as
  D's profile-matching items. The four pictures show as a 2 × 2 grid inside the question card, each with its
  letter, at `small` size. Option pictures are situations too (section 4). `text` may be empty.
- `visual` is shown as a situation (section 4). It must contain only what the question gives.

### Exercise (practice)

```json
{ "id": "it1", "title": "Repair a patch of sky", "statement": "...", "visual": Scene,
  "questions": [Item, Item],
  "hints": { "1": {"text": "...", "focus": ["p:2,2"], "play": "spot"},
             "2": {"text": "1. ...\n2. ...\n3. ...", "visual": Scene},
             "3": {"text": "...", "visual": Scene, "play": "rank"},
             "4": {"text": "...", "play": "rank"} } }
```

- `hints` is an object keyed `"1"` to `"4"`, all four present.
- `focus` (level 1): target ids in the exercise's scene. Today's banks use one-based numbers, which keep
  working for pixels and gears.
- `visual` (levels 2 and 3): a separate scene, never the exercise's own.
- `play`: on level 1 and 4 it plays on the exercise's scene, on levels 2 and 3 on the hint's own `visual`.

### Assets (NEW)

Photos and other bitmaps (B's `tetons.jpg`) sit next to the bank in `assets/<bank id>/` and a scene names
them by file name (`"asset": "tetons.jpg"`). PNG, JPEG or WebP, at most 1.5 MB each. The app serves them
read-only. Participants can see asset URLs, so a file name must never hint at an answer (`median-85.png` is
out).

## 3. Scene kinds

A scene is a JSON object with a `kind`. Each kind is one renderer module in `frontend/src/visuals/kinds/` plus
one Pydantic model in `backend/scenes.py` (or a JSON Schema the app translates). A renderer module exports:

```ts
export interface SceneKind<S> {
  kind: string;
  targets(scene: S): { id: string; label: string }[];   // for [[target]] links, focus and screen readers
  plays: Record<string, (scene: S, options?: unknown) => number>; // play name -> number of beats
  describe(scene: S, mode: SceneMode): string;           // accessible description; situation = givens only
  Render(props: SceneRenderProps<S>): JSX.Element;
}

export interface SceneRenderProps<S> {
  scene: S;
  mode: "situation" | "explain";
  play?: string;            // explain only
  options?: unknown;
  beat: number;             // the app's player owns time: 0 .. beats, fractional while playing
  focus?: string[];         // outlined targets (level 1 hints)
  highlight?: string | null; // the target under a [[link]] being hovered or focused
  onTarget?: (id: string | null) => void; // the participant points at a part of the picture
  size: "small" | "medium" | "large";
}
```

Rules for every kind:

- Time belongs to the app. The renderer draws the picture for `beat` and nothing else, with no timers of its
  own. Play, Pause, Replay, Step and Show the result are the shared player controls, so every animation
  behaves the same, can be replayed and never makes anyone wait. A beat is one meaningful change, such as one
  pixel computed, one value sorted into place or one contour crossed, so Step moves one beat. Both prototypes
  draw imperatively today (B's `visuals.mjs`, D's `scenes.js`): porting them to `Render(beat)` is the main
  integration work, so it helps to keep each play a pure function of its beat already.
- Reduced motion: the app starts at the last beat and Step goes through stills. The renderer does not need
  its own reduced-motion branch.
- Text in the drawing must render at 12 px or more at its actual on-screen size. Use the shared
  `useLabelScale` hook (from GearScene), or draw labels in HTML around the SVG.
- Colours come from tokens. The one exception is data: a pixel's grey level, or a map's elevation tint, *is*
  the content and may be drawn from its value. Data tokens, added with the first kind that needs them:
  `--ramp-0` ... `--ramp-10` (greys, B's values are drawn as their own grey), `--relief-0` ... `--relief-8`
  (elevation tints), `--map-contour`, `--map-contour-index`, `--map-water`, `--map-water-line`, `--flow`, and
  `--route-1` ... `--route-3`. A route colour always comes with a letter and a dash pattern, never alone.
- Sizes the app gives: `large` is the lesson stage (about 700 × 480 px at 1366 × 768), `medium` is a question
  card or exercise (300 to 650 px wide; a 2 × 2 card at 1366 gives a map about 520 × 280), `small` is the tutor
  dock and option pictures (about 260 to 300 px wide).

Kinds that exist today, with their link targets: `pixels` (`c:N` square N, `r:N` row N, `col:N` column N),
`runs` (none), `gears` (`w:N` wheel N).

Kinds for the two prototypes:

- `image` (B, as built): `values` (grey levels 0 to 255, row-major), `width` (default 3), `other` (a second
  patch, for A/B comparisons), or `asset` (a photo). Targets: `p:r,c` (one-based row and column), `r:N`,
  `col:N`, and `patch:A` / `patch:B` when there are two. Plays in the prototype: `zoom`, `pool`, `sort`, `slide`,
  `wipe`, `spot`, `strategy`, `rank`, `compare`. A `kernel` kind (a small weight grid, targets `k` and `k:r,c`)
  only if a later lesson needs weights other than the plain mean.
- `terrain` (D): the landscape is an analytic spec and everything else is derived from it, so contours, profiles
  and answer keys always agree.

  ```json
  { "kind": "terrain", "size": [4000, 3000], "interval": 50,
    "relief": { "base": 200, "features": [{ "type": "hill", "...": "..." }] },
    "lakes": [{ "id": "B", "level": 350, "at": [1200, 900] }],
    "marks": { "points": [{ "id": "A", "x": 800, "y": 400, "spot": true }],
               "segments": [{ "id": "a", "from": "A", "to": "B" }],
               "routes": [{ "id": "A", "via": [[0, 0], [900, 300]] }] },
    "view": "map" }
  ```

  Feature types `hill`, `ridge`, `valley`, `basin`, `tilt`; views `map`, `relief`, `split`, `section`. Contours
  come from marching squares on a fixed grid; profiles sample the same function along a route. Targets:
  `pt:A`, `line:300`, `route:A`, `seg:a`, `lake:B`, `feature:<id>`. Plays: `rise` (the water level rises and
  leaves each shoreline as a contour), `flatten` (the 3D view tilts down into the map), `trace` (a route and
  its profile build together), `section`, `flow` (water follows the steepest descent), `sync` (the same line
  lit on map and 3D view). One beat is one contour crossed or one level risen. The bank stays hand-written;
  D's verifier recomputes every key from the spec, and it has to run in the validation step (section 6).

## 4. Situation mode (checks and practice stems): what must never show

In situation mode a renderer shows only what the item gives:

- no motion, no player controls;
- no derived values: no filtered output pixel, sorted row or computed mean; no elevation read off a contour
  for the participant, no profile drawn from the map, no direction arrow beyond the one the question states;
- no hint overlays, focus or highlight;
- the same picture in both tutor conditions.

Per topic, from B and D:

- Images: only the patch and values the item states. No output copy, no sorted row.
- Maps: contour lines only. Relief tint gives away "which is higher" and hillshade gives away valley versus
  ridge, so both appear only in lessons and hints. Never draw streams on a water-flow item. A summit value
  needs a spot height, and no item relies on reading a height between two lines (C's rule). "Which way does
  the slope face" is safe only if the labels are the only cue.
- Picture options (profile matching): the four candidates are the givens, so drawing all four is fine; the
  stem's map must not show the route's profile itself.

The app enforces the first and third rules by not passing `play`, `beat`, `focus` or `highlight` in situation
mode (linked highlighting is already switched off there). The second rule is up to the renderer and the
content: if a value is part of the answer, the item's scene must not contain it, and the renderer must not
compute it in situation mode. Each kind gets a test that renders every item of a bank in situation mode and
checks that the answer option's text does not appear in the picture.

## 5. What the app gives a topic

- Layout: Workbench shell (sticky header with timer, Reference and Help), the lesson with text beside a large
  stage, 2 × 2 question cards on checks, practice with the tutor docked on the right.
- Shared components: `PlayerControls`, `useTimeline`, `useMotion` (reduced motion), `useLabelScale`,
  `SceneView` (dispatch by kind), `LinkedText` and `HighlightContext` (linked highlighting), `HintBody`
  (numbered steps), question cards, the reference drawer. Tokens in `frontend/src/tokens.css`.
- The content preview at `/kit`. Start the app locally and open `http://localhost:8765/kit` (local only, like
  `/admin`; it is not part of any session, stores nothing and logs nothing). "Open a bank file…" reads a bank
  JSON in the browser, so it never reaches the server. Views:
  - Lesson: every step at real size, with animation, the player, linked highlighting and the quick reference.
  - Check page: forms X and Y, page 1 or 2, questions as 2 × 2 cards with situation pictures.
  - Tutor intro and Practice: both conditions ("Hints in order" / "Any level"), each exercise with the real
    tutor; hints come from the file.
  - Content checks: shape, counts, levels and link targets, the subset of the validator that runs in a browser.
  Scenes of a kind the app doesn't draw yet (`image`, `terrain` today) show a labelled placeholder with their
  JSON, so the text, layout and hint flow can already be read. Assets don't load in `/kit` yet.

## 6. Delivery and integration

1. A topic is delivered as its bank JSON, its assets, and for new kinds the renderer module and validator. It
   stays in the topic's own folder or branch until Anas approves it.
2. Checks before integration: `scripts/validate_content.py --interactive <bank>` passes (shape, 8 items per
   form, 2 exercises, 4 hints, unique ids, known targets, known plays, keys present); the kind's own verifier
   passes (D's Node verifier, run from the same script); the situation test from section 4 passes; `/kit`
   reads well at 1280 × 720 and 1366 × 768.
3. Integration after approval (my side): port the kind to `frontend/src/visuals/kinds/` and its model to
   `backend/scenes.py`, add asset serving, add the domain ids to the protocol's domain list, then add a new
   protocol version and new measurement and provenance identifiers for the new topics. Today's identifiers are
   never reused for different content. C reviews the analysis side.

Open questions:

- Level 2 method diagrams (section 1): fine for B and D, needs C's view on "increasingly informative".
- Timing: D thinks 2 minutes for 4 map items is tight. C decides; the app reads timings from the protocol.
- Level 2 label: "Show me the steps" (brief) or "Show me the method" (B's prototype). Anas decides.
