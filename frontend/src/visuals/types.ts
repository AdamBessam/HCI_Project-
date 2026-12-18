// Scenes as the banks describe them (schemaVersion 2 and 3). A scene is a situation, never its solution:
// what a renderer may derive from it depends on where it is shown (see SceneMode).

export type Colour = "black" | "white";

export interface PixelScene {
  kind: "pixels";
  rows: string[]; // "1" black, "0" white, read left to right from the top
  scan?: "rows" | "columns" | "compare";
}

export interface RunsScene {
  kind: "runs";
  lines: [number, Colour][][];
}

export interface GearScene {
  kind: "gears";
  teeth: number[];
  links: ("touch" | "axle")[]; // links[i] joins wheels i and i+1
  direction: "clockwise" | "counterclockwise"; // the input wheel's given direction
  turns?: number; // the input wheel's given number of turns
  labels?: string[];
}

export interface ImageDust {
  seed?: number;
  rate?: number;
}

export interface ImageRegion {
  id: string;
  label?: string;
  x: number; // normalized 0..1
  y: number;
  w: number;
  h: number;
}

export interface MagnifyRect {
  x: number; // normalized 0..1
  y: number;
  w: number;
  h: number;
  label?: string;
}

export interface ImageScene {
  kind: "image";
  values?: number[]; // row-major grayscale values 0..255
  width?: number; // default 3
  other?: number[]; // second patch for A/B comparison
  marks?: number[]; // zero-based cell offsets to highlight as given A/B/centre
  change?: number; // replacement centre value for before/after demos
  stages?: ("mean" | "median")[]; // multi-stage filtering pipeline
  asset?: string; // filename inside assets/<domain>/
  crop?: [number, number, number, number];
  size?: [number, number];
  dust?: ImageDust;
  frames?: string[]; // ordered filenames for "sequence" play (explain mode only)
  regions?: ImageRegion[];
  /** Explicit magnifiable visual regions (normalized 0..1) or false to disable magnification. */
  magnify?: boolean | MagnifyRect[];
  alt?: string;
}

export type TerrainFeature =
  | { type: "plane" | "tilt"; z?: number; base?: number; gx?: number; gy?: number }
  | { type: "hill" | "basin"; id?: string; at: [number, number]; h: number; r: number | [number, number, number, number]; rot?: number; p?: number }
  | { type: "ridge" | "valley"; id?: string; path: [number, number][]; h: number | number[]; w: number }
  | { type: "noise"; amp: number; scale: number; seed: number; oct?: number };

export interface TerrainLake {
  id: string;
  name?: string;
  level?: number;
  depth?: number;
  at: [number, number];
  label?: boolean;
}

export interface TerrainPoint {
  id: string;
  x: number;
  y: number;
  kind?: "start" | "drop" | "spot";
  spot?: boolean;
  label?: string;
  dir?: [number, number];
}

export interface TerrainSegment {
  id: string;
  from: [number, number] | string;
  to: [number, number] | string;
  side?: number;
}

export interface TerrainRoute {
  id: string;
  via: [number, number][];
  style?: 1 | 2 | 3 | 4;
  labelAt?: number;
}

export interface TerrainProfileSpec {
  via?: [number, number][];
  samples?: [number, number][]; // pre-sampled normalized [t, z] points (D2 Stage 1 profile options)
  mode?: "true" | "reverse" | "raise" | "path";
  bump?: { at: number; dz: number; w: number };
  ymin?: number;
  ymax?: number;
  startLabel?: string;
  endLabel?: string;
  xNorm?: boolean;
  limit?: number;
  limitLabel?: string;
}

export interface TerrainLessonMarks {
  section?: [[number, number], [number, number]];
  walk?: [number, number][];
  drop?: [number, number];
  east?: [number, number];
  west?: [number, number];
  westLabel?: [number, number];
  valley?: [number, number][];
  ridge?: [number, number][];
}

export interface TerrainScene {
  kind: "terrain";
  size?: [number, number];
  interval?: number;
  features?: TerrainFeature[];
  relief?: { base?: number; tilt?: [number, number]; gx?: number; gy?: number; features: TerrainFeature[] };
  lakes?: TerrainLake[];
  marks?: {
    points?: TerrainPoint[];
    segments?: TerrainSegment[];
    routes?: TerrainRoute[];
    section?: [[number, number], [number, number]];
    valley?: [number, number][];
    ridge?: [number, number][];
  };
  view?: "map" | "relief" | "flatten" | "split" | "section" | "map+profile" | "relief+map" | "profile" | "recon" | "method" | "method-climb" | "method-flow";
  method?: "method-climb" | "method-flow";
  tint?: boolean; // IGNORED in situation mode
  shade?: boolean; // IGNORED in situation mode
  labels?: boolean;
  legend?: boolean;
  profile?: TerrainProfileSpec;
  recon?: {
    flip?: number;
    to?: "ridge" | "valley";
    clay?: boolean;
    camera?: { az?: number; tilt?: number; exag?: number };
    model?: TerrainScene;
  };
  lessonMarks?: TerrainLessonMarks;
  start?: [number, number];
  limit?: number;
  alt?: string;
}

export type Scene = PixelScene | RunsScene | GearScene | ImageScene | TerrainScene;

export type Play =
  | "encode"
  | "decode"
  | "flip"
  | "compare"
  | "turn"
  | "zoom"
  | "pool"
  | "sort"
  | "slide"
  | "wipe"
  | "spot"
  | "strategy"
  | "rank"
  | "sequence"
  | "pipeline"
  | "rise"
  | "flatten"
  | "section"
  | "trace"
  | "sync"
  | "flow"
  | "flowsolve"
  | "routes"
  | "method-climb"
  | "method-flow";

export type FocusTarget = number | string;

export interface LessonStep {
  id: string;
  title: string;
  text: string;
  visual?: Scene;
  play?: Play;
  options?: Record<string, unknown>;
  flip?: number[];
  variant?: { teeth: number[] };
  inset?: "axle";
}

/**
 * situation: assessments and practice stems. Static, only what the question gives: no motion, no run brackets, no
 *            derived directions, speeds, filtered pixels, sorted lists, relief tints or hillshade. Enforced here.
 * explain:   lesson steps and revealed hints. Animation and derived values are allowed.
 */
export type SceneMode = "situation" | "explain";

/** How a lesson animation ended up, recorded when the participant starts the check (contract: lesson_motion). */
export type MotionRecord = "played" | "skipped" | "static";
