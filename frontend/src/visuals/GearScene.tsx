// Gear chains drawn to scale.
//
// situation (assessments, practice stems): the wheels at rest, with sizes, labels and the input's given direction
// and turns. No other arrows and no motion, so the drawing never answers a question about direction or speed.
// explain (lessons, hints): every wheel turns at its derived speed, with direction arrows and turn counters.

import { useEffect, useMemo, useRef, useState } from "react";
import { bounds, formatTurns, gearPath, layout, MODULE, outerRadius, type PlacedGear } from "./gears";

interface Label {
  index: number;
  x: number;
  y: number; // baseline of the first line
  anchor: "start" | "middle" | "end";
  box: [number, number, number, number];
}

/** Puts each wheel's label below, above, left or right of it, whichever first avoids the wheels, the input arrow and
 *  the labels already placed. Text sizes are estimates (14 px Figtree). */
function placeLabels(scene: GearSceneData, gears: PlacedGear[], partner: Map<number, PlacedGear>, explain: boolean, k: number,
  compact = false): Label[] {
  const height = (explain ? 36 : 18) * k;
  const reach = (gear: PlacedGear) => {
    const other = partner.get(gear.index);
    const r = Math.max(outerRadius(gear.teeth), other ? outerRadius(other.teeth) : 0);
    return gear.index === 0 || (explain && !other) || (explain && other && other.index > gear.index) ? r + 16 : r;
  };
  const discs = gears.map((gear) => ({ x: gear.x, y: gear.y, r: reach(gear) + 4 }));
  const placed: Label[] = [];
  const hits = (box: Label["box"]) => {
    const [x, y, w, h] = box;
    const disc = discs.some((d) => {
      const cx = Math.max(x, Math.min(d.x, x + w));
      const cy = Math.max(y, Math.min(d.y, y + h));
      return Math.hypot(cx - d.x, cy - d.y) < d.r;
    });
    return disc || placed.some(({ box: [px, py, pw, ph] }) => x < px + pw + 14 && px < x + w + 14 && y < py + ph + 4 && py < y + h + 4);
  };
  for (const gear of gears) {
    const text = `${wheelName(scene, gear.index)} ${gear.teeth} teeth`;
    const w = text.length * 7.4 * k + 6;
    const r = reach(gear);
    const other = partner.get(gear.index);
    const candidates: Label[] = [
      { index: gear.index, x: gear.x, y: gear.y + r + 6 + 14 * k, anchor: "middle", box: [gear.x - w / 2, gear.y + r + 6, w, height] },
      { index: gear.index, x: gear.x, y: gear.y - r - 6 - height + 14 * k, anchor: "middle", box: [gear.x - w / 2, gear.y - r - 6 - height, w, height] },
      { index: gear.index, x: gear.x - r - 10, y: gear.y + 5 * k, anchor: "end", box: [gear.x - r - 10 - w, gear.y - 9 * k, w, height] },
      { index: gear.index, x: gear.x + r + 10, y: gear.y + 5 * k, anchor: "start", box: [gear.x + r + 10, gear.y - 9 * k, w, height] },
    ];
    // The far wheel of a rod pair tries above first, so the pair's two labels sit on either side.
    if (other && other.index > gear.index) candidates.unshift(candidates.splice(1, 1)[0]);
    // Small drawings can run out of room on all four sides: then try rows further out (the view grows to fit).
    const [below, above] = [candidates.find((c) => c.box[1] > gear.y)!, candidates.find((c) => c.box[1] + c.box[3] < gear.y)!];
    // In a narrow box (tutor dock, option pictures) a label beside a wheel costs width, and width is what shrinks
    // the wheels: keep labels above and below there.
    if (compact) candidates.splice(0, candidates.length, ...candidates.filter((c) => c.anchor === "middle"));
    for (let row = 1; row <= 3; row++) {
      const step = row * (height + 6);
      candidates.push({ ...below, y: below.y + step, box: [below.box[0], below.box[1] + step, w, height] });
      candidates.push({ ...above, y: above.y - step, box: [above.box[0], above.box[1] - step, w, height] });
    }
    placed.push(candidates.find((candidate) => !hits(candidate.box)) ?? candidates[0]);
  }
  return placed;
}
import { PlayerControls, useMotion, useTimeline } from "./motion";
import { useHighlight } from "./highlight";
import { useLabelScale } from "./labelScale";
import { wrap } from "./PixelScene";
import type { GearScene as GearSceneData, SceneMode } from "./types";

interface Props {
  scene: GearSceneData;
  mode: SceneMode;
  variant?: { teeth: number[] };
  inset?: "axle";
  focus?: number[]; // one-based wheels a hint points at
  autoPlay?: boolean;
  startAtEnd?: boolean;
  onPlayedThrough?: () => void;
  onReplay?: () => void;
  onSkip?: () => void;
  size?: "small" | "medium" | "large";
}

const turnWord = (value: number) => (Math.abs(value - 1) < 1e-6 ? "turn" : "turns");
const directionWord = (sign: number, input: GearSceneData["direction"]) =>
  (sign > 0) === (input === "clockwise") ? "clockwise" : "counterclockwise";

export function wheelName(scene: GearSceneData, index: number) {
  return scene.labels?.[index] ?? `Wheel ${index + 1}`;
}

function describe(scene: GearSceneData, mode: SceneMode, gears: PlacedGear[]) {
  const parts = gears.map((gear, i) => {
    const name = wheelName(scene, i);
    const link = i > 0 ? (scene.links[i - 1] === "axle" ? `on the same rod as ${wheelName(scene, i - 1)}` : `touching ${wheelName(scene, i - 1)}`) : "";
    const motion = i === 0
      ? `turns ${scene.direction}${scene.turns ? `, ${scene.turns} ${turnWord(scene.turns)}` : ""}`
      : mode === "explain" ? `turns ${directionWord(gear.ratio, scene.direction)}, ${formatTurns(Math.abs(gear.ratio))} ${turnWord(Math.abs(gear.ratio))} per turn of ${wheelName(scene, 0)}` : "";
    return [name, `${gear.teeth} teeth`, link, motion].filter(Boolean).join(", ");
  });
  return parts.join(". ") + ".";
}

/** An arc arrow around a wheel showing its direction (SVG angles grow clockwise). */
function DirectionArrow({ gear, clockwise, className }: { gear: PlacedGear; clockwise: boolean; className: string }) {
  const r = outerRadius(gear.teeth) + 9;
  const from = -Math.PI * 0.82;
  const to = -Math.PI * 0.28;
  const [a1, a2] = clockwise ? [from, to] : [to, from];
  const point = (a: number) => [gear.x + r * Math.cos(a), gear.y + r * Math.sin(a)];
  const [x1, y1] = point(a1);
  const [x2, y2] = point(a2);
  // Arrowhead tangent to the circle at the end.
  const tangent = a2 + (clockwise ? Math.PI / 2 : -Math.PI / 2);
  const head = 9;
  const left = [x2 - head * Math.cos(tangent - 0.45), y2 - head * Math.sin(tangent - 0.45)];
  const right = [x2 - head * Math.cos(tangent + 0.45), y2 - head * Math.sin(tangent + 0.45)];
  return (
    <g className={`direction ${className}`}>
      <path d={`M${x1} ${y1} A${r} ${r} 0 0 ${clockwise ? 1 : 0} ${x2} ${y2}`} fill="none" />
      <path d={`M${left[0]} ${left[1]} L${x2} ${y2} L${right[0]} ${right[1]}`} fill="none" />
    </g>
  );
}

function Wheel({ gear, angle, back, focused, input }: {
  gear: PlacedGear; angle: number; back: boolean; focused: boolean; input: boolean;
}) {
  const path = useMemo(() => gearPath(gear.teeth), [gear.teeth]);
  const marker = gear.radius - MODULE * 2.6;
  const { highlight, onTarget } = useHighlight();
  const target = `w:${gear.index + 1}`;
  return (
    <g className={`wheel${back ? " back" : ""}${input ? " input" : ""}${highlight === target ? " lit" : ""}`}
      onMouseEnter={onTarget ? () => onTarget(target) : undefined} onMouseLeave={onTarget ? () => onTarget(null) : undefined}>
      <g transform={`translate(${gear.x} ${gear.y}) rotate(${((gear.phase + angle) * 180) / Math.PI})`}>
        <path className="wheel-body" d={path} />
        <circle className="wheel-pitch" r={gear.radius - MODULE * 1.9} />
        <circle className="wheel-marker" cx={marker} cy={0} r={Math.max(3, MODULE * 0.9)} />
      </g>
      <circle className="wheel-hub" cx={gear.x} cy={gear.y} r={Math.max(5, gear.radius * 0.16)} />
      {focused && <circle className="wheel-focus" cx={gear.x} cy={gear.y} r={outerRadius(gear.teeth) + 6} />}
      {highlight === target && <circle className="wheel-highlight" cx={gear.x} cy={gear.y} r={outerRadius(gear.teeth) + 5} />}
    </g>
  );
}

export default function GearScene(props: Props) {
  const { scene, mode, variant, inset, focus, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" } = props;
  const { reduced } = useMotion();
  const [useVariant, setUseVariant] = useState(false);
  const shown = useMemo(() => (useVariant && variant ? { ...scene, teeth: variant.teeth } : scene), [scene, variant, useVariant]);
  const gears = useMemo(() => layout(shown), [shown]);
  const explain = mode === "explain";
  const turns = shown.turns ?? 1;
  // About 2 s per turn, but never longer than 6 s in all; Step moves a quarter turn, or a whole one past 2 turns.
  const timeline = useTimeline({ end: turns, speed: Math.max(0.45, turns / 6), stepSize: turns > 2 ? 1 : 0.25, autoPlay: explain && autoPlay, startAtEnd, reduced: reduced || !explain, onPlayedThrough });
  const progress = explain ? timeline.t : 0;
  const inputSign = shown.direction === "clockwise" ? 1 : -1;
  const focusSet = new Set((focus ?? []).map((n) => n - 1));

  const rods = gears.filter((g) => g.coaxialWith !== null).map((g) => [gears[g.coaxialWith!], g] as const);
  const partner = new Map<number, PlacedGear>();
  rods.forEach(([a, b]) => {
    partner.set(a.index, b);
    partner.set(b.index, a);
  });
  const topPlane = Math.max(...gears.map((g) => g.plane));
  // A wheel on a farther plane that a nearer wheel covers is drawn dashed and dim, so it never reads as touching it.
  const covered = (gear: PlacedGear) => gears.some((other) => other.plane > gear.plane && other.index !== gear.index
    && Math.hypot(other.x - gear.x, other.y - gear.y) < outerRadius(other.teeth) + outerRadius(gear.teeth) - 1);
  const ordered = [...gears].sort((a, b) => a.plane - b.plane);
  // Natural size in px per drawing unit; the drawing may shrink to fit but never grows past it.
  const natural = size === "large" ? 1.5 : size === "medium" ? 1.2 : 1;
  const svgRef = useRef<SVGSVGElement>(null);
  // Labels are placed with the font size of the last measure; placing them can grow the view, which re-measures.
  const [fontUnits, setFontUnits] = useState(14 / natural);
  const textScale = fontUnits / 14;
  const labels = useMemo(() => placeLabels(shown, gears, partner, explain, textScale, size === "small"), [shown, gears, explain, textScale, size]); // eslint-disable-line react-hooks/exhaustive-deps
  const box = bounds(gears);
  const pad = 20;
  const minX = Math.min(box.minX, ...labels.map((l) => l.box[0])) - pad;
  const minY = Math.min(box.minY - 18, ...labels.map((l) => l.box[1])) - pad;
  const maxX = Math.max(box.maxX, ...labels.map((l) => l.box[0] + l.box[2])) + pad;
  const maxY = Math.max(box.maxY, ...labels.map((l) => l.box[1] + l.box[3])) + pad;
  const viewWidth = maxX - minX;
  const viewHeight = maxY - minY;
  const measured = useLabelScale(svgRef, viewWidth, viewHeight, 14 / natural);
  useEffect(() => setFontUnits(measured), [measured]);
  const given = `${wheelName(shown, 0)} turns ${shown.direction}${shown.turns ? ` · ${shown.turns} ${turnWord(shown.turns)}` : ""}`;

  return (
    <figure className={`scene gears ${size}${explain ? " explain" : ""}`} aria-label={describe(shown, mode, gears)}>
      <svg ref={svgRef} viewBox={[minX, minY, viewWidth, viewHeight].join(" ")} width={viewWidth * natural} aria-hidden="true"
        preserveAspectRatio="xMidYMid meet">
        {ordered.map((gear) => {
          const angle = inputSign * gear.ratio * progress * Math.PI * 2;
          return <Wheel key={gear.index} gear={gear} angle={angle} back={gear.plane < topPlane && covered(gear)}
            focused={focusSet.has(gear.index)} input={gear.index === 0} />;
        })}
        {rods.map(([, front]) => (
          <rect key={`rod${front.index}`} className="rod-pin" x={front.x - 6} y={front.y - 6} width={12} height={12} rx={2} />
        ))}
        {gears.map((gear) => {
          const clockwise = (gear.ratio > 0) === (shown.direction === "clockwise");
          const other = partner.get(gear.index);
          // One arrow per rod pair (both wheels turn together), drawn outside the larger wheel.
          if (gear.index !== 0 && (!explain || (other && other.index < gear.index))) return null;
          const ring = { ...gear, teeth: other && other.radius > gear.radius ? other.teeth : gear.teeth };
          return <DirectionArrow key={`d${gear.index}`} gear={ring} clockwise={clockwise} className={gear.index === 0 ? "given" : "derived"} />;
        })}
        {labels.map((label) => {
          const gear = gears[label.index];
          const done = Math.abs(gear.ratio) * progress;
          return (
            <g key={`l${gear.index}`} className={`wheel-label${gear.index === 0 ? " input" : ""}`} style={{ fontSize: fontUnits }}>
              <text x={label.x} y={label.y} textAnchor={label.anchor}>
                <tspan className="name">{wheelName(shown, gear.index)}</tspan>
                <tspan className="teeth" dx="6">{gear.teeth} teeth</tspan>
              </text>
              {explain && (
                <text className="counter" x={label.x} y={label.y + 18 * textScale} textAnchor={label.anchor}>
                  {formatTurns(done)} {turnWord(done)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {!explain && (
        <figcaption className="given-caption">
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2"
            strokeLinecap="round" strokeLinejoin="round"
            style={shown.direction === "counterclockwise" ? { transform: "scaleX(-1)" } : undefined}>
            <path d="M20 12a8 8 0 1 1-2.4-5.7M20 4v4h-4" />
          </svg>
          {given}
        </figcaption>
      )}
      {inset === "axle" && <AxleInset scene={shown} gears={gears} />}
      {explain && (
        <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel={`Turn ${wheelName(shown, 0)} ${turns > 2 ? "once" : "¼"}`}>
          {variant && (
            <button type="button" className="player-button toggle" aria-pressed={useVariant} onClick={() => {
              setUseVariant((value) => !value);
              timeline.reset();
              if (!reduced) window.setTimeout(timeline.play, 0); // a size change is not a replay: not logged
            }}>
              {useVariant ? "Back to the original sizes" : `Try ${variant.teeth.map((t, i) => t !== scene.teeth[i] ? `${t} teeth on ${wheelName(scene, i)}` : null).filter(Boolean).join(", ")}`}
            </button>
          )}
        </PlayerControls>
      )}
    </figure>
  );
}

/** A side view of the rod: two discs fixed on one shaft, so it cannot be mistaken for a belt. */
function AxleInset({ scene, gears }: { scene: GearSceneData; gears: PlacedGear[] }) {
  const pair = gears.find((g) => g.coaxialWith !== null);
  if (!pair) return null;
  const back = gears[pair.coaxialWith!];
  const scale = 36 / Math.max(back.radius, pair.radius); // the bigger disc is 72 units tall
  const h1 = back.radius * scale;
  const h2 = pair.radius * scale;
  const height = Math.max(h1, h2) * 2 + 12;
  return (
    <figure className="axle-inset" aria-label={`Side view: ${wheelName(scene, back.index)} and ${wheelName(scene, pair.index)} are fixed on one rod.`}>
      <svg viewBox={`0 0 200 ${height}`} aria-hidden="true">
        <rect className="rod" x={20} y={height / 2 - 4} width={160} height={8} rx={4} />
        <rect className="disc back" x={72} y={height / 2 - h1} width={10} height={h1 * 2} rx={3} />
        <rect className="disc" x={118} y={height / 2 - h2} width={10} height={h2 * 2} rx={3} />
      </svg>
      <figcaption>Side view · both wheels are fixed to one rod</figcaption>
    </figure>
  );
}
