// Black and white squares, and the run-length messages that describe them.
//
// situation (assessments, practice stems): the squares and their position numbers only. No brackets, no counts.
// explain (lessons, hints): encode, decode, flip and compare can be played, stepped and replayed.

import { useMemo, useState } from "react";
import { colourOf, flipCells, paths, runLabel, runsAlong, type Run } from "./rle";
import { PlayerControls, useMotion, useTimeline } from "./motion";
import { pixelCells, useHighlight } from "./highlight";
import type { Colour, PixelScene as PixelSceneData, Play, SceneMode } from "./types";

const CELLS = { small: 30, medium: 40, large: 52 } as const;
const GAP = 3;
const TOP = 24; // column numbers
const LABEL_W = 58; // "Row 1"
const BRACKET_H = 30;

interface Props {
  scene: PixelSceneData;
  mode: SceneMode;
  play?: Play;
  flip?: number[];
  focus?: number[]; // one-based cells a hint points at
  autoPlay?: boolean;
  startAtEnd?: boolean;
  onPlayedThrough?: () => void;
  onReplay?: () => void;
  onSkip?: () => void;
  size?: keyof typeof CELLS;
}

export function describeRows(scene: PixelSceneData): string {
  return scene.rows.map((row, i) => `Row ${i + 1}: ${row.split("").map(colourOf).join(", ")}`).join(". ");
}

interface Geometry {
  width: number;
  height: number;
  left: number;
  rowGap: number;
  x: (col: number) => number;
  y: (row: number) => number;
}

function geometry(scene: PixelSceneData, brackets: boolean, cell: number): Geometry {
  const columns = scene.rows[0].length;
  const rows = scene.rows.length;
  const left = rows > 1 ? LABEL_W : 0;
  const rowGap = brackets ? BRACKET_H + 8 : 8;
  return {
    width: left + columns * (cell + GAP) - GAP,
    height: TOP + rows * (cell + rowGap) - (brackets ? 0 : rowGap),
    left,
    rowGap,
    x: (col) => left + col * (cell + GAP),
    y: (row) => TOP + row * (cell + rowGap),
  };
}

function Grid({ scene, g, cell, shownBits, hiddenCells, focus, flipped, cursor }: {
  scene: PixelSceneData;
  g: Geometry;
  cell: number;
  shownBits?: string[]; // rows actually drawn (decode draws from the message)
  hiddenCells?: Set<number>; // not yet drawn
  focus?: Set<number>;
  flipped?: Set<number>;
  cursor?: number | null;
}) {
  const columns = scene.rows[0].length;
  const rows = shownBits ?? scene.rows;
  const { highlight, onTarget } = useHighlight();
  const lit = pixelCells(highlight, scene.rows.length, columns);
  return (
    <g onMouseLeave={onTarget ? () => onTarget(null) : undefined}>
      {Array.from({ length: columns }, (_, col) => (
        <text key={`n${col}`} className="pixel-number" x={g.x(col) + cell / 2} y={TOP - 8} textAnchor="middle">{col + 1}</text>
      ))}
      {scene.rows.length > 1 && scene.rows.map((_, row) => (
        <text key={`r${row}`} className="pixel-row-label" x={0} y={g.y(row) + cell / 2 + 5}>Row {row + 1}</text>
      ))}
      {rows.map((bits, row) => bits.split("").map((bit, col) => {
        const index = row * columns + col;
        const hidden = hiddenCells?.has(index);
        return (
          <rect key={index} x={g.x(col)} y={g.y(row)} width={cell} height={cell} rx={3}
            className={`pixel ${hidden ? "empty" : bit === "1" ? "black" : "white"}${flipped?.has(index) ? " flipped" : ""}`}
            onMouseEnter={onTarget ? () => onTarget(`c:${index + 1}`) : undefined} />
        );
      }))}
      {focus && [...focus].map((index) => (
        <rect key={`f${index}`} className="pixel-focus" x={g.x(index % columns) - 4} y={g.y(Math.floor(index / columns)) - 4}
          width={cell + 8} height={cell + 8} rx={6} />
      ))}
      {[...lit].map((index) => (
        <rect key={`h${index}`} className="pixel-highlight" x={g.x(index % columns) - 3} y={g.y(Math.floor(index / columns)) - 3}
          width={cell + 6} height={cell + 6} rx={5} />
      ))}
      {cursor !== null && cursor !== undefined && (
        <rect className="pixel-cursor" x={g.x(cursor % columns) - 3} y={g.y(Math.floor(cursor / columns)) - 3}
          width={cell + 6} height={cell + 6} rx={5} />
      )}
    </g>
  );
}

function Bracket({ run, g, cell, columns, label, open }: {
  run: Run; g: Geometry; cell: number; columns: number; label: string; open?: boolean;
}) {
  const first = run.cells[0];
  const lastCell = run.cells[run.cells.length - 1];
  const row = Math.floor(first / columns);
  const x1 = g.x(first % columns) + 2;
  const x2 = g.x(lastCell % columns) + cell - 2;
  const y = g.y(row) + cell + 7;
  return (
    <g className={`bracket ${run.colour}${open ? " open" : ""}`}>
      <path d={`M${x1} ${y - 4} V${y} H${x2} V${y - 4}`} />
      {/* Too narrow for "1 white": the count alone, the message line below gives the colour. */}
      <text x={(x1 + x2) / 2} y={y + 17} textAnchor="middle">{x2 - x1 < label.length * 7.5 ? String(run.length) : label}</text>
    </g>
  );
}

export function MessageLine({ runs, label, partial, faded }: {
  runs: { length: number; colour: Colour }[];
  label?: string;
  partial?: boolean; // the last entry is still growing
  faded?: boolean;
}) {
  return (
    <p className={`message-line${faded ? " faded" : ""}`}>
      {label && <span className="message-label">{label}</span>}
      {runs.length === 0 && <span className="message-empty">…</span>}
      {runs.map((run, i) => (
        <span key={i} className={`entry ${run.colour}${partial && i === runs.length - 1 ? " growing" : ""}`}>
          <span className="swatch" aria-hidden="true" />{runLabel(run.length, run.colour)}
        </span>
      ))}
    </p>
  );
}

export default function PixelScene(props: Props) {
  const { scene, mode, play, focus, size = "medium" } = props;
  if (mode === "situation" || !play) {
    return <StaticPixels scene={scene} focus={focus} cell={CELLS[size]} />;
  }
  if (play === "decode") return <DecodePixels {...props} />;
  if (play === "flip") return <FlipPixels {...props} />;
  if (play === "compare" || scene.scan === "compare") return <ComparePixels {...props} />;
  return <EncodePixels {...props} />;
}

function StaticPixels({ scene, focus, cell }: { scene: PixelSceneData; focus?: number[]; cell: number }) {
  const g = geometry(scene, false, cell);
  const focused = focus ? new Set(focus.map((n) => n - 1)) : undefined;
  return (
    <figure className="scene pixels" role="img" aria-label={describeRows(scene) + (focus ? `. Outlined: squares ${focus.join(", ")}.` : "")}>
      <svg viewBox={`-6 0 ${g.width + 12} ${g.height + 6}`} width={g.width + 12} height={g.height + 6}>
        <Grid scene={scene} g={g} cell={cell} focus={focused} />
      </svg>
    </figure>
  );
}

function EncodePixels({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const cell = CELLS[size];
  const { reduced } = useMotion();
  const order = useMemo(() => paths(scene, "rows").flat(), [scene]);
  const lines = useMemo(() => paths(scene, "rows").map((path) => runsAlong(scene, path)), [scene]);
  const timeline = useTimeline({ end: order.length, speed: 2.2, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const scanned = Math.floor(timeline.t + 1e-6); // cells read so far
  const g = geometry(scene, true, cell);
  const columns = scene.rows[0].length;
  const seen = new Set(order.slice(0, scanned));
  const cursor = scanned < order.length && !timeline.atStart ? order[scanned] : null;

  // Brackets grow over the cells read so far; an entry is written when its run closes.
  const brackets: { run: Run; open: boolean }[] = [];
  const messages = lines.map((runs) => {
    const written: Run[] = [];
    for (const run of runs) {
      const read = run.cells.filter((cell) => seen.has(cell));
      if (!read.length) break;
      const closed = read.length === run.length;
      brackets.push({ run: { ...run, cells: read, length: read.length }, open: !closed });
      if (closed) written.push(run);
    }
    return written;
  });

  return (
    <figure className="scene pixels explain" aria-label={describeRows(scene)}>
      <svg viewBox={`-6 0 ${g.width + 12} ${g.height + 6}`} width={g.width + 12} height={g.height + 6} aria-hidden="true">
        <Grid scene={scene} g={g} cell={cell} cursor={cursor} />
        {brackets.map(({ run, open }, i) => (
          <Bracket key={i} run={run} g={g} cell={cell} columns={columns} open={open}
            label={open ? String(run.length) : runLabel(run.length, run.colour)} />
        ))}
      </svg>
      <div className="messages" aria-live="polite">
        {messages.map((runs, i) => <MessageLine key={i} runs={runs} label={scene.rows.length > 1 ? `Row ${i + 1}` : "Message"} />)}
      </div>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Read one square" />
    </figure>
  );
}

function DecodePixels({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const cell = CELLS[size];
  const { reduced } = useMotion();
  const runs = useMemo(() => paths(scene, "rows").flatMap((path) => runsAlong(scene, path)), [scene]);
  const lines = useMemo(() => paths(scene, "rows").map((path) => runsAlong(scene, path)), [scene]);
  const timeline = useTimeline({ end: runs.length, speed: 1.1, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const g = geometry(scene, true, cell);
  const columns = scene.rows[0].length;
  const drawnRuns = Math.floor(timeline.t + 1e-6);
  const partial = timeline.t - drawnRuns;
  const drawn = new Set<number>();
  runs.forEach((run, i) => {
    const count = i < drawnRuns ? run.length : i === drawnRuns ? Math.floor(partial * run.length + 1e-6) : 0;
    run.cells.slice(0, count).forEach((cell) => drawn.add(cell));
  });
  const hidden = new Set(runs.flatMap((run) => run.cells).filter((cell) => !drawn.has(cell)));
  let entry = 0;

  return (
    <figure className="scene pixels explain" aria-label={`Message: ${lines.map((line) => line.map((r) => runLabel(r.length, r.colour)).join(", ")).join("; ")}`}>
      <div className="messages source">
        {lines.map((line, i) => (
          <p key={i} className="message-line">
            <span className="message-label">{scene.rows.length > 1 ? `Row ${i + 1}` : "Message"}</span>
            {line.map((run, j) => {
              const index = entry++;
              return (
                <span key={j} className={`entry ${run.colour}${index < drawnRuns ? " used" : index === drawnRuns && timeline.t > 0 && !timeline.atEnd ? " active" : ""}`}>
                  <span className="swatch" aria-hidden="true" />{runLabel(run.length, run.colour)}
                </span>
              );
            })}
          </p>
        ))}
      </div>
      <svg viewBox={`-6 0 ${g.width + 12} ${g.height + 6}`} width={g.width + 12} height={g.height + 6} aria-hidden="true">
        <Grid scene={scene} g={g} cell={cell} hiddenCells={hidden} />
        {runs.slice(0, drawnRuns).map((run, i) => (
          <Bracket key={i} run={run} g={g} cell={cell} columns={columns} label={runLabel(run.length, run.colour)} />
        ))}
      </svg>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Draw one entry" />
    </figure>
  );
}

function FlipPixels({ scene, flip = [], startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const cell = CELLS[size];
  const { reduced } = useMotion();
  // One step: flip the named squares. Undo goes back. With reduced motion the flipped state is shown first.
  const timeline = useTimeline({ end: 1, speed: 1.6, autoPlay: false, startAtEnd, reduced, onPlayedThrough });
  const after = useMemo(() => flipCells(scene, flip), [scene, flip]);
  const flippedNow = timeline.t >= 0.5;
  const current = flippedNow ? after : scene;
  const g = geometry(scene, true, cell);
  const columns = scene.rows[0].length;
  const runs = paths(current, "rows").map((path) => runsAlong(current, path));
  const before = paths(scene, "rows").map((path) => runsAlong(scene, path));
  const flippedCells = new Set(flip.map((n) => n - 1));
  const names = flip.join(" and ");

  return (
    <figure className="scene pixels explain" aria-label={`${describeRows(current)}. ${flippedNow ? `Square ${names} flipped.` : ""}`}>
      <svg viewBox={`-6 0 ${g.width + 12} ${g.height + 6}`} width={g.width + 12} height={g.height + 6} aria-hidden="true">
        <Grid scene={scene} g={g} cell={cell} shownBits={current.rows} focus={flippedCells} flipped={flippedNow ? flippedCells : undefined} />
        {runs.flat().map((run, i) => (
          <Bracket key={`${flippedNow}-${i}`} run={run} g={g} cell={cell} columns={columns} label={runLabel(run.length, run.colour)} />
        ))}
      </svg>
      <div className="messages" aria-live="polite">
        {flippedNow && before.map((line, i) => <MessageLine key={`b${i}`} runs={line} label="Before" faded />)}
        {runs.map((line, i) => <MessageLine key={i} runs={line} label={flippedNow ? "After" : "Message"} />)}
      </div>
      <div className="player" role="group" aria-label="Animation controls">
        {timeline.atStart
          ? <button type="button" className="player-button" onClick={() => {
            if (reduced) timeline.finish(); else timeline.play();
          }}>Flip square {names}</button>
          : <button type="button" className="player-button" onClick={() => {
            timeline.reset();
            onReplay?.();
          }}>Undo</button>}
        {!timeline.atEnd && !timeline.atStart && <button type="button" className="player-button quiet" onClick={() => {
          timeline.finish();
          onSkip?.();
        }}>Show the result</button>}
      </div>
    </figure>
  );
}

function ComparePixels({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const cell = CELLS[size];
  const { reduced } = useMotion();
  const [scan, setScan] = useState<"rows" | "columns">("rows");
  const lines = useMemo(() => paths(scene, scan), [scene, scan]);
  const timeline = useTimeline({ end: lines.length, speed: 0.9, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const traced = Math.floor(timeline.t + 1e-6);
  const partial = timeline.t - traced;
  const g = geometry(scene, false, cell);
  const columns = scene.rows[0].length;
  const centre = (cell: number) => [g.x(cell % columns) + cell / 2, g.y(Math.floor(cell / columns)) + cell / 2];
  const counts = lines.map((path) => runsAlong(scene, path).length);
  const shownCounts = counts.slice(0, traced);

  return (
    <figure className="scene pixels explain compare" aria-label={`${describeRows(scene)}. Reading ${scan}: ${counts.join(" + ")} entries.`}>
      <div className="segmented" role="radiogroup" aria-label="Reading path">
        {(["rows", "columns"] as const).map((option) => (
          <button key={option} type="button" role="radio" aria-checked={scan === option}
            className={scan === option ? "segment on" : "segment"} onClick={() => {
              setScan(option);
              timeline.reset();
              if (!reduced) window.setTimeout(timeline.play, 0);
            }}>
            {option === "rows" ? "Read across (rows)" : "Read down (columns)"}
          </button>
        ))}
      </div>
      <svg viewBox={`-6 0 ${g.width + 60} ${g.height + 30}`} width={g.width + 60} height={g.height + 30} aria-hidden="true">
        <Grid scene={scene} g={g} cell={cell} />
        {lines.map((path, i) => {
          if (i > traced || (i === traced && partial <= 0)) return null;
          const amount = i < traced ? 1 : partial;
          const [x1, y1] = centre(path[0]);
          const [x2, y2] = centre(path[path.length - 1]);
          const ex = x1 + (x2 - x1) * amount;
          const ey = y1 + (y2 - y1) * amount;
          const end = scan === "rows" ? [x2 + cell / 2 + 12, y2 + 5] : [x2, y2 + cell / 2 + 20];
          return (
            <g key={`${scan}-${i}`} className="trace">
              <path d={`M${x1} ${y1} L${ex} ${ey}`} />
              <circle cx={x1} cy={y1} r={4} />
              {i < traced && <text x={end[0]} y={end[1]} textAnchor={scan === "rows" ? "start" : "middle"}>{counts[i]}</text>}
            </g>
          );
        })}
      </svg>
      <p className="compare-total" aria-live="polite">
        {shownCounts.length > 0
          ? <>{shownCounts.join(" + ")}{traced === lines.length && <> = <strong>{counts.reduce((a, b) => a + b, 0)} entries</strong></>}</>
          : <span className="message-empty">Each line starts a fresh run.</span>}
      </p>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Trace one line" />
    </figure>
  );
}

/** Report explicit replays and skips to the caller (the lesson records them), keeping automatic play silent. */
export function wrap<T extends { replay: () => void; finish: () => void; play: () => void; step: () => void; atEnd: boolean }>(
  timeline: T, onReplay?: () => void, onSkip?: () => void,
): T {
  return {
    ...timeline,
    step: () => {
      if (timeline.atEnd) onReplay?.(); // stepping again from the start is a restart too
      timeline.step();
    },
    replay: () => {
      timeline.replay();
      onReplay?.();
    },
    play: () => {
      if (timeline.atEnd) onReplay?.();
      timeline.play();
    },
    finish: () => {
      timeline.finish();
      onSkip?.();
    },
  };
}


