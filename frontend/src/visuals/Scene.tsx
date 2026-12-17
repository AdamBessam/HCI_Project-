// One entry point for every scene. The caller states the mode; assessment pages always pass "situation".

import GearScene from "./GearScene";
import PixelScene from "./PixelScene";
import RunsScene from "./RunsScene";
import ImageScene from "./kinds/image";
import TerrainScene from "./kinds/terrain";
import { HighlightContext } from "./highlight";
import type { FocusTarget, Play, Scene, SceneMode } from "./types";

export interface SceneProps {
  scene: Scene;
  mode: SceneMode;
  play?: Play;
  options?: Record<string, unknown>;
  flip?: number[];
  variant?: { teeth: number[] };
  inset?: "axle";
  focus?: FocusTarget[];
  autoPlay?: boolean;
  startAtEnd?: boolean;
  onPlayedThrough?: () => void;
  onReplay?: () => void;
  onSkip?: () => void;
  size?: "small" | "medium" | "large";
  highlight?: string | null; // explain only: the target under a lesson link
  onTarget?: (id: string | null) => void;
}

function legacyNumericFocus(focus?: FocusTarget[]): number[] | undefined {
  if (!focus?.length) return undefined;
  const nums = focus.map((f) => (typeof f === "number" ? f : Number(/^(?:w|c):(\d+)$/.exec(f)?.[1] ?? NaN)));
  return nums.every(Number.isInteger) ? nums : undefined;
}

export default function SceneView(props: SceneProps) {
  const { scene, mode, highlight = null, onTarget, focus } = props;
  // Situation pictures (checks, exercise stems) never highlight or report pointing.
  const linked = mode === "explain" ? { highlight, onTarget } : { highlight: null };
  const numFocus = legacyNumericFocus(focus);
  return (
    <HighlightContext.Provider value={linked}>
      {scene.kind === "runs" ? <RunsScene scene={scene} />
        : scene.kind === "gears" ? <GearScene {...props} scene={scene} focus={numFocus} />
          : scene.kind === "pixels" ? <PixelScene {...props} scene={scene} focus={numFocus} />
            : scene.kind === "image" ? <ImageScene {...props} scene={scene} />
              : scene.kind === "terrain" ? <TerrainScene {...props} scene={scene} />
                : <MissingKind scene={scene} />}
    </HighlightContext.Provider>
  );
}

/** Explain mode plays something for every kind when no explicit play name is supplied. */
export function defaultPlay(scene: Scene): Play | undefined {
  if (scene.kind === "gears") return "turn";
  if (scene.kind === "pixels") return scene.scan === "compare" ? "compare" : "encode";
  if (scene.kind === "image") {
    if (scene.frames?.length) return "sequence";
    if (scene.stages?.length) return "pipeline";
    if (scene.other?.length) return "compare";
    if (scene.values?.length) return "sort";
    return undefined;
  }
  if (scene.kind === "terrain") {
    if (scene.view === "method-climb" || scene.method === "method-climb") return "method-climb";
    if (scene.view === "method-flow" || scene.method === "method-flow") return "method-flow";
    if (scene.start) return "flowsolve";
    if (scene.marks?.routes?.length) return "routes";
    return undefined;
  }
  return undefined;
}

export type { Scene, SceneMode };

/** A scene of a kind this build has no renderer for: say so, show its data. */
function MissingKind({ scene }: { scene: Scene }) {
  const kind = (scene as { kind?: string }).kind ?? "unknown";
  return (
    <figure className="scene missing-kind" role="note">
      <figcaption>No renderer for <code>{kind}</code> pictures in this build yet</figcaption>
      <pre>{JSON.stringify(scene, null, 1).slice(0, 600)}</pre>
    </figure>
  );
}
