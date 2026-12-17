// Scenes as the banks describe them (backend/dual_domain.py, schemaVersion 2). A scene is a situation, never its
// solution: what a renderer may derive from it depends on where it is shown (see SceneMode).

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

export type Scene = PixelScene | RunsScene | GearScene;

export type Play = "encode" | "decode" | "flip" | "compare" | "turn";

export interface LessonStep {
  id: string;
  title: string;
  text: string;
  visual?: Scene;
  play?: Play;
  flip?: number[];
  variant?: { teeth: number[] };
  inset?: "axle";
}

/**
 * situation: assessments and practice stems. Static, only what the question gives: no motion, no run brackets, no
 *            derived directions or speeds. Enforced here, whatever the content says.
 * explain:   lesson steps and revealed hints. Animation and derived values are allowed.
 */
export type SceneMode = "situation" | "explain";

/** How a lesson animation ended up, recorded when the participant starts the check (contract: lesson_motion). */
export type MotionRecord = "played" | "skipped" | "static";
