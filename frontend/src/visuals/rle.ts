import type { Colour, PixelScene } from "./types";

export interface Run {
  colour: Colour;
  length: number;
  cells: number[]; // flat, zero-based indices in reading order (row by row)
}

export const colourOf = (bit: string): Colour => (bit === "1" ? "black" : "white");

/** The reading paths of a scene: each path is one line of a message and resets the run. */
export function paths(scene: PixelScene, scan: "rows" | "columns"): number[][] {
  const width = scene.rows[0].length;
  const height = scene.rows.length;
  if (scan === "rows") return scene.rows.map((_, row) => Array.from({ length: width }, (_, col) => row * width + col));
  return Array.from({ length: width }, (_, col) => Array.from({ length: height }, (_, row) => row * width + col));
}

export function bitAt(scene: PixelScene, cell: number): string {
  const width = scene.rows[0].length;
  return scene.rows[Math.floor(cell / width)][cell % width];
}

/** Runs along one path, e.g. "111001" -> 3 black, 2 white, 1 black. */
export function runsAlong(scene: PixelScene, path: number[]): Run[] {
  const runs: Run[] = [];
  for (const cell of path) {
    const colour = colourOf(bitAt(scene, cell));
    const last = runs[runs.length - 1];
    if (last && last.colour === colour) {
      last.length += 1;
      last.cells.push(cell);
    } else {
      runs.push({ colour, length: 1, cells: [cell] });
    }
  }
  return runs;
}

export function flipCells(scene: PixelScene, oneBased: number[]): PixelScene {
  const width = scene.rows[0].length;
  const rows = scene.rows.map((row) => row.split(""));
  for (const n of oneBased) {
    const cell = n - 1;
    const row = Math.floor(cell / width);
    rows[row][cell % width] = rows[row][cell % width] === "1" ? "0" : "1";
  }
  return { ...scene, rows: rows.map((row) => row.join("")) };
}

export const runLabel = (length: number, colour: Colour) => `${length} ${colour}`;
