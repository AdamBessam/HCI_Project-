// One entry point for every scene. The caller states the mode; assessment pages always pass "situation".

import GearScene from "./GearScene";
import PixelScene from "./PixelScene";
import RunsScene from "./RunsScene";
import type { Play, Scene, SceneMode } from "./types";

export interface SceneProps {
  scene: Scene;
  mode: SceneMode;
  play?: Play;
  flip?: number[];
  variant?: { teeth: number[] };
  inset?: "axle";
  focus?: number[];
  autoPlay?: boolean;
  startAtEnd?: boolean;
  onPlayedThrough?: () => void;
  onReplay?: () => void;
  onSkip?: () => void;
  size?: "small" | "medium" | "large";
}

export default function SceneView(props: SceneProps) {
  const { scene } = props;
  if (scene.kind === "runs") return <RunsScene scene={scene} />;
  if (scene.kind === "gears") return <GearScene {...props} scene={scene} />;
  return <PixelScene {...props} scene={scene} compact={props.size === "small"} />;
}

/** Explain mode plays something for every kind: pixels encode unless told otherwise, gears turn. */
export function defaultPlay(scene: Scene): Play | undefined {
  if (scene.kind === "gears") return "turn";
  if (scene.kind === "pixels") return scene.scan === "compare" ? "compare" : "encode";
  return undefined;
}

export type { Scene, SceneMode };
