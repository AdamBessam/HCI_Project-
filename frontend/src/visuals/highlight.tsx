// Linked highlighting between lesson text and its picture (rendering contract §2).
//
// Lesson text may contain [[target|words]] (or [[target]], which shows the target's own label). Hovering or
// focusing the words outlines the target in the picture; pointing at that part of the picture marks the words.
// Targets are named by the scene kind: gears "w:N" (wheel N), pixels "c:N" (square N), "r:N" (row N),
// "col:N" (column N). Situation pictures never highlight anything.

import { createContext, useContext, type ReactNode } from "react";
import { imageTargets } from "./kinds/image";
import { terrainTargets } from "./kinds/terrain";
import type { Scene } from "./types";

interface HighlightState {
  highlight: string | null;
  onTarget?: (id: string | null) => void;
}

export const HighlightContext = createContext<HighlightState>({ highlight: null });
export const useHighlight = () => useContext(HighlightContext);

export function targetsOf(scene: Scene | undefined): { id: string; label: string }[] {
  if (!scene) return [];
  if (scene.kind === "gears") {
    return scene.teeth.map((_, i) => ({ id: `w:${i + 1}`, label: scene.labels?.[i] ?? `wheel ${i + 1}` }));
  }
  if (scene.kind === "pixels") {
    const columns = scene.rows[0].length;
    return [
      ...Array.from({ length: scene.rows.length * columns }, (_, i) => ({ id: `c:${i + 1}`, label: `square ${i + 1}` })),
      ...scene.rows.map((_, i) => ({ id: `r:${i + 1}`, label: `row ${i + 1}` })),
      ...Array.from({ length: columns }, (_, i) => ({ id: `col:${i + 1}`, label: `column ${i + 1}` })),
    ];
  }
  if (scene.kind === "image") return imageTargets(scene);
  if (scene.kind === "terrain") return terrainTargets(scene);
  return [];
}

/** Zero-based cells of a pixel target ("c:N", "r:N", "col:N"); empty for anything else. */
export function pixelCells(target: string | null, rows: number, columns: number): Set<number> {
  const cells = new Set<number>();
  const match = /^(c|r|col):(\d+)$/.exec(target ?? "");
  if (!match) return cells;
  const n = Number(match[2]) - 1;
  if (match[1] === "c" && n < rows * columns) cells.add(n);
  if (match[1] === "r" && n < rows) for (let c = 0; c < columns; c++) cells.add(n * columns + c);
  if (match[1] === "col" && n < columns) for (let r = 0; r < rows; r++) cells.add(r * columns + n);
  return cells;
}

const MARK = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]|`([^`]+)`/g;

/** Lesson text with its [[target|words]] links and `code`. */
export function LinkedText({ text, scene, active, onTarget }: {
  text: string;
  scene?: Scene;
  active: string | null;
  onTarget: (id: string | null) => void;
}) {
  const labels = new Map(targetsOf(scene).map((target) => [target.id, target.label]));
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(MARK)) {
    const at = match.index ?? 0;
    if (at > last) parts.push(text.slice(last, at));
    if (match[3] !== undefined) {
      parts.push(<code key={at}>{match[3]}</code>);
    } else {
      const target = match[1].trim();
      const words = match[2] ?? labels.get(target) ?? target;
      parts.push(
        <span key={at} className={`link-mark${active === target ? " on" : ""}`} tabIndex={0} data-target={target}
          onMouseEnter={() => onTarget(target)} onMouseLeave={() => onTarget(null)}
          onFocus={() => onTarget(target)} onBlur={() => onTarget(null)}>
          {words}
        </span>,
      );
    }
    last = at + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}

/** The plain words of a text with links, for places that show no picture (the drawer's titles, screen readers). */
export function plainText(text: string): string {
  return text.replace(MARK, (_, target: string, words: string, code: string) => code ?? words ?? target);
}
