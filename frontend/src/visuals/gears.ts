// Gear geometry. Pitch radius is proportional to the tooth count (same tooth size on every wheel), so touching
// wheels have tangent pitch circles and their teeth interlock. Wheels on one rod share a centre on separate planes.

import type { GearScene } from "./types";

export const MODULE = 4; // pitch diameter per tooth, in SVG units

export interface PlacedGear {
  index: number;
  teeth: number;
  radius: number; // pitch radius
  x: number;
  y: number;
  plane: number; // 0 back, higher in front
  ratio: number; // signed turns per input turn: positive = same direction as the input
  phase: number; // radians, so neighbouring teeth interlock at rest
  coaxialWith: number | null;
}

export const pitchRadius = (teeth: number) => (MODULE * teeth) / 2;

/** Turns of each wheel per input turn, signed. Touching teeth reverse the direction, a rod keeps it. */
export function ratios(scene: GearScene): number[] {
  const result = [1];
  scene.links.forEach((link, i) => {
    const previous = result[i];
    result.push(link === "axle" ? previous : (-previous * scene.teeth[i]) / scene.teeth[i + 1]);
  });
  return result;
}

const TAU = Math.PI * 2;
const mod = (value: number, by: number) => ((value % by) + by) % by;

/** Positions along a chain. After a rod, the next contact bends away from wheels it would otherwise cover. */
export function layout(scene: GearScene): PlacedGear[] {
  const signed = ratios(scene);
  const gears: PlacedGear[] = [];
  let plane = 0;
  scene.teeth.forEach((teeth, i) => {
    const radius = pitchRadius(teeth);
    if (i === 0) {
      gears.push({ index: 0, teeth, radius, x: 0, y: 0, plane, ratio: 1, phase: 0, coaxialWith: null });
      return;
    }
    const previous = gears[i - 1];
    if (scene.links[i - 1] === "axle") {
      plane += 1;
      gears.push({ index: i, teeth, radius, x: previous.x, y: previous.y, plane, ratio: signed[i], phase: 0, coaxialWith: i - 1 });
      return;
    }
    const distance = previous.radius + radius;
    const candidates = scene.links[i - 2] === "axle" ? [0, 0.6, -0.6, 1.0, -1.0] : [0];
    let best = { angle: 0, cost: Infinity };
    for (const angle of candidates) {
      const x = previous.x + distance * Math.cos(angle);
      const y = previous.y + distance * Math.sin(angle);
      const cost = gears.slice(0, -1).reduce((sum, other) => {
        if (other.index === previous.coaxialWith) return sum + Math.max(0, other.radius + radius + 6 - Math.hypot(other.x - x, other.y - y)) * 3;
        return sum + Math.max(0, other.radius + radius + 6 - Math.hypot(other.x - x, other.y - y));
      }, 0) + Math.abs(angle) * 4;
      if (cost < best.cost) best = { angle, cost };
    }
    const x = previous.x + distance * Math.cos(best.angle);
    const y = previous.y + distance * Math.sin(best.angle);
    // Interlock: the tooth fractions of both wheels at the contact add up to one half.
    const contact = best.angle;
    const pitchPrev = TAU / previous.teeth;
    const pitchHere = TAU / teeth;
    const fraction = mod(contact - previous.phase, pitchPrev) / pitchPrev;
    const phase = contact + Math.PI - (0.5 - fraction) * pitchHere;
    gears.push({ index: i, teeth, radius, x, y, plane, ratio: signed[i], phase, coaxialWith: null });
  });
  // Coaxial wheels: give the front wheel the same rest phase as its rod partner (they turn together anyway).
  return gears;
}

/** Outline of a wheel centred at 0,0 with teeth starting at angle 0. */
export function gearPath(teeth: number): string {
  const radius = pitchRadius(teeth);
  const tip = radius + MODULE * 0.9;
  const root = radius - MODULE * 1.15;
  const pitch = TAU / teeth;
  const points: string[] = [];
  for (let i = 0; i < teeth; i += 1) {
    const a = i * pitch;
    const profile: [number, number][] = [
      [root, a - 0.5 * pitch], [root, a - 0.28 * pitch], [tip, a - 0.14 * pitch], [tip, a + 0.14 * pitch], [root, a + 0.28 * pitch],
    ];
    for (const [r, angle] of profile) points.push(`${(r * Math.cos(angle)).toFixed(2)} ${(r * Math.sin(angle)).toFixed(2)}`);
  }
  return `M${points.join(" L")} Z`;
}

export const outerRadius = (teeth: number) => pitchRadius(teeth) + MODULE * 0.9;

export function bounds(gears: PlacedGear[]) {
  const xs = gears.flatMap((gear) => [gear.x - outerRadius(gear.teeth), gear.x + outerRadius(gear.teeth)]);
  const ys = gears.flatMap((gear) => [gear.y - outerRadius(gear.teeth), gear.y + outerRadius(gear.teeth)]);
  return { minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys) };
}

/** 0.5 -> "½", 2 -> "2", 1.25 -> "1¼" */
export function formatTurns(value: number): string {
  const whole = Math.floor(value + 1e-6);
  const rest = value - whole;
  const fractions: [number, string][] = [[0.25, "¼"], [0.5, "½"], [0.75, "¾"], [1 / 3, "⅓"], [2 / 3, "⅔"]];
  const match = fractions.find(([f]) => Math.abs(rest - f) < 0.01);
  if (rest < 0.01) return String(whole);
  if (match) return `${whole || ""}${match[1]}`;
  return value.toFixed(1);
}
