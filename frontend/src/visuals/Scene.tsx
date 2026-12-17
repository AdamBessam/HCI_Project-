// One entry point for every scene. The caller states the mode; assessment pages always pass "situation".

import GearScene from "./GearScene";
import PixelScene from "./PixelScene";
import RunsScene from "./RunsScene";
import { HighlightContext } from "./highlight";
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
  highlight?: string | null; // explain only: the target under a lesson link
  onTarget?: (id: string | null) => void;
}

export default function SceneView(props: SceneProps) {
  const { scene, mode, highlight = null, onTarget } = props;
  // Situation pictures (checks, exercise stems) never highlight or report pointing.
  const linked = mode === "explain" ? { highlight, onTarget } : { highlight: null };
  return (
    <HighlightContext.Provider value={linked}>
      {scene.kind === "runs" ? <RunsScene scene={scene} />
        : scene.kind === "gears" ? <GearScene {...props} scene={scene} />
          : scene.kind === "pixels" ? <PixelScene {...props} scene={scene} />
            : <MissingKind scene={scene} />}
    </HighlightContext.Provider>
  );
}

/** Explain mode plays something for every kind: pixels encode unless told otherwise, gears turn. */
export function defaultPlay(scene: Scene): Play | undefined {
  if (scene.kind === "gears") return "turn";
  if (scene.kind === "pixels") return scene.scan === "compare" ? "compare" : "encode";
  return undefined;
}

export type { Scene, SceneMode };

/** A scene of a kind this build has no renderer for (a topic still in prototype): say so, show its data. */
function MissingKind({ scene }: { scene: Scene }) {
  const kind = (scene as { kind?: string }).kind ?? "unknown";
  return (
    <figure className="scene missing-kind" role="note">
      <figcaption>No renderer for <code>{kind}</code> pictures in this build yet</figcaption>
      <pre>{JSON.stringify(scene, null, 1).slice(0, 600)}</pre>
    </figure>
  );
}
